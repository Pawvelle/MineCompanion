"""Closed-loop pursuit of inventory and observation goals using approved skills."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Mapping
from typing import Any, Literal

from .action_runtime import ActionRuntime, TaskPlan, state_fingerprint
from .cooperation import QUARRY_BLOCKS, STATIONS, HelpRequest, safe_to_work
from .dialogue import english_for, item_label
from .item_goal import GoalStep, plan_item_batch
from .mcdata import GameData
from .objectives import SurveyObjective
from .registry import Skill, SkillContext, SkillRegistry
from .schemas import SkillResult, State
from .verifier import VerificationOutcome
from .world import Cell, block_cell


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


def find_skill(
    registry: SkillRegistry, allowed: set[str], keywords: tuple[str, ...]
) -> Skill | None:
    for skill in registry.skills.values():
        if skill.name in allowed and any(k in skill.name.lower() for k in keywords):
            return skill
    return None


class WorldPolicy:
    def __init__(self, runtime: ActionRuntime, data: GameData) -> None:
        self.runtime = runtime
        self.registry = runtime.registry
        self.data = data

    def adapt_target(self, plan: TaskPlan, state: State) -> None:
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

    async def pursue(
        self,
        plan: TaskPlan,
        context: SkillContext,
        allowed: set[str],
    ) -> TaskPlan | None:
        """Deterministically execute batched ItemGoal steps from live inventory & world state.

        Returns completed/cancelled/blocked TaskPlan, or None to fall back to LLM loop.
        """
        collect_skill = find_skill(self.registry, allowed, ("collect", "mine", "gather"))
        craft_skill = find_skill(self.registry, allowed, ("craft",))
        smelt_skill = find_skill(self.registry, allowed, ("smelt",))
        deliver_skill = find_skill(self.registry, allowed, ("give", "deliver"))
        explore_skill = find_skill(self.registry, allowed, ("explore",))

        plan.deterministic_started = True
        blocked_blocks: list[str] = []
        navigation = self.registry.skills.get("navigate_to")
        region = None
        station_tried: set[str] = set()

        while len(plan.steps) < plan.max_steps and time.monotonic() < plan.deadline:
            if self.runtime.is_stale(plan):
                return self.runtime.cancel_plan(plan)

            state = await self.runtime.observe(plan)
            if not state.connected:
                plan.termination = "cancelled"
                plan.final_reply = "机器人当前未连接到世界。"
                return plan

            self.adapt_target(plan, state)
            if (cell := block_cell(state.position)) is not None:
                current_region = plan.space.region(cell)
                if region != current_region:
                    blocked_blocks = [
                        block for block in blocked_blocks if block in {"crafting_table", "furnace"}
                    ]
                    region = current_region
            inv = self.data.normalize_inventory(state.inventory)
            plan.episode.last_stock = inv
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
                source_evidence=self.runtime.world.confidence(state),
            )
            next_step = dependencies.steps[0] if dependencies.steps else None
            ore_step = next(
                (
                    step
                    for step in dependencies.steps
                    if step.action == "collect" and any(self.is_ore(b) for b in step.source_blocks)
                ),
                None,
            )
            if ore_step and plan.space.shaft_entry is None:
                if not safe_to_work(state):
                    return self._wait_for_help(plan, HelpRequest("safety", ore_step.item))
                available_ores = tuple(b for b in ore_step.source_blocks if self.is_ore(b))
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
                    step.item
                    for step in preparation
                    if step.action == "collect"
                    and not any(
                        source in nearby or self.runtime.world.recall(source)
                        for source in step.source_blocks
                    )
                }
                feasible = (
                    any(step.item in required for step in preparation)
                    and len(preparation) + len(unseen) < plan.max_steps - len(plan.steps)
                    and (not unseen or (len(unseen) == 1 and explore_skill is not None))
                )
                if (
                    required
                    and not feasible
                    and not self.data.can_harvest(preferred, ready_inventory)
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
                vantage = self.runtime.stations.approach(next_step.item, cell)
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
                plan.verified_stock = {name: inv[name] for name, _ in goals}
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
                            if view := self.runtime.world.recall(source):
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
                    if self.is_ore(primary):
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

            fp = state_fingerprint(self.data, state)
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
            plan.deterministic_steps += 1
            receipt = await self.runtime.act(plan, skill.name, args, context, state)
            if receipt is None:
                return plan
            outcome = receipt.verdict
            if chosen_block and not plan.space.shaft_entry:
                self.runtime.world.learn_source(state, chosen_block, next_step.item, receipt)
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
            # Only a rejected, inert production step gets a second chance. Never
            # replay transfers, queued jobs, unknown errors or timeouts.
            code = receipt.result.data.get("code")
            if (
                next_step.action in {"craft", "collect"}
                and receipt.result.status == "failed"
                and code == "route_interrupted"
                and outcome.recoverable
                and not plan.episode.retried_interruption
                and not outcome.inventory_delta
                and receipt.after.connected
                and not receipt.after.action
                and safe_to_work(receipt.after)
                and state_fingerprint(self.data, receipt.after) == fp
            ):
                plan.episode.retried_interruption = True
                plan.seen_fingerprints.discard(step_key)
                continue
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
            if (
                chosen_block
                and receipt.result.status == "failed"
                and code == "no_safe_route"
                and outcome.recoverable
                and plan.consecutive_failures < 3
            ):
                # Re-solve first. An alternative recipe can remove this dependency.
                # With no local alternative the normal search budget still applies.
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
                        await self.runtime.observe(plan),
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

            if chosen_block and self.is_ore(chosen_block):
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
        if not plan.deliver_to and not plan.return_to_player and not self.runtime.is_stale(plan):
            final = await self.runtime.observe(plan)
            held = self.data.normalize_inventory(final.inventory)
            if final.connected and all(held.get(k, 0) >= n for k, n in plan.outstanding()):
                plan.target_verified = True
                plan.verified_stock = {k: held[k] for k, _ in plan.outstanding()}
                plan.termination = "completed"
                plan.final_reply = "背包已核对，物品准备好了。"
                return plan
        plan.termination = "budget_exhausted"
        plan.final_reply = plan.last_failure or "已达到决策步数上限。"
        return plan

    async def survey(
        self, plan: TaskPlan, context: SkillContext, goal: SurveyObjective
    ) -> TaskPlan:
        """Advance an observation predicate. Movement alone is never success."""
        names = goal.names(self.data)
        state = await self.runtime.observe(plan)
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
                    if view := self.runtime.world.recall(name):
                        plan.space.resource_views.setdefault(name, view)
                point = next((p for k in names if (p := plan.space.revisit(k))), None)
                if point:
                    await self._approach(plan, context, state, navigation, point)
                    if plan.termination:
                        return plan
                    state = await self.runtime.observe(plan)
                    discoveries = []
                    continue
            search = plan.space.search(goal.target, state, underground=False)
            if not search:
                plan.termination = "blocked"
                plan.final_reply = (
                    "I couldn't confirm a location nearby."
                    if english_for(plan.goal)
                    else "附近几个方向都找过了，还没确认位置。"
                )
                return plan
            args = {"target": names[0]} if len(names) == 1 else {"category": goal.target}
            args.update(strategy="surface", heading=search[1])
            receipt = await self.runtime.act(plan, "explore_area", args, context, state)
            if receipt is None:
                return plan
            state = receipt.after
            discovered = receipt.result.data.get("discovered")
            discoveries = (
                discovered[:64]
                if isinstance(discovered, list) and receipt.result.status == "succeeded"
                else []
            )
            if receipt.verdict.status == "failed":
                plan.replan_count += 1
                if not receipt.verdict.recoverable:
                    plan.termination = "blocked"
                    plan.final_reply = receipt.verdict.evidence
                    return plan
        return self.runtime.cancel_plan(plan)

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
    def is_ore(block: str) -> bool:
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
        if self.is_ore(material) and "distance" in skill.parameters.model_fields:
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
            state = await self.runtime.observe(plan)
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
            state = await self.runtime.observe(plan)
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
        current = await self.runtime.observe(plan)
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
                current = await self.runtime.observe(plan)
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
            current = await self.runtime.observe(plan)
            if not current.connected or plan.space.shaft_entry != entry:
                break
        plan.termination = "blocked"
        plan.final_reply = "我现在没能沿来路安全返回。"
        return False

    async def _execute_deterministic_step(
        self,
        plan: TaskPlan,
        skill: Skill,
        args: dict[str, Any],
        context: SkillContext,
        pre_state: State,
    ) -> VerificationOutcome | None:
        plan.deterministic_steps += 1
        receipt = await self.runtime.act(plan, skill.name, args, context, pre_state)
        return receipt.verdict if receipt else None
