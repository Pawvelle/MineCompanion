"""Multi-step task planner, bounded executor, and failure replanner.

Combines Mindcraft CE's TaskAgent loop, tool/step budgets, stall protection,
and rolling evidence (commit 9da32467, MIT License) with Voyager's rollout &
critique feedback loop (commit 55e45a88, MIT License).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from .client import GameClient
from .context import ContextBuilder
from .item_goal import ItemGoalPlan, plan_item_goal
from .mcdata import GameData
from .models import ModelClient
from .registry import SkillContext, SkillRegistry
from .scheduler import TaskScheduler
from .schemas import State
from .verifier import ExecutionVerifier, VerificationOutcome

TerminationReason = Literal[
    "completed",
    "continuous_started",
    "cancelled",
    "blocked",
    "stalled",
    "budget_exhausted",
    "failed",
]

DELIVER_VERBS = ("给我", "拿给我", "递给我", "交给我", "带给我", "give me", "deliver")
CRAFT_VERBS = (
    "做",
    "制作",
    "合成",
    "打造",
    "造",
    "采集",
    "收集",
    "挖",
    "采",
    "弄",
    "搞",
    "准备",
    "craft",
    "make",
    "collect",
    "mine",
    "gather",
    "get",
)

ZH_NUMBERS = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8}


@dataclass
class TaskStep:
    index: int
    tool: str
    arguments: dict[str, Any]
    status: str
    message: str
    verification: VerificationOutcome | None = None

    def summary(self) -> str:
        ev = self.verification.evidence if self.verification else self.message
        return f"#{self.index} {self.tool}({self.status}): {ev[:80]}"


@dataclass
class TaskPlan:
    goal: str
    player: str
    owner: bool
    generation: int
    max_steps: int = 10
    target_item: str | None = None
    target_count: int = 1
    deliver_to: str | None = None
    steps: list[TaskStep] = field(default_factory=list)
    termination: TerminationReason | None = None
    final_reply: str = ""
    last_failure: str = ""
    last_success: str = ""
    last_result_json: str = ""
    last_critique: str = ""
    consecutive_failures: int = 0
    no_tool_turns: int = 0
    delivered: bool = False
    seen_fingerprints: set[tuple[str, str, str]] = field(default_factory=set)
    on_start: Callable[[TaskPlan], None] | None = None
    on_finish: Callable[[TaskPlan], None] | None = None


def parse_goal_intent(
    data: GameData, text: str, player: str
) -> tuple[str | None, int, str | None]:
    """Infer target Minecraft item, count, and optional recipient from natural language."""
    lowered = text.lower()
    has_action_intent = any(v in lowered or v in text for v in (*CRAFT_VERBS, *DELIVER_VERBS))
    if not has_action_intent:
        return None, 1, None
    candidates = data.resolve_item_alias(text)
    if not candidates:
        return None, 1, None
    target_item = candidates[0]
    count = 1
    digit_match = re.search(r"(\d{1,2})\s*(?:个|把|块|根|份|组)?", text)
    if digit_match:
        count = max(1, min(64, int(digit_match.group(1))))
    else:
        for ch, num in ZH_NUMBERS.items():
            if re.search(rf"{ch}\s*(?:个|把|块|根|份)", text):
                count = num
                break
    deliver_to = player if any(v in lowered or v in text for v in DELIVER_VERBS) else None
    return target_item, count, deliver_to


def _state_fingerprint(data: GameData, state: State) -> str:
    inv = data.normalize_inventory(state.inventory)
    inv_part = ",".join(f"{k}:{v}" for k, v in sorted(inv.items()))
    pos = state.position or {}
    pos_part = f"{round(pos.get('x', 0.0))},{round(pos.get('y', 0.0))},{round(pos.get('z', 0.0))}"
    food_part = f"{state.food}"
    return f"{inv_part}|{pos_part}|{food_part}"


class TaskRunner:
    """Execute bounded single-step or multi-step plans with verification and replanning."""

    def __init__(
        self,
        game: GameClient,
        model: ModelClient,
        registry: SkillRegistry,
        scheduler: TaskScheduler,
        data: GameData,
        context_builder: ContextBuilder,
        verifier: ExecutionVerifier,
    ) -> None:
        self.game = game
        self.model = model
        self.registry = registry
        self.scheduler = scheduler
        self.data = data
        self.context_builder = context_builder
        self.verifier = verifier

    def create_plan(
        self,
        *,
        goal: str,
        player: str,
        owner: bool,
        generation: int,
        max_steps: int,
    ) -> TaskPlan:
        target_item, target_count, deliver_to = (
            parse_goal_intent(self.data, goal, player) if owner else (None, 1, None)
        )
        effective_steps = max_steps if owner else min(max_steps, 2)
        return TaskPlan(
            goal=goal,
            player=player,
            owner=owner,
            generation=generation,
            max_steps=effective_steps,
            target_item=target_item,
            target_count=target_count,
            deliver_to=deliver_to,
        )

    def _build_item_goal_hint(self, plan: TaskPlan, state: State) -> ItemGoalPlan | None:
        if not plan.target_item:
            return None
        inv = self.data.normalize_inventory(state.inventory)
        nearby = [r.name for r in state.resources]
        return plan_item_goal(
            self.data,
            plan.target_item,
            plan.target_count,
            inv,
            nearby,
        )

    async def run_plan(
        self,
        plan: TaskPlan,
        *,
        memory_context: Any = (),
        persona_prompt: str = "",
        on_start: Callable[[TaskPlan], None] | None = None,
        on_finish: Callable[[TaskPlan], None] | None = None,
    ) -> TaskPlan:
        """Drive a TaskPlan until completion, cancellation, block, or budget exhaustion."""
        if on_start:
            on_start(plan)
        try:
            return await self._execute_loop(
                plan, memory_context=memory_context, persona_prompt=persona_prompt
            )
        finally:
            if on_finish:
                on_finish(plan)

    async def _execute_loop(
        self,
        plan: TaskPlan,
        *,
        memory_context: Any,
        persona_prompt: str,
    ) -> TaskPlan:
        tools = [
            skill.name
            for skill in self.registry.skills.values()
            if plan.owner or not skill.owner_only
        ]
        skills_catalog = self.registry.catalog()
        context = SkillContext(
            self.game, self.scheduler, plan.player, plan.owner, plan.generation
        )

        while len(plan.steps) < plan.max_steps:
            if plan.owner and plan.generation != self.scheduler.generation:
                plan.termination = "cancelled"
                plan.final_reply = ""
                return plan

            state = await self.game.state()
            if not state.connected:
                plan.termination = "cancelled"
                plan.final_reply = "机器人当前未连接到世界。"
                return plan

            goal_hint = self._build_item_goal_hint(plan, state)
            extra_note = ""
            if plan.target_item and plan.deliver_to and goal_hint and goal_hint.satisfied:
                if not plan.delivered:
                    extra_note = (
                        f"背包已有 {plan.target_item}×{plan.target_count}，"
                        f"请立即调用交付技能交给 {plan.deliver_to}（不要只回复文字）。"
                    )
            elif goal_hint and goal_hint.steps:
                nxt = goal_hint.steps[0]
                extra_note = f"建议优先执行：{nxt.detail}"

            messages = self.context_builder.build_messages(
                player=plan.player,
                owner=plan.owner,
                text=plan.goal,
                state=state,
                skills_catalog=skills_catalog,
                memory_context=memory_context,
                persona_prompt=persona_prompt,
                goal_plan=goal_hint,
                step_history=[s.summary() for s in plan.steps],
                last_result_json=plan.last_result_json,
                last_critique=plan.last_critique,
                extra_note=extra_note,
            )

            decision = await self.model.decide(messages, tools=tools)
            if plan.owner and plan.generation != self.scheduler.generation:
                plan.termination = "cancelled"
                plan.final_reply = ""
                return plan

            if decision.tool is None:
                if plan.last_failure:
                    plan.termination = "failed"
                    plan.final_reply = plan.last_failure
                    return plan
                # If a clear craft+deliver goal is not yet done and model still has budget,
                # nudge once before stopping unless no tools were used (normal chat).
                if (
                    plan.steps
                    and plan.target_item
                    and goal_hint
                    and not goal_hint.satisfied
                    and plan.no_tool_turns == 0
                ):
                    plan.no_tool_turns += 1
                    plan.last_critique = (
                        f"目标 {plan.target_item} 尚未完成：{goal_hint.summary}，请继续执行下一步。"
                    )
                    continue
                if plan.steps:
                    plan.termination = "completed"
                    plan.final_reply = decision.reply or plan.last_success or "任务已完成。"
                else:
                    plan.termination = "completed"
                    plan.final_reply = decision.reply
                return plan

            plan.no_tool_turns = 0
            canonical_args = json.dumps(decision.arguments, sort_keys=True, ensure_ascii=False)
            fp = _state_fingerprint(self.data, state)
            step_key = (decision.tool, canonical_args, fp)
            if step_key in plan.seen_fingerprints:
                plan.termination = "stalled"
                plan.final_reply = (
                    plan.last_failure or "动作请求重复且状态未推进，请换个指令或补充资源。"
                )
                return plan
            plan.seen_fingerprints.add(step_key)

            pre_state = state
            result = await self.registry.run(decision.tool, decision.arguments, context)
            if plan.owner and plan.generation != self.scheduler.generation:
                plan.termination = "cancelled"
                plan.final_reply = ""
                return plan

            post_state = await self.game.state()
            verification = self.verifier.verify(
                decision.tool, decision.arguments, pre_state, post_state, result
            )
            step = TaskStep(
                index=len(plan.steps) + 1,
                tool=decision.tool,
                arguments=dict(decision.arguments),
                status=result.status,
                message=result.message,
                verification=verification,
            )
            plan.steps.append(step)
            plan.last_result_json = result.model_dump_json()

            if verification.status == "cancelled" or result.status == "cancelled":
                plan.termination = "cancelled"
                plan.final_reply = result.message or "动作已取消。"
                return plan

            if result.status in {"running", "accepted"}:
                plan.termination = "continuous_started"
                plan.final_reply = result.message or "动作正在进行。"
                return plan

            # Track explicit delivery confirmation.
            if any(k in decision.tool.lower() for k in ("give", "deliver", "toss")):
                if verification.status == "succeeded":
                    plan.delivered = True

            if verification.status in {"succeeded", "partial", "unverifiable"}:
                plan.last_failure = ""
                plan.consecutive_failures = 0
                plan.last_success = (
                    result.message or verification.evidence or "上一步已完成。"
                )
                plan.last_critique = verification.critique

                # Check if an explicit delivery goal is still pending after crafting/collecting.
                post_inv = self.data.normalize_inventory(post_state.inventory)
                has_deliver_tool = any(
                    any(k in t.lower() for k in ("give", "deliver")) for t in tools
                )
                pending_delivery = (
                    plan.owner
                    and bool(plan.deliver_to)
                    and not plan.delivered
                    and bool(plan.target_item)
                    and post_inv.get(plan.target_item or "", 0) >= plan.target_count
                    and has_deliver_tool
                )

                # Non-owner or explicit single-step completion (`continue_task=False`).
                if not ((decision.continue_task or pending_delivery) and plan.owner):
                    plan.termination = "completed"
                    plan.final_reply = result.message or verification.evidence or "操作已完成。"
                    return plan
            else:
                plan.consecutive_failures += 1
                plan.last_failure = result.message or verification.evidence or "技能执行失败。"
                plan.last_critique = verification.critique
                if not plan.owner:
                    plan.termination = "failed"
                    plan.final_reply = plan.last_failure
                    return plan
                if not post_state.connected:
                    plan.termination = "cancelled"
                    plan.final_reply = plan.last_failure
                    return plan
                if verification.failure_kind == "unrecoverable" and plan.consecutive_failures >= 2:
                    plan.termination = "blocked"
                    plan.final_reply = plan.last_failure
                    return plan
                if plan.consecutive_failures >= 3:
                    plan.termination = "blocked"
                    plan.final_reply = f"连续执行受阻：{plan.last_failure}"
                    return plan

        plan.termination = "budget_exhausted"
        plan.final_reply = plan.last_failure or "已达到决策步数上限。"
        return plan
