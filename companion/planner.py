"""Hybrid multi-step task planner, deterministic ItemGoal executor, and replanner.

Combines Mindcraft's `item_goal.js` deterministic dependency execution
(commit e1c1fc3ffa, MIT License), Mindcraft CE's `TaskAgent` budget/stall/
filtered-tool loop (commit 9da32467, MIT License), and Voyager's rollout &
critique feedback loop (commit 55e45a88, MIT License).
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from pydantic import ValidationError

from .client import GameClient, GameError
from .context import ContextBuilder
from .cooperation import QUARRY_BLOCKS, STATIONS, HelpRequest, safe_to_work
from .dialogue import english_for, item_label
from .episode import Episode, Receipt, WorldIndex
from .grounding import asks_current_position, conflicting_claim, is_hypothetical, premature_arrival
from .item_goal import GoalStep, ItemGoalPlan, plan_item_batch
from .knowledge import is_open_ended_request
from .mcdata import ITEM_ALIASES_ZH, GameData, parse_chinese_number
from .models import ModelClient, ModelError
from .objectives import InventoryObjective, RecipeQuery, SurveyObjective, planner_catalog
from .registry import Skill, SkillContext, SkillRegistry
from .scheduler import StopReason, TaskScheduler
from .schemas import Decision, SkillResult, State
from .skills.navigation import (
    format_block,
    parse_absolute_navigation,
    without_coordinate_references,
)
from .verifier import ExecutionVerifier, VerificationOutcome
from .world import Cell, SpatialMemory, StationMemory, block_cell

TerminationReason = Literal[
    "completed",
    "continuous_started",
    "cancelled",
    "blocked",
    "stalled",
    "budget_exhausted",
    "waiting_for_player",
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
    "烧炼",
    "烧",
    "获取",
    "找点",
    "找些",
    "找矿",
    "拿",
    "craft",
    "make",
    "collect",
    "mine",
    "gather",
    "find",
    "get",
    "smelt",
)
QUERY_ONLY_MARKERS = (
    "有没有",
    "有多少",
    "在哪",
    "查一下",
    "查看",
    "告诉我",
    "怎么",
    "为什么",
    "是否",
)
FOLLOW_MARKERS = ("跟着", "跟随", "跟我", "follow")
SMELT_VERBS = ("烧炼", "熔炼", "冶炼", "烧", "烤", "smelt", "cook")
ITEM_WORKFLOW_KEYWORDS = (
    "collect",
    "mine",
    "gather",
    "craft",
    "smelt",
    "give",
    "deliver",
    "explore",
)


@dataclass
class TaskStep:
    index: int
    tool: str
    arguments: dict[str, Any]
    status: str
    message: str
    verification: VerificationOutcome | None = None

    def summary(self) -> str:
        status = self.verification.status if self.verification else self.status
        evidence = self.verification.evidence if self.verification else self.message
        return f"#{self.index} {self.tool}({status}): {evidence[:80]}"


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
    generic_wood_goal: bool = False
    generic_plank_goal: bool = False
    steps: list[TaskStep] = field(default_factory=list)
    termination: TerminationReason | None = None
    final_reply: str = ""
    last_failure: str = ""
    last_success: str = ""
    last_result_json: str = ""
    last_critique: str = ""
    consecutive_failures: int = 0
    no_tool_turns: int = 0
    deterministic_started: bool = False
    target_verified: bool = False
    delivered: bool = False
    receipt_confirmed: bool = False
    return_to_player: bool = False
    returned_to_player: bool = False
    help: HelpRequest | None = None
    guidance: Cell | None = None
    guided_by: str | None = None
    model_calls: int = 0
    skill_calls: int = 0
    deterministic_steps: int = 0
    replan_count: int = 0
    grounding_retries: int = 0
    repeat_pivots: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seen_fingerprints: set[tuple[str, str, str]] = field(default_factory=set)
    plan_id: int = 0
    goal_id: str = field(default_factory=lambda: uuid4().hex)
    event_started: bool = False
    reply_generation: int | None = None
    phase: Literal["idle", "planning", "executing"] = "idle"
    active_skill_name: str | None = None
    active_skill_cancellation: str | None = None
    stop_reason: StopReason | None = None
    navigation_target: dict[str, int] | None = None
    space: SpatialMemory = field(default_factory=SpatialMemory)
    deadline: float = field(default_factory=lambda: time.monotonic() + 480)
    batch: tuple[tuple[str, int], ...] = ()
    handed_over: int = 0
    confirmed_all: bool = True

    survey: SurveyObjective | None = None
    objective_retries: int = 0
    episode: Episode = field(default_factory=Episode)

    def checkpoint(self) -> TaskPlan:
        """Freeze confirmed work, including mutable navigation and recovery budgets."""
        return deepcopy(self)

    def outstanding(self) -> tuple[tuple[str, int], ...]:
        if self.batch:
            return self.batch[self.handed_over :]
        return ((self.target_item or "", self.target_count),)


def _normalize_tools(text: str) -> str:
    # Correct common IME substitutions only after a tool material.
    text = re.sub(r"(木|石|铁|金|铜)[稿搞]", r"\1镐", text)
    return re.sub(r"(?:使用|用|拿着)(?:钻石|木|石|铁|金|铜)镐(?:去|来)?(?=挖|采集)", "", text)


def _craft_batch(data: GameData, text: str) -> tuple[tuple[str, int], ...]:
    """Accept coordinated outputs only, not tool descriptions, questions or alternatives."""
    match = re.fullmatch(
        r"(?:请|帮我|给我|从零开始|采集|收集|先|你|自己|\s)*"
        r"(?:制作|做|合成|打造)(.+?)(?:并|然后|再)?(?:拿给我|交给我|给我)?[。！!]*",
        _normalize_tools(text.strip()),
    )
    if not match:
        return ()
    parts = re.split(r"以及|和|、|还有|及|[，,](?:再|然后)?(?:做|制作|合成)?", match[1])
    if not 2 <= len(parts) <= 6:
        return ()
    counts: dict[str, int] = {}
    for part in parts:
        entry = re.fullmatch(
            r"([一二两三四五六七八九十0-9]{1,3}[个把块根份张支]?)?(.+)", re.sub(r"\s+", "", part)
        )
        if not entry or entry[2] not in ITEM_ALIASES_ZH:
            return ()
        name = ITEM_ALIASES_ZH[entry[2]][0]
        if not data.recipes_for(name):
            return ()
        amount = entry[1] or ""
        counts[name] = counts.get(name, 0) + (parse_chinese_number(amount + "个") or 1)
        if counts[name] > 64:
            return ()
    return tuple(counts.items())


def parse_goal_intent(data: GameData, text: str, player: str) -> tuple[str | None, int, str | None]:
    """Infer target Minecraft item, count, and optional recipient from natural language."""
    lowered = text.lower()
    if not any(
        re.search(rf"\b{re.escape(verb)}\b", lowered) if verb.isascii() else verb in text
        for verb in (*CRAFT_VERBS, *DELIVER_VERBS)
    ):
        return None, 1, None
    if lowered.lstrip().startswith(("how ", "where ", "what ", "why ", "which ", "can i ")):
        return None, 1, None
    # Avoid treating pure state/inventory questions (without craft/collect verbs) as craft goals.
    if any(q in text for q in QUERY_ONLY_MARKERS) and not any(
        v in lowered or v in text for v in ("做", "制作", "合成", "采集", "挖", "craft", "mine")
    ):
        return None, 1, None
    candidates = data.resolve_item_alias(_normalize_tools(text))
    if not candidates:
        return None, 1, None
    target_item = candidates[0]
    collecting = any(
        v in lowered for v in ("采集", "收集", "挖", "采", "找点", "找些", "collect", "gather")
    ) or bool(re.search(r"\b(?:mine|find)\b", lowered))
    if collecting and (target_item.endswith("_ore") or target_item == "ancient_debris"):
        drops = data.block_drops(target_item)
        if len(drops) == 1:
            target_item = drops[0]
    if any(v in lowered for v in SMELT_VERBS) and not collecting:
        smelt_out = data.smelting_output_for(target_item)
        if smelt_out is not None:
            target_item = smelt_out
    count = parse_chinese_number(without_coordinate_references(text)) or 1
    deliver_to = player if any(v in lowered or v in text for v in DELIVER_VERBS) else None
    return target_item, count, deliver_to


def _state_fingerprint(data: GameData, state: State) -> str:
    inv = data.normalize_inventory(state.inventory)
    inv_part = ",".join(f"{k}:{v}" for k, v in sorted(inv.items()))
    pos = state.position or {}
    pos_part = f"{round(pos.get('x', 0.0))},{round(pos.get('y', 0.0))},{round(pos.get('z', 0.0))}"
    food_part = f"{state.food}"
    resource_part = ",".join(sorted({resource.name for resource in state.resources}))
    return f"{inv_part}|{pos_part}|{food_part}|{resource_part}"


def _build_skill_args(
    skill: Skill,
    *,
    item_or_block: str | None = None,
    count: int | None = None,
    batches: int | None = None,
    player: str | None = None,
    target: str | None = None,
) -> dict[str, Any]:
    """Map semantic step arguments onto the registered Skill's strict Pydantic schema."""
    fields = skill.parameters.model_fields
    args: dict[str, Any] = {}
    if item_or_block is not None:
        for name in ("item", "block", "block_type", "target", "recipe", "name"):
            if name in fields:
                args[name] = item_or_block
                break
    if target is not None and "target" in fields and "target" not in args:
        args["target"] = target
    if batches is not None:
        for name in ("batches", "times"):
            if name in fields:
                args[name] = max(1, int(batches))
                break
    if count is not None and not any(n in args for n in ("batches", "times")):
        for name in ("count", "amount", "num", "quantity"):
            if name in fields:
                args[name] = max(1, int(count))
                break
    if player is not None:
        for name in ("player", "target_player", "username"):
            if name in fields:
                args[name] = player
                break
    return args


