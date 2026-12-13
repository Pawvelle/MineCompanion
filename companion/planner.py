"""Hybrid multi-step task planner, deterministic ItemGoal executor, and replanner.

Combines Mindcraft's `item_goal.js` deterministic dependency execution
(commit e1c1fc3ffa, MIT License), Mindcraft CE's `TaskAgent` budget/stall/
filtered-tool loop (commit 9da32467, MIT License), and Voyager's rollout &
critique feedback loop (commit 55e45a88, MIT License).
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Callable, Mapping
from typing import Any, Literal

from pydantic import ValidationError

from .action_runtime import ActionRuntime, TaskPlan, TaskStep, TerminationReason, state_fingerprint
from .client import GameClient, GameError
from .context import ContextBuilder
from .dialogue import direct_stock_query
from .grounding import asks_current_position, conflicting_claim, is_hypothetical, premature_arrival
from .item_goal import ItemGoalPlan, plan_item_batch
from .knowledge import is_open_ended_request
from .mcdata import GameData, parse_chinese_number
from .models import ModelClient, ModelError
from .objectives import (
    InventoryObjective,
    RecipeQuery,
    SurveyObjective,
    TransferObjective,
    planner_catalog,
)
from .registry import SkillContext, SkillRegistry
from .scheduler import TaskScheduler
from .schemas import Decision, State
from .skills.navigation import (
    format_block,
    parse_absolute_navigation,
    without_coordinate_references,
)
from .verifier import ExecutionVerifier
from .world_policy import WorldPolicy, find_skill

__all__ = ["TaskPlan", "TaskRunner", "TaskStep", "TerminationReason", "parse_goal_intent"]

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


def _normalize_tools(text: str) -> str:
    # Correct common IME substitutions only after a tool material.
    text = re.sub(r"(木|石|铁|金|铜)[稿搞]", r"\1镐", text)
    return re.sub(r"(?:使用|用|拿着)(?:钻石|木|石|铁|金|铜)镐(?:去|来)?(?=挖|采集)", "", text)


def _craft_batch(
    data: GameData, text: str, *, allow_single: bool = False
) -> tuple[tuple[str, int], ...]:
    """Bind only complete crafting requests with named outputs and exact quantities."""
    match = re.fullmatch(
        r"(?:请|帮我|给我|从零开始|采集|收集|先|你|自己|\s)*"
        r"(?:制作|做|合成|打造)(.+?)(?:并|然后|再)?(?:拿给我|交给我|给我)?[。！!]*",
        _normalize_tools(text.strip()),
    )
    if not match:
        return ()
    parts = re.split(r"以及|和|、|还有|及|[，,](?:再|然后)?(?:做|制作|合成)?", match[1])
    if not (1 if allow_single else 2) <= len(parts) <= 6:
        return ()
    counts: dict[str, int] = {}
    for part in parts:
        entry = re.fullmatch(
            r"([一二两三四五六七八九十0-9]{1,3}[个把块根份张支]?)?(.+)", re.sub(r"\s+", "", part)
        )
        if not entry or entry[2] not in data.aliases:
            return ()
        name = data.aliases[entry[2]][0]
        if not data.recipes_for(name):
            return ()
        amount = entry[1] or ""
        digits = amount.rstrip("个把块根份张支")
        if digits.isdecimal() and not 1 <= int(digits) <= 64:
            return ()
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


def _imperative(text: str, *, routing: bool) -> bool:
    """Narrow tool choices more readily than inferring authorization to act."""
    stem = re.sub(
        r"^(?:(?:please|help me)\s+|(?:请帮我|请|帮我|然后|你自己)?(?:从零开始)?)",
        "",
        _normalize_tools(text.strip().lower()),
        count=1,
    )
    if routing:
        return any(
            stem.startswith(verb + " " if verb.isascii() else verb)
            for verb in (*CRAFT_VERBS, *SMELT_VERBS)
            if verb != "find" and not verb.startswith("找")
        )
    return bool(
        re.match(
            r"^(?:挖|采集|收集|找点|找些|做|制作|合成|烧炼|熔炼|(?:mine|collect|make|craft|smelt)\s+)",
            stem,
        )
    )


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
        self.runtime = ActionRuntime(game, registry, scheduler, verifier, on_step)
        self.enable_deterministic = enable_deterministic
        self.cognitive_mode = cognitive_mode
        self.policy = WorldPolicy(self.runtime, data)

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

    def _build_item_goal_hint(self, plan: TaskPlan, state: State) -> ItemGoalPlan | None:
        if not plan.target_item:
            return None
        self.policy.adapt_target(plan, state)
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
        collect_skill = find_skill(self.registry, allowed, ("collect", "mine", "gather"))
        craft_skill = find_skill(self.registry, allowed, ("craft",))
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
            self.runtime.cancel_plan(plan)
            caller = asyncio.current_task()
            if caller is not None and not caller.cancelling() and self.runtime.is_stale(plan):
                return plan
            raise
        except (GameError, ModelError) as exc:
            if self.runtime.is_stale(plan):
                return self.runtime.cancel_plan(plan)
            plan.termination = "failed"
            plan.final_reply = str(exc)
            raise
        finally:
            plan.phase = "idle"
            plan.active_skill_name = None
            plan.active_skill_cancellation = None
            if on_finish:
                on_finish(plan)

    async def _decide_cancellable(
        self, plan: TaskPlan, messages: list[dict[str, str]], tools: list[str]
    ) -> Decision:
        return await self.scheduler.run_for_generation(
            plan.generation, self.model.decide(messages, tools=tools)
        )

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
            not position_query
            and not plan.navigation_target
            and "craft_item" in self.registry.skills
        ):
            entries = planner_catalog(
                plan.owner and self.enable_deterministic and "collect_block" in tools,
                plan.owner
                and "explore_area" in tools
                and "heading" in self.registry.skills["explore_area"].parameters.model_fields,
                allow_transfer=bool(plan.deliver_to),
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
            return await self.policy.survey(plan, context, plan.survey)

        if (
            not plan.steps
            and not plan.target_item
            and not plan.navigation_target
            and "get_state" in tools
            and not is_hypothetical(plan.goal)
            and direct_stock_query(plan.goal)
        ):
            state = await self.runtime.observe(plan)
            if not state.connected:
                return self.runtime.cancel_plan(plan)
            receipt = await self.runtime.act(plan, "get_state", {}, context, state)
            if receipt:
                plan.termination = (
                    "completed" if receipt.verdict.status == "succeeded" else "failed"
                )
                plan.final_reply = receipt.verdict.evidence or "暂时无法确认背包。"
            return plan

        # If resuming a deterministic item plan directly, skip Turn-1 re-intent call.
        if plan.deterministic_started and self._can_run_deterministic(plan, set(tools)):
            done = await self.policy.pursue(plan, context, set(tools))
            if done is not None:
                return done

        while (
            len(plan.steps) < plan.max_steps
            and plan.model_calls < max_model_turns
            and time.monotonic() < plan.deadline
        ):
            if self.runtime.is_stale(plan):
                return self.runtime.cancel_plan(plan)

            state = await self.runtime.observe(plan)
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
                    # Keep only goal types consistent with the speaker's request.
                    # A read-only lookup can never discharge an acquisition.
                    if plan.batch or self._explicit_item_request(plan, routing=True):
                        offered = ["obtain"]
                    else:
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
            elif plan.deliver_to and "obtain" in offered:
                extra_note = (
                    "obtain 参数 deliver 表示是否把成品丢给玩家。"
                    "明确要求交付填 true，自己保管或仅代为制作填 false。"
                )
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
                if "recipe" in offered or "obtain" in offered
                else ()
            )

            focus = self.runtime.world.focus
            references = (
                focus.references(plan.player)
                if focus and plan.owner and "obtain" in offered and not candidates
                else {}
            )
            if "obtain" in offered and not (candidates or references or open_ended):
                extra_note += (
                    "未找到明确物品名或上次成品。可按本轮具体用途推断，"
                    "没有明确对象或用途时用 tool=null 询问玩家，不要根据背包或环境猜测。"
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
                references=references,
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

            if self.runtime.is_stale(plan):
                return self.runtime.cancel_plan(plan)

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

            state = await self.runtime.observe(plan)
            if not state.connected:
                plan.termination = "cancelled"
                plan.final_reply = "机器人当前未连接到世界。"
                return plan

            if decision_scope != plan.space.scope:
                return self.runtime.cancel_plan(plan)

            if decision.tool in {"obtain", "recipe", "locate"}:
                if decision.tool not in tools:
                    plan.termination = "blocked"
                    plan.final_reply = "当前请求不能执行这个操作。"
                    return plan
                try:
                    if decision.tool == "locate":
                        if "locate" not in offered:
                            raise ValueError("observation is not acquisition")
                        survey = SurveyObjective.model_validate(decision.arguments)
                        survey.names(self.data)
                        plan.survey = survey
                    elif decision.tool == "recipe":
                        query = RecipeQuery.model_validate(decision.arguments)
                        answer = query.answer(self.data, state, plan.goal)
                        if (
                            "obtain" in offered
                            and self._explicit_item_request(plan)
                            and not open_ended
                            and not plan.objective_retries
                        ):
                            # A recipe answers a question but cannot prove fulfillment.
                            plan.objective_retries += 1
                            plan.last_critique = (
                                "只查到了配方。若玩家要实际制作，用 obtain 指定全部成品；"
                                "若只在咨询，则回答问题，不执行。"
                            )
                            continue
                        if "recipe" not in offered:
                            raise ValueError("lookup is not acquisition")
                        plan.final_reply = answer
                        plan.termination = "completed"
                        return plan
                    else:
                        schema = TransferObjective if plan.deliver_to else InventoryObjective
                        objective = schema.model_validate(decision.arguments)
                        # Bind an unambiguous named product before the model can
                        # substitute a raw ingredient or an unrelated quantity.
                        if (
                            offered == ["obtain"]
                            and plan.owner
                            and not plan.deliver_to
                            and not plan.generic_plank_goal
                            and not plan.generic_wood_goal
                            and self._explicit_item_request(plan)
                        ):
                            exact = plan.batch or _craft_batch(
                                self.data, plan.goal, allow_single=True
                            )
                            if exact:
                                objective = InventoryObjective(items=dict(exact))
                        transfer = isinstance(objective, TransferObjective) and objective.deliver
                        if references and (
                            focus is not self.runtime.world.focus
                            or not focus.references(plan.player)
                        ):
                            raise ValueError("expired reference")
                        targets = objective.bind(self.data, state, {} if transfer else references)
                        if transfer and objective.additional:
                            raise ValueError("ambiguous delivery")
                        if plan.batch:
                            # Never discard an explicitly parsed quantity or member.
                            targets = InventoryObjective(
                                items=dict(plan.batch), additional=objective.additional
                            ).bind(self.data, state)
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
                    return await self.policy.survey(plan, context, plan.survey)
                if not self._grounded_budget(
                    plan, state, targets, candidates, references, open_ended
                ):
                    return self._clarify(plan)
                if not transfer:
                    plan.deliver_to = None
                plan.target_item, plan.target_count = targets[0]
                plan.batch = targets if len(targets) > 1 else ()
                if plan.batch:
                    plan.generic_wood_goal = plan.generic_plank_goal = False
                plan.deterministic_started = True
                done = await self.policy.pursue(plan, context, set(tools))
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
                done = await self.policy.pursue(plan, context, set(tools))
                if done is not None:
                    return done

            if decision.tool is None:
                if plan.last_failure:
                    plan.termination = "failed"
                    plan.final_reply = plan.last_failure
                    return plan
                if (
                    is_hypothetical(plan.goal)
                    and not plan.grounding_retries
                    and getattr(self.model, "local", False)
                ):
                    facts = []
                    for item in self.data.resolve_item_alias(decision.reply):
                        if self.data.recipes_for(item) or self.data.smelting_source(item):
                            facts.append(RecipeQuery(item=item).answer(self.data, state, plan.goal))
                        if len(facts) == 3:
                            break
                    if facts:
                        plan.grounding_retries += 1
                        plan.last_critique = (
                            "只给建议，不调用工具。按实际配方检查资源限制，"
                            "说明还缺什么，不要假定材料齐全。" + " ".join(facts)
                        )
                        continue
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
                            drops = self.data.block_drops(cand) if self.policy.is_ore(cand) else []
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
                if not self._grounded_budget(
                    plan, state, plan.outstanding(), candidates, references, open_ended
                ):
                    return self._clarify(plan)
                done = await self.policy.pursue(plan, context, set(tools))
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
            fp = state_fingerprint(self.data, state)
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
            receipt = await self.runtime.act(
                plan, decision.tool, decision.arguments, context, state
            )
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

    def _grounded_budget(
        self,
        plan: TaskPlan,
        state: State,
        targets: tuple[tuple[str, int], ...],
        candidates: tuple[str, ...] | list[str],
        references: dict[str, str],
        open_ended: bool,
    ) -> bool:
        """Budget implicit substitutions by both operations and raw units.

        A single collection can modify many blocks. No estimate can authorize
        handing items to someone else. Explicitly named items use normal limits.
        """
        if open_ended or all(
            name in candidates
            or name in references.values()
            or (candidates and name == plan.target_item)
            for name, _ in targets
        ):
            return True
        if plan.deliver_to or not plan.owner:
            return False
        estimate = plan_item_batch(
            self.data,
            targets,
            self.data.normalize_inventory(state.inventory),
            [r.name for r in state.resources],
        )
        effort = sum(estimate.missing_raw.values()) + len(estimate.steps)
        return effort <= plan.max_steps - len(plan.steps)

    @staticmethod
    def _clarify(plan: TaskPlan) -> TaskPlan:
        plan.termination = "blocked"
        plan.final_reply = (
            "Which item do you mean, and how many?"
            if plan.goal.isascii()
            else "你想要哪种物品，大概需要多少？"
        )
        return plan

    @staticmethod
    def _explicit_item_request(plan: TaskPlan, *, routing: bool = False) -> bool:
        # A model can decline based on a previous failure. Recheck clear owner requests
        # against live inventory instead of trusting stale dialogue.
        return bool(
            plan.target_item
            and plan.navigation_target is None
            and without_coordinate_references(plan.goal) == plan.goal
            and not is_hypothetical(plan.goal)
            and not re.search(r"[?？]|不要|不用|先别|取消|怎么|是否|能不能|\bif\b", plan.goal, re.I)
            and not any(q in plan.goal for q in QUERY_ONLY_MARKERS)
            and _imperative(plan.goal, routing=routing)
        )