def _find_skill(
    registry: SkillRegistry, allowed: set[str], keywords: tuple[str, ...]
) -> Skill | None:
    for skill in registry.skills.values():
        if skill.name in allowed and any(k in skill.name.lower() for k in keywords):
            return skill
    return None


def _is_item_workflow_tool(tool_name: str | None) -> bool:
    if not tool_name:
        return False
    lowered = tool_name.lower()
    return any(k in lowered for k in ITEM_WORKFLOW_KEYWORDS)


class TaskRunner:
    """Execute hybrid deterministic + LLM-guided tasks with verification and replanning."""

    def __init__(
        self,
        game: GameClient,
        model: ModelClient,
        registry: SkillRegistry,
        scheduler: TaskScheduler,
        data: GameData,
        context_builder: ContextBuilder,
        verifier: ExecutionVerifier,
        *,
        enable_deterministic: bool = True,
        cognitive_mode: Literal["lightweight", "advanced"] = "lightweight",
        on_step: Callable[[TaskPlan, str, str], None] | None = None,
    ) -> None:
        self.game = game
        self.model = model
        self.registry = registry
        self.scheduler = scheduler
        self.data = data
        self.context_builder = context_builder
        self.verifier = verifier
        self.enable_deterministic = enable_deterministic
        self.cognitive_mode = cognitive_mode
        self.on_step = on_step
        self.stations = StationMemory()
        self.world = WorldIndex()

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
        batch = _craft_batch(self.data, goal) if target_item and owner else ()
        if batch:
            target_item, target_count = batch[0]
        effective_steps = max_steps if owner else min(max_steps, 2)
        generic_wood = ("木头" in goal or "原木" in goal) and not any(
            s in goal for s in ("橡木", "白桦", "云杉", "深色")
        )
        generic_plank = "木板" in goal and not any(
            s in goal for s in ("橡木", "白桦", "云杉", "深色")
        )
        return TaskPlan(
            goal=goal,
            player=player,
            owner=owner,
            generation=generation,
            max_steps=effective_steps,
            target_item=target_item,
            target_count=target_count,
            return_to_player=any(
                marker in goal.lower()
                for marker in ("回我身边", "回来找我", "return to me", "come back to me")
            ),
            deliver_to=deliver_to,
            batch=batch,
            generic_wood_goal=generic_wood and not batch,
            generic_plank_goal=generic_plank and not batch,
            navigation_target=parse_absolute_navigation(goal) if owner else None,
        )

    def _adapt_generic_wood_target(self, plan: TaskPlan, state: State) -> None:
        if not plan.target_item:
            return
        nearby = {r.name for r in state.resources}
        inv = self.data.normalize_inventory(state.inventory)
        if plan.generic_plank_goal:
            if inv.get("oak_log", 0) == 0 and "oak_log" not in nearby:
                for wood in ("birch_log", "spruce_log", "dark_oak_log", "jungle_log"):
                    if inv.get(wood, 0) > 0 or wood in nearby:
                        plan.target_item = wood.removesuffix("_log") + "_planks"
                        return
        if plan.generic_wood_goal:
            if "oak_log" not in nearby:
                for wood in ("birch_log", "spruce_log", "dark_oak_log", "jungle_log"):
                    if wood in nearby:
                        plan.target_item = wood
                        return

    def _build_item_goal_hint(self, plan: TaskPlan, state: State) -> ItemGoalPlan | None:
        if not plan.target_item:
            return None
        self._adapt_generic_wood_target(plan, state)
        inv = self.data.normalize_inventory(state.inventory)
        nearby = [r.name for r in state.resources]
        return plan_item_batch(
            self.data,
            plan.outstanding(),
            inv,
            nearby,
        )

    def _record_model_usage(self, plan: TaskPlan) -> None:
        usage = getattr(self.model, "last_usage", None)
        if isinstance(usage, Mapping):
            plan.prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
            plan.completion_tokens += int(usage.get("completion_tokens", 0) or 0)

    def _filter_tools_for_plan(self, plan: TaskPlan, all_tools: list[str]) -> list[str]:
        """Limit the model's tools for recognized navigation and item goals."""
        if plan.navigation_target is not None:
            return [tool for tool in all_tools if tool == "navigate_to"]
        if not plan.target_item:
            return all_tools
        allow_follow = any(m in plan.goal.lower() for m in FOLLOW_MARKERS)
        allow_navigate = without_coordinate_references(plan.goal) != plan.goal or any(
            m in plan.goal for m in ("坐标", "走到", "前往", "导航到", "移动到")
        )
        return [
            t
            for t in all_tools
            if (allow_follow or t != "follow")
            and (allow_navigate or t != "navigate_to")
            and t != "get_state"
        ]

    def _can_run_deterministic(self, plan: TaskPlan, allowed: set[str]) -> bool:
        if not (self.enable_deterministic and plan.owner and plan.target_item):
            return False
        if self.data.item_by_name(plan.target_item) is None:
            return False
        collect_skill = _find_skill(self.registry, allowed, ("collect", "mine", "gather"))
        craft_skill = _find_skill(self.registry, allowed, ("craft",))
        return collect_skill is not None or craft_skill is not None

    def _valid_item_decision(self, decision: Decision, tools: list[str]) -> bool:
        if (
            decision.tool is None
            or decision.tool not in tools
            or decision.tool in {"scan_surroundings", "hunt_food"}
            or not _is_item_workflow_tool(decision.tool)
        ):
            return False
        try:
            self.registry.skills[decision.tool].parameters.model_validate(decision.arguments)
        except ValidationError:
            return False
        return True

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
        except asyncio.CancelledError:
            self._cancel_plan(plan)
            caller = asyncio.current_task()
            if caller is not None and not caller.cancelling() and self._is_stale(plan):
                return plan
            raise
        except (GameError, ModelError) as exc:
            if self._is_stale(plan):
                return self._cancel_plan(plan)
            plan.termination = "failed"
            plan.final_reply = str(exc)
            raise
        finally:
            plan.phase = "idle"
            plan.active_skill_name = None
            plan.active_skill_cancellation = None
            if on_finish:
                on_finish(plan)

    def _is_stale(self, plan: TaskPlan) -> bool:
        return plan.generation != self.scheduler.generation

    def _cancel_plan(self, plan: TaskPlan) -> TaskPlan:
        plan.termination = "cancelled"
        plan.stop_reason = self.scheduler.stop_reason_for(plan.generation)
        plan.final_reply = ""
        plan.reply_generation = None
        return plan

    async def _decide_cancellable(
        self, plan: TaskPlan, messages: list[dict[str, str]], tools: list[str]
    ) -> Decision:
        return await self.scheduler.run_for_generation(
            plan.generation, self.model.decide(messages, tools=tools)
        )

    async def _observe(self, plan: TaskPlan) -> State:
        state = await self.scheduler.run_for_generation(plan.generation, self.game.state())
        if self._is_stale(plan):
            raise asyncio.CancelledError
        if plan.space.scope != (state.game_session, state.dimension):
            plan.seen_fingerprints.clear()
            plan.episode.misses.clear()
        plan.space.observe(state)
        self.world.observe(state, surface=plan.space.shaft_entry is None)
        self.stations.observe(state)
        return state

    async def _execute_loop(
        self,
        plan: TaskPlan,
        *,
        memory_context: Any,
        persona_prompt: str,
    ) -> TaskPlan:
        plan.reply_generation = plan.generation
        all_tools = [
            skill.name
            for skill in self.registry.skills.values()
            if plan.owner or not skill.owner_only
        ]
        tools = self._filter_tools_for_plan(plan, all_tools)
        position_query = "get_state" in tools and asks_current_position(plan.goal)
        if position_query:
            tools = ["get_state"]
        skills_catalog = self.registry.catalog()
        if (
            not position_query and not plan.navigation_target
            and "craft_item" in self.registry.skills
        ):
            entries = planner_catalog(
                plan.owner and self.enable_deterministic and "collect_block" in tools,
                plan.owner and "explore_area" in tools and "heading" in (
                    self.registry.skills["explore_area"].parameters.model_fields
                ),
            )
            tools = [entry["name"] for entry in entries] + tools
            skills_catalog = entries + skills_catalog
        context = SkillContext(self.game, self.scheduler, plan.player, plan.owner, plan.generation)
        open_ended = is_open_ended_request(plan.goal)
        max_model_turns = (
            max(plan.max_steps * 2, 14)
            if self.cognitive_mode == "advanced"
            else max(plan.max_steps + 2, 8)
        )

        if plan.episode.pending_transfer:
            plan.termination = "blocked"
            plan.final_reply = "上次交付中断，无法确认是否已经丢出物品。请先核对背包。"
            return plan

        if plan.survey is not None:
            return await self._survey(plan, context, plan.survey)

        # If resuming a deterministic item plan directly, skip Turn-1 re-intent call.
        if plan.deterministic_started and self._can_run_deterministic(plan, set(tools)):
            done = await self._run_deterministic_item_goal(plan, context, set(tools))
            if done is not None:
                return done

        while (
            len(plan.steps) < plan.max_steps
            and plan.model_calls < max_model_turns
            and time.monotonic() < plan.deadline
        ):
            if self._is_stale(plan):
                return self._cancel_plan(plan)

            state = await self._observe(plan)
            if not state.connected:
                plan.termination = "cancelled"
                plan.final_reply = "机器人当前未连接到世界。"
                return plan

            if plan.steps and any(
                step.tool not in {"get_state", "scan_surroundings", "explore_area"}
                for step in plan.steps
            ):
                tools = [name for name in tools if name != "obtain"]
            # Never condition semantic extraction on the first intermediate recipe step.
            offered = tools
            goal_hint = None
            if "obtain" in tools and not open_ended:
                offered = [t for t in tools if t not in {"craft_item", "smelt_item"}]
                if plan.target_item and not plan.navigation_target and not plan.return_to_player:
                    offered = [t for t in offered if t in {"obtain", "recipe", "locate"}]
            else:
                goal_hint = self._build_item_goal_hint(plan, state)
            extra_note = ""
            if position_query:
                extra_note = "请调用 get_state，使用实时坐标回答位置问题。"
            elif not plan.owner and state.action:
                extra_note = (
                    "当前仅对话，不改变正在进行的动作。优先直接回答玩家的问题，"
                    "谈感受时用自然语言，tool=null，不要用资源清单代替聊天。"
                )
            elif plan.navigation_target is not None:
                extra_note = f"单步导航目标为 {format_block(plan.navigation_target)}。"
            elif plan.target_item and plan.deliver_to and goal_hint and goal_hint.satisfied:
                if not plan.delivered:
                    extra_note = (
                        f"背包已有 {plan.target_item}×{plan.target_count}，"
                        f"请立即调用交付技能交给 {plan.deliver_to}（不要只回复文字）。"
                    )
            elif goal_hint and goal_hint.steps:
                extra_note = f"建议优先执行：{goal_hint.steps[0].detail}"

            candidates = (
                self.data.resolve_item_alias(_normalize_tools(plan.goal))
                if "recipe" in offered else ()
            )

            messages = self.context_builder.build_messages(
                player=plan.player,
                owner=plan.owner,
                text=plan.goal,
                state=state,
                skills_catalog=skills_catalog,
                memory_context=memory_context,
                persona_prompt=persona_prompt,
                goal_plan=goal_hint,
                goal_candidates=candidates,
                step_history=[s.summary() for s in plan.steps],
                last_result_json=plan.episode.feedback or plan.last_result_json,
                last_critique=plan.last_critique,
                extra_note=extra_note,
                allowed_tools=offered,
            )

            decision_scope = plan.space.scope
            plan.phase = "planning"
            decision = await self._decide_cancellable(plan, messages, offered)
            plan.model_calls += 1
            self._record_model_usage(plan)

            if self._is_stale(plan):
                return self._cancel_plan(plan)

            if position_query and (
                decision.tool != "get_state" or decision.arguments or decision.continue_task
            ):
                # A guessed location must never substitute for the current game state.
                decision = Decision(tool="get_state", arguments={}, reply="")

            if plan.navigation_target is not None and (
                decision.tool != "navigate_to" or decision.arguments != plan.navigation_target
            ):
                plan.last_critique = (
                    f"本次请求只包含导航到 {format_block(plan.navigation_target)}，"
                    "请使用 navigate_to 和该目标的绝对坐标。"
                )
                if not plan.last_failure and plan.grounding_retries < 1 and tools:
                    plan.grounding_retries += 1
                    continue
                plan.termination = "blocked"
                plan.final_reply = plan.last_failure or (
                    f"未能确认发起前往 {format_block(plan.navigation_target)} 的导航。"
                )
                return plan

            if decision.tool == "stop" and is_hypothetical(plan.goal):
                plan.termination = "completed"
                plan.final_reply = "收到明确的停止指令时，我会请求停止当前动作。"
                return plan

            state = await self._observe(plan)
            if not state.connected:
                plan.termination = "cancelled"
                plan.final_reply = "机器人当前未连接到世界。"
                return plan

            if decision_scope != plan.space.scope:
                return self._cancel_plan(plan)

            if decision.tool in {"obtain", "recipe", "locate"}:
                if decision.tool not in tools:
                    plan.termination = "blocked"
                    plan.final_reply = "当前请求不能执行这个操作。"
                    return plan
                try:
                    if decision.tool == "locate":
                        survey = SurveyObjective.model_validate(decision.arguments)
                        survey.names(self.data)
                        plan.survey = survey
                    elif decision.tool == "recipe":
                        query = RecipeQuery.model_validate(decision.arguments)
                        plan.final_reply = query.answer(self.data, state, plan.goal)
                        plan.termination = "completed"
                        return plan
                    else:
                        objective = InventoryObjective.model_validate(decision.arguments)
                        targets = objective.bind(self.data, state)
                        if plan.deliver_to and objective.additional:
                            raise ValueError("ambiguous delivery")
                        if plan.batch:
                            # Never discard an explicitly parsed quantity or member.
                            targets = plan.batch
                        elif plan.target_item and self._explicit_item_request(plan):
                            if plan.target_item not in dict(targets) and not (
                                plan.generic_wood_goal or plan.generic_plank_goal
                            ):
                                raise ValueError("conflicting goal")
                except ValueError:
                    if not plan.objective_retries:
                        plan.objective_retries += 1
                        plan.last_critique = (
                            "目标与原指令、物品目录或数量不符。请使用有效物品 ID 和 1 至 64 "
                            "的整数数量，列出全部最终目标。不能确认就询问玩家。"
                        )
                        continue
                    plan.termination = "blocked"
                    plan.final_reply = "我没能确认物品种类和数量，能再说一下具体需求吗？"
                    return plan
                if plan.survey is not None:
                    return await self._survey(plan, context, plan.survey)
                plan.target_item, plan.target_count = targets[0]
                plan.batch = targets if len(targets) > 1 else ()
                if plan.batch:
                    plan.generic_wood_goal = plan.generic_plank_goal = False
                plan.deterministic_started = True
                done = await self._run_deterministic_item_goal(plan, context, set(tools))
                if done is not None:
                    return done
                plan.termination = "blocked"
                plan.final_reply = "当前缺少执行这个目标所需的技能。"
                return plan

            if (
                not plan.steps
                and not open_ended
                and not plan.objective_retries
                and (
                    decision.tool is None
                    or (
                        decision.tool == "scan_surroundings"
                        and decision.tool in tools
                        and not decision.arguments
                    )
                    or (decision.tool == "explore_area" and plan.grounding_retries > 0)
                )
                and (plan.batch or self._explicit_item_request(plan))
                and self._can_run_deterministic(plan, set(tools))
            ):
                done = await self._run_deterministic_item_goal(plan, context, set(tools))
                if done is not None:
                    return done

            if decision.tool is None:
                if plan.last_failure:
                    plan.termination = "failed"
                    plan.final_reply = plan.last_failure
                    return plan
                conflict = conflicting_claim(
                    decision.reply,
                    state,
                    inventory=self.data.normalize_inventory(state.inventory),
                    mentioned_items=self.data.resolve_item_alias(decision.reply),
                    steps=plan.steps,
                )
                if conflict:
                    if (
                        conflict.critique
                        and plan.owner
                        and plan.grounding_retries < 1
                        and plan.generation == self.scheduler.generation
                    ):
                        plan.grounding_retries += 1
                        plan.last_critique = conflict.critique
                        continue
                    plan.termination = "blocked" if conflict.critique else "completed"
                    plan.final_reply = conflict.player_reply
                    return plan
                if plan.steps and plan.target_item:
                    goal_hint = self._build_item_goal_hint(plan, state)
                    if goal_hint and (
                        not goal_hint.satisfied or (plan.deliver_to and not plan.delivered)
                    ):
                        if plan.no_tool_turns == 0:
                            plan.no_tool_turns += 1
                            plan.last_critique = (
                                f"目标 {plan.target_item} 尚未完成，请核对库存和交付要求。"
                            )
                            continue
                        plan.termination = "blocked"
                        plan.final_reply = f"还未确认完成 {plan.target_item} 的任务目标。"
                        return plan
                plan.termination = "completed"
                plan.final_reply = (
                    decision.reply or plan.last_success or "任务已完成。"
                    if plan.steps
                    else decision.reply
                )
                return plan

            arrival_critique = premature_arrival(decision.reply, decision.tool, state, plan.steps)
            if arrival_critique and plan.owner and plan.generation == self.scheduler.generation:
                if plan.grounding_retries < 1:
                    plan.grounding_retries += 1
                    plan.last_critique = arrival_critique
                    continue
                plan.termination = "blocked"
                plan.final_reply = "我暂时无法确认已到达目的地。"
                return plan

            if decision.tool is not None:
                resolved_skill = self.registry.resolve(decision.tool)
                if resolved_skill is not None and resolved_skill.name != decision.tool:
                    decision = Decision(
                        tool=resolved_skill.name,
                        arguments=dict(decision.arguments),
                        reply=decision.reply,
                        continue_task=decision.continue_task,
                    )

            # Infer target_item/count from Turn-1 tool arguments if natural language omitted them.
            non_item_tools = {"scan_surroundings", "hunt_food"}
            item_decision = (
                plan.owner
                and not open_ended
                and decision.tool not in non_item_tools
                and (
                    decision.tool != "explore_area"
                    or (
                        bool(plan.target_item)
                        and (
                            not decision.arguments.get("category")
                            or decision.arguments.get("target")
                            or plan.batch
                            or self._explicit_item_request(plan)
                        )
                    )
                )
                and self._valid_item_decision(decision, tools)
            )
            if item_decision:
                if plan.target_item is None:
                    for key in ("item", "block", "target", "recipe"):
                        cand = decision.arguments.get(key)
                        if isinstance(cand, str) and self.data.item_by_name(cand):
                            drops = self.data.block_drops(cand) if self._is_ore(cand) else []
                            plan.target_item = (
                                drops[0]
                                if decision.tool == "collect_block" and len(drops) == 1
                                else cand
                            )
                            cnt = decision.arguments.get("count")
                            if isinstance(cnt, int) and cnt > 0:
                                plan.target_count = cnt
                            break
                elif (
                    not plan.batch
                    and parse_chinese_number(without_coordinate_references(plan.goal)) is None
                ):
                    cnt = decision.arguments.get("count")
                    target_arg = (
                        decision.arguments.get("item")
                        or decision.arguments.get("block")
                        or decision.arguments.get("target")
                    )
                    if (
                        isinstance(cnt, int)
                        and 1 < cnt <= 64
                        and isinstance(target_arg, str)
                        and (
                            target_arg == plan.target_item
                            or plan.target_item in self.data.block_drops(target_arg)
                        )
                    ):
                        plan.target_count = cnt

            if (
                not item_decision
                and plan.target_item
                and decision.tool == "explore_area"
                and decision.tool in tools
                and "navigate_to" not in tools
                and "follow" not in tools
                and not plan.steps
                and plan.grounding_retries == 0
            ):
                plan.grounding_retries += 1
                plan.last_critique = (
                    "探索参数未通过校验。请按技能定义用整数距离，或直接选择采集、制作、烧炼。"
                )
                continue

            if not plan.steps and item_decision and self._can_run_deterministic(plan, set(tools)):
                done = await self._run_deterministic_item_goal(plan, context, set(tools))
                if done is not None:
                    return done

            if decision.tool == "explore_area" and decision.tool in tools:
                schema = self.registry.skills[decision.tool].parameters
                if "heading" in schema.model_fields:
                    try:
                        schema.model_validate(decision.arguments)
                    except ValidationError:
                        pass  # The registry will reject malformed requests unchanged.
                    else:
                        decision = decision.model_copy(
                            update={"arguments": plan.episode.pivot(decision.arguments)}
                        )
            plan.no_tool_turns = 0
            canonical_args = json.dumps(decision.arguments, sort_keys=True, ensure_ascii=False)
            fp = _state_fingerprint(self.data, state)
            step_key = (decision.tool, canonical_args, fp)
            if step_key in plan.seen_fingerprints:
                if (
                    plan.owner
                    and (open_ended or self.cognitive_mode == "advanced")
                    and plan.repeat_pivots < 2
                ):
                    plan.repeat_pivots += 1
                    plan.last_critique = (
                        f"同一操作 {decision.tool} 在当前状态下已执行过且状态未变化。"
                        "请换一种策略（如先调用 scan_surroundings、换探索方向或类别、"
                        "改用其他技能，或向玩家坦诚说明原因）。"
                    )
                    continue
                plan.termination = "stalled"
                plan.final_reply = (
                    plan.last_failure or "动作请求重复且状态未推进，请换个指令或补充资源。"
                )
                return plan
            skill_obj = self.registry.skills.get(decision.tool)
            receipt = await self._act(plan, decision.tool, decision.arguments, context, state)
            if receipt is None:
                return plan
            result, post_state, verification = receipt.result, receipt.after, receipt.verdict
            plan.seen_fingerprints.add(step_key)

            if decision.continue_task and plan.episode.unchanged >= 4:
                plan.termination = "stalled"
                plan.final_reply = "已连续尝试多次，周围环境和背包都没有变化。"
                return plan
            if any(k in decision.tool.lower() for k in ("give", "deliver", "toss")):
                if verification.status == "succeeded":
                    plan.delivered = True
                    plan.receipt_confirmed = verification.receipt_confirmed
                    plan.target_verified = bool(
                        plan.target_item
                        and decision.arguments.get("item") == plan.target_item
                        and decision.arguments.get("count", 1) >= plan.target_count
                    )

            if verification.status in {"succeeded", "partial", "unverifiable"}:
                if plan.navigation_target is not None and verification.status == "succeeded":
                    plan.termination = "completed"
                    plan.final_reply = verification.evidence
                    return plan

                post_inv = self.data.normalize_inventory(post_state.inventory)
                if plan.target_item and post_inv.get(plan.target_item, 0) >= plan.target_count:
                    plan.target_verified = True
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
                if (
                    skill_obj is not None
                    and skill_obj.name == "scan_surroundings"
                    and plan.owner
                    and len(plan.steps) < plan.max_steps
                ):
                    plan.last_critique = (
                        f"环境扫描结果：{verification.evidence}。"
                        "请结合真实环境信息决定下一步行动（采集、狩猎或探索），或如果无法获取则说明原因并建议方案。"
                    )
                    continue
                if (
                    skill_obj is not None
                    and skill_obj.name == "explore_area"
                    and (open_ended or decision.arguments.get("category") == "food")
                    and plan.owner
                    and len(plan.steps) < plan.max_steps
                ):
                    goal_lower = plan.goal.lower()
                    food_req = decision.arguments.get("category") == "food" or any(
                        k in goal_lower for k in ("吃", "食物", "饿", "food", "hungry")
                    )
                    if result.data.get("found_target") and food_req:
                        discovered = result.data.get("discovered") or {}
                        found_json = json.dumps(discovered, ensure_ascii=False)
                        plan.last_critique = (
                            f"探索发现了可利用食物目标：{found_json}。"
                            "请立即采取 collect_block 或 hunt_food 等具体行动获取食物。"
                        )
                        continue
                    if (
                        not result.data.get("found_target")
                        and (food_req or self.cognitive_mode == "advanced")
                        and len(plan.steps) < 3
                    ):
                        plan.last_critique = (
                            "刚才这个方向暂未发现目标。请换个方向或方案继续尝试，"
                            "或向玩家自然说明当前周围情况。"
                        )
                        continue
                if not ((decision.continue_task or pending_delivery) and plan.owner):
                    plan.termination = (
                        "completed" if verification.status == "succeeded" else "blocked"
                    )
                    plan.final_reply = verification.evidence
                    return plan
            else:
                plan.replan_count += 1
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

    async def _run_deterministic_item_goal(
        self,
        plan: TaskPlan,
        context: SkillContext,
        allowed: set[str],
    ) -> TaskPlan | None:
        """Deterministically execute batched ItemGoal steps from live inventory & world state.

        Returns completed/cancelled/blocked TaskPlan, or None to fall back to LLM loop.
        """
        collect_skill = _find_skill(self.registry, allowed, ("collect", "mine", "gather"))
        craft_skill = _find_skill(self.registry, allowed, ("craft",))
        smelt_skill = _find_skill(self.registry, allowed, ("smelt",))
        deliver_skill = _find_skill(self.registry, allowed, ("give", "deliver"))
        explore_skill = _find_skill(self.registry, allowed, ("explore",))

        plan.deterministic_started = True
        blocked_blocks: list[str] = []
        navigation = self.registry.skills.get("navigate_to")
        region = None
        station_tried: set[str] = set()

        while len(plan.steps) < plan.max_steps and time.monotonic() < plan.deadline:
            if self._is_stale(plan):
                return self._cancel_plan(plan)

            state = await self._observe(plan)
            if not state.connected:
                plan.termination = "cancelled"
                plan.final_reply = "机器人当前未连接到世界。"
                return plan

            self._adapt_generic_wood_target(plan, state)
            if (cell := block_cell(state.position)) is not None:
                current_region = plan.space.region(cell)
                if region != current_region:
                    blocked_blocks = [
                        block for block in blocked_blocks if block in {"crafting_table", "furnace"}
                    ]
                    region = current_region
            inv = self.data.normalize_inventory(state.inventory)
            ready_inventory = dict(inv)
            for item in state.inventory:
                name, remaining = item.get("name"), item.get("durability_remaining")
                if (
                    isinstance(name, str)
                    and name != plan.target_item
                    and type(remaining) is int
                    and remaining <= 4
                    and type(item.get("count")) is int
                ):
                    ready_inventory[name] = max(0, ready_inventory.get(name, 0) - item["count"])
            if plan.guidance is not None and navigation is not None:
                waypoint, plan.guidance = plan.guidance, None
                result = await self._approach(plan, context, state, navigation, waypoint, radius=2)
                if result is None:
                    return plan
                if result.status != "succeeded":
                    return self._wait_for_help(plan, HelpRequest("route", plan.target_item))
                continue

            nearby = [r.name for r in state.resources]
            if plan.space.last_discovery is not None:
                discovered_at, discovered = plan.space.last_discovery
                if discovered_at == cell and discovered not in blocked_blocks:
                    nearby.append(discovered)
            goals = plan.outstanding()
            if plan.batch:
                plan.target_item, plan.target_count = next(
                    ((item, n) for item, n in goals if inv.get(item, 0) < n), goals[0]
                )
            dependencies = plan_item_batch(
                self.data,
                goals,
                ready_inventory,
                nearby,
                blocked_blocks=blocked_blocks,
            )
            next_step = dependencies.steps[0] if dependencies.steps else None
            ore_step = next(
                (
                    step
                    for step in dependencies.steps
                    if step.action == "collect" and any(self._is_ore(b) for b in step.source_blocks)
                ),
                None,
            )
            if ore_step and plan.space.shaft_entry is None:
                if not safe_to_work(state):
                    return self._wait_for_help(plan, HelpRequest("safety", ore_step.item))
                available_ores = tuple(b for b in ore_step.source_blocks if self._is_ore(b))
                preferred = next((b for b in available_ores if b in nearby), available_ores[0])
                required = tuple(
                    t
                    for t in self.data.required_tools_for_block(preferred)
                    if t.endswith("_pickaxe")
                )
                preparation = dependencies.steps[: dependencies.steps.index(ore_step)]
                # A materialized or reachable dependency is a reason to proceed.
                # Do not demand the final tool while its inputs are locally available.
                unseen = {
                    step.item for step in preparation
                    if step.action == "collect"
                    and not any(
                        source in nearby or self.world.recall(source)
                        for source in step.source_blocks
                    )
                }
                feasible = (
                    any(step.item in required for step in preparation)
                    and len(preparation) + len(unseen) < plan.max_steps - len(plan.steps)
                    and (not unseen or (len(unseen) == 1 and explore_skill is not None))
                )
                if required and not feasible and not self.data.can_harvest(
                    preferred, ready_inventory
                ):
                    return self._wait_for_help(plan, HelpRequest("tool", ore_step.item, required))

            if (
                next_step
                and next_step.item in STATIONS
                and next_step.item != plan.target_item
                and next_step.item not in nearby
                and next_step.item not in station_tried
                and navigation is not None
                and cell is not None
                and plan.space.shaft_entry is None
            ):
                vantage = self.stations.approach(next_step.item, cell)
                if vantage is not None:
                    station_tried.add(next_step.item)
                    if await self._approach(plan, context, state, navigation, vantage) is None:
                        return plan
                    continue

            if (
                plan.space.shaft_entry is not None
                and (
                    next_step is None
                    or next_step.action != "collect"
                    or not QUARRY_BLOCKS.intersection(next_step.source_blocks)
                )
                and navigation is not None
            ):
                if not await self._return_from_shaft(plan, context, navigation):
                    return plan
                continue

            # Goal item satisfied: handle optional delivery or finish cleanly!
            if next_step is None:
                if any(inv.get(item, 0) < n for item, n in goals):
                    if dependencies.missing_raw:
                        material, deficit = next(iter(dependencies.missing_raw.items()))
                        return self._wait_for_help(
                            plan,
                            HelpRequest.materials(
                                plan.target_item, material, deficit, inv.get(material, 0)
                            ),
                        )
                    plan.termination = "blocked"
                    plan.final_reply = "我还缺少完成任务所需的条件。"
                    return plan
                plan.target_verified = True
                if plan.deliver_to and not plan.delivered:
                    if deliver_skill is None:
                        plan.termination = "blocked"
                        plan.final_reply = (
                            f"已准备好 {plan.target_item}×{plan.target_count}，但尚未注册交付技能。"
                        )
                        return plan
                    args = _build_skill_args(
                        deliver_skill,
                        item_or_block=plan.target_item,
                        count=plan.target_count,
                        player=plan.deliver_to,
                    )
                    outcome = await self._execute_deterministic_step(
                        plan, deliver_skill, args, context, state
                    )
                    if outcome is None:
                        return plan  # cancelled
                    if outcome.status == "succeeded":
                        plan.confirmed_all &= bool(outcome.receipt_confirmed)
                        if len(goals) > 1:
                            plan.handed_over += 1
                            plan.target_verified = False
                            continue
                        plan.delivered = True
                        plan.receipt_confirmed = plan.confirmed_all
                        plan.termination = "completed"
                        plan.final_reply = outcome.evidence
                        return plan
                    plan.replan_count += 1
                    if plan.consecutive_failures >= 2 or not outcome.recoverable:
                        if plan.deliver_to not in state.players:
                            return self._wait_for_help(
                                plan, HelpRequest("player", plan.target_item)
                            )
                        plan.termination = "blocked"
                        plan.final_reply = plan.last_failure
                        return plan
                    continue

                if plan.return_to_player and not plan.returned_to_player:
                    if navigation is None:
                        return self._wait_for_help(plan, HelpRequest("route", plan.target_item))
                    if not await self._return_to_player(plan, context, state, navigation):
                        return plan
                    plan.returned_to_player = True
                    # A scaffold may have consumed the same blocks the owner requested.
                    continue
                plan.termination = "completed"
                plan.final_reply = (
                    f"当前背包有 {plan.target_item}×{inv.get(plan.target_item or '', 0)}"
                    f"（目标 {plan.target_count}）。"
                )
                return plan

            skill: Skill | None = None
            args: dict[str, Any] = {}
            chosen_block: str | None = None

            if next_step.action == "collect":
                if collect_skill is None:
                    return None
                if not next_step.source_blocks and next_step.item in dependencies.missing_raw:
                    return self._wait_for_help(
                        plan,
                        HelpRequest.materials(
                            plan.target_item,
                            next_step.item,
                            next_step.count,
                            inv.get(next_step.item, 0),
                        ),
                    )
                if navigation and not plan.space.shaft_entry and safe_to_work(state):
                    sources = next_step.source_blocks
                    if not any(b in nearby for b in sources):
                        for source in sources:
                            if source in blocked_blocks:
                                continue
                            if view := self.world.recall(source):
                                plan.space.resource_views.setdefault(source, view)
                            if point := plan.space.revisit(source):
                                await self._approach(plan, context, state, navigation, point)
                                if plan.termination:
                                    return plan
                                break
                        else:
                            point = None
                        if point:
                            continue
                if (
                    next_step.source_blocks
                    and next_step.source_blocks[0] in QUARRY_BLOCKS
                    and next_step.required_tool
                ):
                    chosen_block = next_step.source_blocks[0]
                    if not await self._prepare_quarry(
                        plan,
                        context,
                        state,
                        next_step,
                        ready_inventory,
                        nearby,
                        blocked_blocks,
                        navigation,
                        explore_skill,
                    ):
                        if plan.termination:
                            return plan
                        continue
                available_sources = [
                    b for b in next_step.source_blocks if b in nearby and b not in blocked_blocks
                ]
                if not chosen_block and available_sources:
                    chosen_block = available_sources[0]
                if not chosen_block:
                    primary = (
                        next_step.source_blocks[0] if next_step.source_blocks else next_step.item
                    )
                    if explore_skill is not None and (nearby or state.game_session):
                        search = plan.space.search(
                            primary,
                            state,
                            underground=primary in QUARRY_BLOCKS
                            and bool(next_step.required_tool)
                            and safe_to_work(state),
                        )
                        if search is not None:
                            outcome = await self._explore_goal(
                                plan, context, state, explore_skill, primary, search
                            )
                            if outcome is None:
                                return plan
                            continue
                    if self._is_ore(primary):
                        return self._wait_for_help(
                            plan,
                            HelpRequest("mine", next_step.item, tuple(next_step.source_blocks)),
                        )
                    chosen_block = primary
                skill = collect_skill
                args = _build_skill_args(
                    skill, item_or_block=chosen_block, count=min(64, next_step.count)
                )

            elif next_step.action == "craft":
                if craft_skill is None:
                    return None
                skill = craft_skill
                args = _build_skill_args(
                    skill,
                    item_or_block=next_step.item,
                    count=min(64, next_step.produced),
                    batches=next_step.batches,
                )

            elif next_step.action == "smelt":
                if smelt_skill is None:
                    plan.termination = "blocked"
                    plan.final_reply = f"需要烧炼 {next_step.item}，但尚未注册烧炼技能。"
                    return plan
                skill = smelt_skill
                args = _build_skill_args(skill, item_or_block=next_step.item, count=next_step.count)

            else:
                return None

            fp = _state_fingerprint(self.data, state)
            canonical_args = json.dumps(args, sort_keys=True, ensure_ascii=False)
            step_key = (skill.name, canonical_args, fp)
            if step_key in plan.seen_fingerprints:
                if chosen_block in QUARRY_BLOCKS and next_step.required_tool and explore_skill:
                    blocked_blocks.append(chosen_block)
                    continue
                if plan.space.shaft_entry is not None and navigation is not None:
                    if not await self._return_from_shaft(plan, context, navigation):
                        return plan
                if chosen_block and plan.space.searches[(chosen_block, "surface")] >= 2:
                    return self._wait_for_help(
                        plan,
                        HelpRequest.materials(
                            plan.target_item,
                            next_step.item,
                            next_step.count,
                            inv.get(next_step.item, 0),
                        ),
                    )
                plan.termination = "stalled"
                plan.final_reply = plan.last_failure or "执行状态未推进，任务已中止。"
                return plan
            outcome = await self._execute_deterministic_step(plan, skill, args, context, state)
            if outcome is None:
                return plan  # cancelled
            plan.seen_fingerprints.add(step_key)

            if outcome.status in {"succeeded", "partial", "unverifiable"}:
                if (
                    next_step.action == "collect"
                    and outcome.inventory_delta.get(next_step.item, 0) <= 0
                    and chosen_block
                    and chosen_block not in blocked_blocks
                ):
                    blocked_blocks.append(chosen_block)
                continue

            # Failure handling inside deterministic solver: fallback or explore.
            plan.replan_count += 1
            failure_text = plan.last_failure or ""
            if (
                next_step.action == "craft"
                and next_step.requires_table
                and "crafting_table" not in blocked_blocks
                and ("crafting_table" in failure_text or "工作台" in failure_text)
            ):
                blocked_blocks.append("crafting_table")
                continue
            if (
                next_step.action == "smelt"
                and "furnace" not in blocked_blocks
                and ("furnace" in failure_text or "熔炉" in failure_text)
            ):
                blocked_blocks.append("furnace")
                continue
            if chosen_block and chosen_block not in blocked_blocks:
                blocked_blocks.append(chosen_block)
            if chosen_block in QUARRY_BLOCKS and next_step.required_tool and explore_skill:
                # If the pick broke, rebuild it from live dependencies before relocating.
                if any(
                    name.endswith("_pickaxe") and delta < 0
                    for name, delta in outcome.inventory_delta.items()
                ):
                    blocked_blocks.remove(chosen_block)
                    plan.seen_fingerprints.discard(step_key)
                continue
            if next_step.action == "collect" and chosen_block and explore_skill is not None:
                search = plan.space.search(
                    chosen_block,
                    state,
                    underground=chosen_block in QUARRY_BLOCKS
                    and bool(next_step.required_tool)
                    and safe_to_work(state),
                )
                if search is not None:
                    exp_out = await self._explore_goal(
                        plan,
                        context,
                        await self._observe(plan),
                        explore_skill,
                        chosen_block,
                        search,
                        relocate=True,
                    )
                    if exp_out is None:
                        return plan
                    if exp_out.status == "succeeded":
                        blocked_blocks = [b for b in blocked_blocks if b != chosen_block]
                    continue

            if plan.space.shaft_entry is not None and navigation is not None:
                if not await self._return_from_shaft(plan, context, navigation):
                    return plan

            if chosen_block and self._is_ore(chosen_block):
                return self._wait_for_help(
                    plan, HelpRequest("mine", next_step.item, tuple(next_step.source_blocks))
                )
            if (
                chosen_block
                and next_step.item != plan.target_item
                and plan.space.searches[(chosen_block, "surface")] >= 2
            ):
                return self._wait_for_help(
                    plan,
                    HelpRequest.materials(
                        plan.target_item,
                        next_step.item,
                        next_step.count,
                        inv.get(next_step.item, 0),
                    ),
                )
            if not outcome.recoverable or plan.consecutive_failures >= 3:
                plan.termination = "blocked"
                plan.final_reply = plan.last_failure
                return plan

        if plan.space.shaft_entry is not None and navigation is not None:
            if not await self._return_from_shaft(plan, context, navigation):
                return plan
        # Verification is read-only. Finishing on the final permitted action counts.
        if not plan.deliver_to and not plan.return_to_player and not self._is_stale(plan):
            final = await self._observe(plan)
            held = self.data.normalize_inventory(final.inventory)
            if final.connected and all(held.get(k, 0) >= n for k, n in plan.outstanding()):
                plan.target_verified = True
                plan.termination = "completed"
                plan.final_reply = "背包已核对，物品准备好了。"
                return plan
        plan.termination = "budget_exhausted"
        plan.final_reply = plan.last_failure or "已达到决策步数上限。"
        return plan

    async def _survey(
        self, plan: TaskPlan, context: SkillContext, goal: SurveyObjective
    ) -> TaskPlan:
        """Advance an observation predicate. Movement alone is never success."""
        names = goal.names(self.data)
        state = await self._observe(plan)
        discoveries: list[dict] = []
        while state.connected:
            if match := goal.closest(self.data, state, discoveries):
                name, (x, y, z) = match
                en = english_for(plan.goal)
                label = item_label(name, self.data, english=en)
                pos = f"X {x} Y {y} Z {z}"
                plan.final_reply = (
                    f"I spotted {label} at {pos}." if en else f"在 {pos} 看到了{label}。"
                )
                plan.termination = "completed"
                return plan
            if len(plan.steps) >= plan.max_steps or time.monotonic() >= plan.deadline:
                plan.termination = "budget_exhausted"
                plan.final_reply = "探索预算已用完。"
                return plan
            if not safe_to_work(state):
                return self._wait_for_help(plan, HelpRequest("safety"))
            navigation = self.registry.skills.get("navigate_to")
            if navigation:
                for name in names:
                    if view := self.world.recall(name):
                        plan.space.resource_views.setdefault(name, view)
                point = next((p for k in names if (p := plan.space.revisit(k))), None)
                if point:
                    await self._approach(plan, context, state, navigation, point)
                    if plan.termination:
                        return plan
                    state = await self._observe(plan)
                    discoveries = []
                    continue
            search = plan.space.search(goal.target, state, underground=False)
            if not search:
                plan.termination = "blocked"
                plan.final_reply = (
                    "I couldn't confirm a location nearby." if english_for(plan.goal)
                    else "附近几个方向都找过了，还没确认位置。"
                )
                return plan
            args = {"target": names[0]} if len(names) == 1 else {"category": goal.target}
            args.update(strategy="surface", heading=search[1])
            receipt = await self._act(plan, "explore_area", args, context, state)
            if receipt is None:
                return plan
            state = receipt.after
            discovered = receipt.result.data.get("discovered")
            discoveries = (
                discovered[:64] if isinstance(discovered, list)
                and receipt.result.status == "succeeded" else []
            )
            if receipt.verdict.status == "failed":
                plan.replan_count += 1
                if not receipt.verdict.recoverable:
                    plan.termination = "blocked"
                    plan.final_reply = receipt.verdict.evidence
                    return plan
        return self._cancel_plan(plan)

    async def _prepare_quarry(
        self,
        plan: TaskPlan,
        context: SkillContext,
        state: State,
        step: GoalStep,
        inventory: Mapping[str, int],
        nearby: list[str],
        blocked: list[str],
        navigation: Skill | None,
        explore: Skill | None,
    ) -> bool:
        """True only when ready to collect. Otherwise stop or replan from new observations."""
        source = step.source_blocks[0]
        visible = source in nearby and source not in blocked
        safe = safe_to_work(state)
        if plan.space.shaft_entry and navigation and (not safe or not visible):
            if not await self._return_from_shaft(plan, context, navigation):
                return False
            if safe:
                return False
        if not safe:
            self._wait_for_help(plan, HelpRequest("safety", step.item))
            return False
        if not self.data.can_harvest(source, inventory):
            required = tuple(self.data.required_tools_for_block(source))
            self._wait_for_help(plan, HelpRequest("tool", source, required))
            return False
        if visible:
            return True
        if not explore or not (nearby or state.game_session or blocked):
            # A minimal adapter may only expose the collect skill's own local search.
            return True
        search = plan.space.search(source, state, underground=bool(navigation))
        relocate = source in blocked
        if search is None:
            search = plan.space.relocate_for_quarry(source)
            relocate = True
        if search is None:
            self._wait_for_help(
                plan,
                HelpRequest(
                    "mine",
                    step.item,
                    (source,),
                    step.count,
                    minimum_count=inventory.get(step.item, 0) + step.count,
                ),
            )
            return False
        result = await self._explore_goal(
            plan,
            context,
            state,
            explore,
            source,
            search,
            relocate=relocate,
        )
        if result and result.status == "succeeded" and source in blocked:
            blocked.remove(source)
        return False

    @staticmethod
    def _explicit_item_request(plan: TaskPlan) -> bool:
        # A model can decline based on a previous failure. Recheck clear owner requests
        # against live inventory instead of trusting stale dialogue.
        return bool(
            plan.target_item
            and plan.navigation_target is None
            and without_coordinate_references(plan.goal) == plan.goal
            and not is_hypothetical(plan.goal)
            and not re.search(r"[?？]|不要|不用|先别|取消|怎么|是否|能不能|\bif\b", plan.goal, re.I)
            and re.match(
                r"^(?:(?:请|帮我|请帮我|然后|你自己)?(?:从零开始)?(?:挖|采集|收集|找点|找些|做|制作|合成|烧炼|熔炼)"
                r"|(?:(?:please|help me)\s+)?(?:mine|collect|find|make|craft|smelt)\s+)",
                _normalize_tools(plan.goal.strip()),
                re.I,
            )
        )

    @staticmethod
    def _is_ore(block: str) -> bool:
        return block.endswith("_ore") or block == "ancient_debris"

    @staticmethod
    def _wait_for_help(plan: TaskPlan, request: HelpRequest) -> TaskPlan:
        plan.help = request
        plan.termination = "waiting_for_player"
        plan.final_reply = "正在等待玩家协助。"
        return plan

    async def _approach(
        self,
        plan: TaskPlan,
        context: SkillContext,
        state: State,
        skill: Skill,
        cell: Cell,
        *,
        radius: int = 0,
    ) -> VerificationOutcome | None:
        args: dict[str, Any] = dict(zip("xyz", cell, strict=True))
        fields = skill.parameters.model_fields
        if "walk_only" in fields:
            args["walk_only"] = True
        if radius and "radius" in fields:
            args["radius"] = radius
        return await self._execute_deterministic_step(plan, skill, args, context, state)

    async def _explore_goal(
        self,
        plan: TaskPlan,
        context: SkillContext,
        state: State,
        skill: Skill,
        material: str,
        search: tuple[Literal["surface", "stairs"], int],
        *,
        relocate: bool = False,
    ) -> VerificationOutcome | None:
        strategy, heading = search
        args = _build_skill_args(skill, target=material)
        if "strategy" in skill.parameters.model_fields:
            args["strategy"] = strategy
        if "heading" in skill.parameters.model_fields:
            args["heading"] = heading
        if self._is_ore(material) and "distance" in skill.parameters.model_fields:
            args["distance"] = 12
        if relocate and "relocate" in skill.parameters.model_fields:
            args["relocate"] = True
        outcome = await self._execute_deterministic_step(plan, skill, args, context, state)
        if outcome is not None:
            result = SkillResult.model_validate_json(plan.last_result_json)
            if strategy == "stairs":
                effective_heading = result.data.get("heading", heading)
                plan.space.record_stairs(result.data.get("trail", []), effective_heading)
            found_at = block_cell(result.data.get("position"))
            if outcome.status == "succeeded" and found_at and result.data.get("found_target"):
                plan.space.last_discovery = (found_at, material)
        return outcome

    @staticmethod
    def _player_distance(state: State, player: str) -> float:
        # Use fractional positions for arrival. Block coordinates are pathfinding targets.
        position = state.position
        target = state.player_positions.get(player)
        if not position or not target:
            return math.inf
        return math.dist([position[axis] for axis in "xyz"], [target[axis] for axis in "xyz"])

    async def _return_to_player(
        self, plan: TaskPlan, context: SkillContext, state: State, navigation: Skill
    ) -> bool:
        """Recheck the moving player and allow one local climb out of an open quarry."""
        for attempt in range(2):
            cell = block_cell(state.position)
            owner = block_cell(state.player_positions.get(plan.player))
            if cell is None or owner is None:
                self._wait_for_help(plan, HelpRequest("player", plan.target_item))
                return False
            distance = self._player_distance(state, plan.player)
            if distance <= 3:
                return True
            if distance > 24 or not safe_to_work(state):
                break
            outcome = await self._approach(plan, context, state, navigation, owner, radius=2)
            if outcome is None:
                return False
            state = await self._observe(plan)
            cell = block_cell(state.position)
            owner = block_cell(state.player_positions.get(plan.player))
            if cell is None or owner is None:
                self._wait_for_help(plan, HelpRequest("player", plan.target_item))
                return False
            if self._player_distance(state, plan.player) <= 3:
                return True
            if attempt or not safe_to_work(state) or len(plan.steps) + 2 >= plan.max_steps:
                break
            rise = owner[1] - cell[1]
            if outcome.status == "succeeded":
                continue  # The player moved during our approach.
            if not 2 <= rise <= 5:
                break
            # An ordinary walk could not leave the depression. Only the local uphill
            # waypoint is eligible for v2's protected scaffold / staircase fallback.
            axis = max((0, 2), key=lambda i: abs(owner[i] - cell[i]))
            exit_point = list(cell)
            exit_point[axis] += rise if owner[axis] >= cell[axis] else -rise
            exit_point[1] = owner[1]
            plan.replan_count += 1
            climb = await self._execute_deterministic_step(
                plan, navigation, dict(zip("xyz", exit_point, strict=True)), context, state
            )
            if climb is None:
                return False
            state = await self._observe(plan)
            if time.monotonic() >= plan.deadline:
                break
        self._wait_for_help(plan, HelpRequest("route", plan.target_item))
        return False

    async def _return_from_shaft(
        self, plan: TaskPlan, context: SkillContext, navigation: Skill
    ) -> bool:
        entry = plan.space.shaft_entry
        if entry is None:
            return True
        current = await self._observe(plan)
        if plan.space.shaft_entry != entry:
            return True
        # Try the full walking route first. If it is blocked or too long, use
        # the exact cells previously traversed, from the closest back to entry.
        trail = plan.space.shaft_trail
        start_cell = block_cell(current.position)
        waypoints = [entry]
        if trail and start_cell:
            closest = min(
                range(len(trail)),
                key=lambda index: sum(
                    (a - b) ** 2 for a, b in zip(trail[index], start_cell, strict=True)
                ),
            )
            waypoints.extend(reversed(trail[1 : closest + 1]))
            waypoints.append(entry)

        for index, waypoint in enumerate(waypoints):
            if block_cell(current.position) == waypoint:
                if waypoint == entry:
                    plan.space.leave_shaft()
                    return True
                continue
            args: dict[str, Any] = dict(zip("xyz", waypoint, strict=True))
            if "walk_only" in navigation.parameters.model_fields:
                args["walk_only"] = True
            outcome = await self._execute_deterministic_step(
                plan, navigation, args, context, current
            )
            if outcome is None:
                return False
            if outcome.status != "succeeded" and index > 0:
                if "walk_only" not in args:
                    break
                current = await self._observe(plan)
                del args["walk_only"]
                outcome = await self._execute_deterministic_step(
                    plan, navigation, args, context, current
                )
                if outcome is None:
                    return False
                if outcome.status != "succeeded":
                    break
            if outcome.status == "succeeded" and waypoint == entry:
                plan.space.leave_shaft()
                return True
            current = await self._observe(plan)
            if not current.connected or plan.space.shaft_entry != entry:
                break
        plan.termination = "blocked"
        plan.final_reply = "我现在没能沿来路安全返回。"
        return False

    def _owns_single_stop(self, generation_before: int, result: SkillResult, *, tool: str) -> bool:
        """True when this result is the only generation bump and still current.

        The scheduler stamps the generation advanced by this request. A later
        preempt or external stop makes the stamp stale.
        """
        stamped = result.data.get("stop_generation")
        current = self.scheduler.generation
        if stamped is None:
            return (
                result.status == "timed_out"
                and "cancel_confirmed" in result.data
                and current == generation_before
            )
        if stamped != current or current != generation_before + 1:
            return False
        return tool == "stop" or result.status == "timed_out"

    @staticmethod
    def _controlled_stop_message(result: SkillResult) -> str:
        if result.message:
            return result.message
        if result.status == "timed_out":
            return "技能执行超时。"
        if result.status == "failed":
            return "游戏端尚未确认停止。"
        if result.status == "cancelled":
            return "动作已取消。"
        return "当前没有正在执行的动作。"

    def _stage_controlled_stop(self, plan: TaskPlan, result: SkillResult) -> None:
        message = self._controlled_stop_message(result)
        plan.final_reply = message
        if result.status == "cancelled":
            plan.termination = "cancelled"
            return
        if result.status in {"failed", "timed_out"}:
            plan.termination = "failed"
            plan.last_failure = message
            return
        plan.termination = "completed"

    def _finish_owned_stop(
        self,
        plan: TaskPlan,
        tool: str,
        arguments: dict[str, Any],
        pre_state: State,
        result: SkillResult,
        generation_before: int,
    ) -> bool:
        """Record a stop using its cancellation acknowledgement."""
        if not self._owns_single_stop(generation_before, result, tool=tool):
            return False
        self._stage_controlled_stop(plan, result)
        plan.reply_generation = result.data.get("stop_generation", generation_before)
        plan.stop_reason = "skill_timeout" if result.status == "timed_out" else "player_stop"
        verification = self.verifier.verify(tool, arguments, pre_state, pre_state, result)
        plan.steps.append(
            TaskStep(
                index=len(plan.steps) + 1,
                tool=tool,
                arguments=dict(arguments),
                status=result.status,
                message=result.message,
                verification=verification,
            )
        )
        plan.last_result_json = result.model_dump_json()
        if result.status in {"failed", "timed_out"}:
            plan.last_critique = verification.critique
        return True

    async def _execute_deterministic_step(
        self,
        plan: TaskPlan,
        skill: Skill,
        args: dict[str, Any],
        context: SkillContext,
        pre_state: State,
    ) -> VerificationOutcome | None:
        plan.deterministic_steps += 1
        receipt = await self._act(plan, skill.name, args, context, pre_state)
        return receipt.verdict if receipt else None

    async def _act(
        self, plan: TaskPlan, tool: str, args: dict[str, Any],
        context: SkillContext, pre_state: State,
    ) -> Receipt | None:
        """Single dispatch/observe/commit boundary for model and dependency actions."""
        if self._is_stale(plan):
            self._cancel_plan(plan)
            return None
        if time.monotonic() >= plan.deadline:
            plan.termination = "budget_exhausted"
            plan.final_reply = "任务已达到时间上限。"
            return None
        plan.skill_calls += 1
        skill = self.registry.skills.get(tool)
        generation_before = self.scheduler.generation
        plan.phase = "executing"
        plan.active_skill_name = tool
        plan.active_skill_cancellation = skill.cancellation if skill else None
        if self.on_step and skill and skill.owner_only:
            self.on_step(plan, tool, "executing")
        plan.episode.pending_transfer = tool == "give_item"
        try:
            result = await self.registry.run(tool, args, context)
        finally:
            plan.active_skill_name = None
            plan.active_skill_cancellation = None
        if self._finish_owned_stop(
            plan, tool, dict(args), pre_state, result, generation_before
        ):
            return None
        if self._is_stale(plan):
            self._cancel_plan(plan)
            return None

        post_state = await self._observe(plan)
        if (pre_state.game_session, pre_state.dimension) != (
            post_state.game_session, post_state.dimension
        ):
            self._cancel_plan(plan)
            return None
        verification = self.verifier.verify(tool, args, pre_state, post_state, result)
        receipt = Receipt(result, post_state, verification)
        plan.episode.pending_transfer = False
        plan.episode.record(tool, args, pre_state, receipt)
        plan.steps.append(
            TaskStep(
                index=len(plan.steps) + 1,
                tool=tool,
                arguments=dict(args),
                status=result.status,
                message=result.message,
                verification=verification,
            )
        )
        if self.on_step and skill and skill.owner_only:
            self.on_step(plan, tool, verification.status)
        plan.last_result_json = result.model_dump_json()

        if verification.status == "cancelled" or result.status == "cancelled":
            plan.termination = "cancelled"
            plan.final_reply = result.message or "动作已取消。"
            return None
        if verification.status == "running":
            plan.termination = "continuous_started"
            plan.final_reply = verification.evidence
            return None

        if verification.status in {"succeeded", "partial", "unverifiable"}:
            plan.last_failure = ""
            plan.consecutive_failures = 0
            plan.last_success = verification.evidence
            plan.last_critique = verification.critique
        else:
            plan.consecutive_failures += 1
            plan.last_failure = verification.evidence
            plan.last_critique = verification.critique
        return receipt
