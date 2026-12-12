"""General recursive Minecraft item dependency and batched execution solver.

Ported and adapted from Mindcraft `src/agent/npc/item_goal.js`
(commit e1c1fc3ffa481506c2445fc639e16dba504b5920, MIT License) and
Mindcraft CE `calculateLimitingResource` in `src/agent/library/skills.js`
(commit 9da32467b2176eb2a91bdc90eca3e14f56e672b9, MIT License).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from .mcdata import GameData, RecipeSpec

GoalAction = Literal["collect", "craft", "smelt", "acquire_tool", "place_table"]


@dataclass(frozen=True)
class GoalStep:
    action: GoalAction
    item: str
    count: int
    detail: str
    source_blocks: tuple[str, ...] = ()
    requires_table: bool = False
    required_tool: str | None = None
    batches: int = 1
    produced: int = 1
    needs: tuple[str, ...] = ()


@dataclass(frozen=True)
class ItemGoalPlan:
    target: str
    count: int
    satisfied: bool
    missing_raw: dict[str, int]
    steps: list[GoalStep]
    needs_crafting_table: bool
    summary: str


def _preferred_blocks(
    source_blocks: list[str],
    nearby: set[str],
    blocked: set[str],
    evidence: Mapping[str, int],
) -> tuple[str, ...]:
    if not source_blocks:
        return ()
    candidates = [b for b in source_blocks if b not in blocked] or list(source_blocks)
    ordered = sorted(
        candidates,
        key=lambda b: (
            0 if b in nearby else (2 if b == "cobblestone" and "stone" in candidates else 1),
            -evidence.get(b, 0),
            source_blocks.index(b),
        ),
    )
    return tuple(ordered[:6])


def select_recipe(
    data: GameData,
    recipes: list[RecipeSpec],
    quantity: int,
    inventory: Mapping[str, int],
    visible: set[str],
    blocked: set[str],
    evidence: Mapping[str, int] | None = None,
) -> RecipeSpec:
    """Cost bounded alternatives before committing inventory to an expansion.

    The estimate may reuse stock across siblings. Only _expand reserves units.
    Compare observable routes first. A missing source is uncertainty, not free supply.
    """
    remaining = 256
    cache: dict[tuple[str, int, int], float] = {}

    def estimate(name: str, count: int, depth: int, ancestors: frozenset[str]) -> float:
        nonlocal remaining
        missing = count - inventory.get(name, 0)
        if missing <= 0:
            return 0
        if name in ancestors:
            return math.inf
        key = (name, missing, depth)
        if key in cache:
            return cache[key]
        if remaining <= 0:
            return math.inf
        remaining -= 1
        costs = []
        for block in data.source_blocks_for(name):
            if block in visible and block not in blocked:
                equipment = 0 if data.can_harvest(block, inventory) else 4
                # Small local bias, always cheaper to use existing inventory.
                confidence = evidence.get(block, 0) if evidence else 0
                costs.append(missing + equipment - confidence / 16)
        if depth > 0:
            path = ancestors | {name}
            for route in data.recipes_for(name)[:32]:
                runs = math.ceil(missing / route.output_count)
                costs.append(
                    1
                    + sum(
                        estimate(k, n * runs, depth - 1, path) for k, n in route.ingredients.items()
                    )
                )
            for source in data.smelting_inputs_for(name):
                costs.append(3 + estimate(source, missing, depth - 1, path))
        best = min(costs, default=math.inf)
        if math.isfinite(best):
            cache[key] = best
        return best

    def rank(recipe: RecipeSpec) -> tuple:
        runs = math.ceil(quantity / recipe.output_count)
        costs = [
            estimate(k, n * runs, 3, frozenset({recipe.output}))
            for k, n in recipe.ingredients.items()
        ]
        unknown = sum(math.isinf(c) for c in costs)
        work = sum(c for c in costs if math.isfinite(c))
        # Stable fallback for unseen terrain, after evaluating every available route.
        default = sum(
            k not in {"oak_log", "oak_planks", "cobblestone", "coal"} for k in recipe.ingredients
        )
        return unknown, work, default, -recipe.output_count, tuple(sorted(recipe.ingredients))

    return min(recipes, key=rank)


def plan_item_goal(
    data: GameData,
    target: str,
    count: int = 1,
    inventory: Mapping[str, int] | None = None,
    nearby_blocks: Sequence[str] = (),
    *,
    blocked_blocks: Sequence[str] = (),
    max_depth: int = 10,
) -> ItemGoalPlan:
    """Compute a batched, dependency-ordered acquisition/craft/smelt plan for any 26.1 item."""
    return plan_item_batch(
        data,
        ((target, count),),
        inventory,
        nearby_blocks,
        blocked_blocks=blocked_blocks,
        max_depth=max_depth,
    )


def plan_item_batch(
    data: GameData,
    goals: Sequence[tuple[str, int]],
    inventory: Mapping[str, int] | None,
    nearby_blocks: Sequence[str],
    *,
    blocked_blocks: Sequence[str] = (),
    max_depth: int = 10,
    source_evidence: Mapping[str, int] | None = None,
) -> ItemGoalPlan:
    """Share surplus outputs and reusable tools across a batch, never ingredient counts."""
    target, count = goals[0]
    target_count = max(1, int(count))
    inv: dict[str, int] = {k: v for k, v in (inventory or {}).items() if v > 0}
    tools = {name for name in inv if name.endswith("_pickaxe")}
    nearby = set(nearby_blocks)
    blocked = set(blocked_blocks)
    evidence = source_evidence or {}
    steps: list[GoalStep] = []
    missing_raw: dict[str, int] = {}
    planned_table = inv.get("crafting_table", 0) > 0 or (
        "crafting_table" in nearby and "crafting_table" not in blocked
    )
    planned_furnace = inv.get("furnace", 0) > 0 or (
        "furnace" in nearby and "furnace" not in blocked
    )
    needs_table_any = False

    def _ensure_tool_for_block(block_name: str, depth: int, visiting: frozenset[str]) -> str | None:
        required_tools = data.required_tools_for_block(block_name)
        if not required_tools:
            return None
        for tool in reversed(required_tools):
            if inv.get(tool, 0) > 0 or tool in tools:
                return tool
        chosen_tool = required_tools[0]
        if chosen_tool not in visiting and depth < max_depth:
            _expand(chosen_tool, 1, depth + 1, visiting)
            tools.add(chosen_tool)
        return chosen_tool

    def _expand(item: str, need: int, depth: int, visiting: frozenset[str]) -> None:
        nonlocal planned_table, planned_furnace, needs_table_any
        if need <= 0:
            return
        have = inv.get(item, 0)
        if have >= need:
            inv[item] = have - need
            return
        deficit = need - have
        if have > 0:
            inv[item] = 0

        if item in visiting or depth > max_depth:
            missing_raw[item] = missing_raw.get(item, 0) + deficit
            return

        next_visiting = visiting | {item}
        source_blocks = data.source_blocks_for(item)
        if item == "cobblestone" and "stone" in source_blocks:
            source_blocks = ["stone"]
        recipes = data.recipes_for(item)
        smelt = data.smelting_source(item)

        prefer_smelt = bool(smelt) and not any(
            all(inv.get(k, 0) >= n for k, n in r.ingredients.items()) for r in recipes
        )
        raw_items = {
            "cobblestone",
            "stone",
            "sand",
            "dirt",
            "gravel",
            "clay_ball",
            "coal",
            "diamond",
            "emerald",
        }
        prefer_collect = (
            bool(source_blocks)
            and not prefer_smelt
            and (
                not recipes
                or item in raw_items
                or item.endswith("_log")
                or item.startswith("raw_")
                or all(
                    all(
                        ing.endswith(("_block", "_nugget")) and inv.get(ing, 0) == 0
                        for ing in r.ingredients
                    )
                    for r in recipes
                )
            )
        )

        if prefer_collect:
            preferred = _preferred_blocks(source_blocks, nearby, blocked, evidence)
            primary_block = preferred[0]
            tool = _ensure_tool_for_block(primary_block, depth, next_visiting)
            missing_raw[item] = missing_raw.get(item, 0) + deficit
            needs = (tool,) if tool else ()
            steps.append(
                GoalStep(
                    action="collect",
                    item=item,
                    count=deficit,
                    detail=f"采集 {primary_block} 获取 {item}×{deficit}"
                    + (f"（需 {tool}）" if tool else ""),
                    source_blocks=preferred,
                    required_tool=tool,
                    batches=deficit,
                    produced=deficit,
                    needs=needs,
                )
            )
            return

        if recipes and not prefer_smelt:
            best = select_recipe(data, recipes, deficit, inv, nearby, blocked, evidence)
            crafts = math.ceil(deficit / best.output_count)
            for ing, qty in best.ingredients.items():
                _expand(ing, qty * crafts, depth + 1, next_visiting)
            if best.requires_table:
                needs_table_any = True
                if not planned_table:
                    _expand("crafting_table", 1, depth + 1, next_visiting)
                    planned_table = True
            produced = crafts * best.output_count
            leftover = produced - deficit
            if leftover > 0:
                inv[item] = inv.get(item, 0) + leftover
            needs_list = list(best.ingredients.keys())
            if best.requires_table:
                needs_list.append("crafting_table")
            steps.append(
                GoalStep(
                    action="craft",
                    item=item,
                    count=produced,
                    detail=f"合成 {item}×{produced}"
                    + ("（需工作台）" if best.requires_table else "（背包可合成）"),
                    requires_table=best.requires_table,
                    batches=crafts,
                    produced=produced,
                    needs=tuple(dict.fromkeys(needs_list)),
                )
            )
            return

        if smelt:
            raw_input, input_qty = smelt
            inputs = data.smelting_inputs_for(item)
            raw_input = next(
                (source for source in inputs if inv.get(source, 0) > 0),
                next(
                    (
                        source
                        for source in inputs
                        if source in nearby - blocked and source in data.block_drops(source)
                    ),
                    raw_input,
                ),
            )
            if not planned_furnace:
                _expand("furnace", 1, depth + 1, next_visiting)
                planned_furnace = True
            _expand(raw_input, input_qty * deficit, depth + 1, next_visiting)
            fuel_sources = ()
            burn = {"coal": 8, "charcoal": 8, "coal_block": 80, "blaze_rod": 12, "stick": 0.5}
            fuel_available = sum(
                qty * burn.get(name, 1.5 if name.endswith(("_planks", "_log", "_wood")) else 0)
                for name, qty in inv.items()
            )
            coal_visible = bool({"coal_ore", "deepslate_coal_ore"} & (nearby - blocked))
            if fuel_available < deficit or (
                coal_visible
                and not any(inv.get(name, 0) for name in ("coal", "charcoal", "coal_block"))
            ):
                if coal_visible:
                    fuel = "coal"
                    batches = max(1, math.ceil((deficit - fuel_available) / 8))
                else:
                    wood = next(
                        (
                            name.removesuffix("_log")
                            for name in sorted(inv.keys() | nearby)
                            if name.endswith("_log")
                            and data.recipes_for(name.removesuffix("_log") + "_planks")
                        ),
                        "oak",
                    )
                    fuel = wood + "_planks"
                    batches = inv.get(fuel, 0) + max(1, math.ceil((deficit - fuel_available) / 1.5))
                _expand(fuel, batches, depth + 1, next_visiting)
                fuel_sources = (fuel,)
            steps.append(
                GoalStep(
                    action="smelt",
                    item=item,
                    count=deficit,
                    detail=f"用熔炉烧炼 {raw_input}×{input_qty * deficit} 得到 {item}×{deficit}",
                    batches=deficit,
                    produced=deficit,
                    needs=("furnace", raw_input, *fuel_sources),
                )
            )
            return

        if source_blocks:
            preferred = _preferred_blocks(source_blocks, nearby, blocked, evidence)
            primary_block = preferred[0]
            tool = _ensure_tool_for_block(primary_block, depth, next_visiting)
            missing_raw[item] = missing_raw.get(item, 0) + deficit
            needs = (tool,) if tool else ()
            steps.append(
                GoalStep(
                    action="collect",
                    item=item,
                    count=deficit,
                    detail=f"采集 {primary_block} 获取 {item}×{deficit}"
                    + (f"（需 {tool}）" if tool else ""),
                    source_blocks=preferred,
                    required_tool=tool,
                    batches=deficit,
                    produced=deficit,
                    needs=needs,
                )
            )
            return

        missing_raw[item] = missing_raw.get(item, 0) + deficit
        steps.append(
            GoalStep(
                action="collect",
                item=item,
                count=deficit,
                detail=f"获取缺失材料 {item}×{deficit}",
                batches=deficit,
                produced=deficit,
            )
        )

    for item, amount in goals:
        _expand(item, max(1, int(amount)), 0, frozenset())
        if item.endswith("_pickaxe"):
            tools.add(item)
        if item == "crafting_table":
            planned_table = True
        if item == "furnace":
            planned_furnace = True
    satisfied = len(steps) == 0 and not missing_raw
    merged_steps = _consolidate_steps_topological(steps)
    summary = format_plan_hint_parts(target, target_count, satisfied, merged_steps, missing_raw)
    if len(goals) > 1:
        summary = "共同目标：" + "、".join(f"{name}×{n}" for name, n in goals) + "。" + summary
    return ItemGoalPlan(
        target=target,
        count=target_count,
        satisfied=satisfied,
        missing_raw=missing_raw,
        steps=merged_steps,
        needs_crafting_table=needs_table_any,
        summary=summary,
    )


def _consolidate_steps_topological(steps: list[GoalStep]) -> list[GoalStep]:
    """Merge compatible repeated steps across sub-goals while respecting dependencies."""
    consolidated: list[GoalStep] = []
    for step in steps:
        merged_idx: int | None = None
        for idx in range(len(consolidated) - 1, -1, -1):
            prev = consolidated[idx]
            if (
                prev.action == step.action
                and prev.item == step.item
                and prev.required_tool == step.required_tool
                and prev.requires_table == step.requires_table
            ):
                # Safe to pull `step` earlier into `prev` iff no intervening step produces
                # an ingredient or tool that `step` requires.
                intervening = consolidated[idx + 1 :]
                if all(mid.item not in step.needs for mid in intervening):
                    merged_idx = idx
                    break
        if merged_idx is not None:
            prev = consolidated[merged_idx]
            total_count = prev.count + step.count
            total_batches = prev.batches + step.batches
            total_produced = prev.produced + step.produced
            if prev.action == "collect":
                src = prev.source_blocks or step.source_blocks
                primary = src[0] if src else prev.item
                detail = f"采集 {primary} 获取 {prev.item}×{total_count}" + (
                    f"（需 {prev.required_tool}）" if prev.required_tool else ""
                )
            elif prev.action == "craft":
                detail = f"合成 {prev.item}×{total_produced}" + (
                    "（需工作台）" if prev.requires_table else "（背包可合成）"
                )
            else:
                detail = f"{prev.action}:{prev.item}×{total_count}"
            consolidated[merged_idx] = GoalStep(
                action=prev.action,
                item=prev.item,
                count=total_count,
                detail=detail,
                source_blocks=prev.source_blocks or step.source_blocks,
                requires_table=prev.requires_table,
                required_tool=prev.required_tool,
                batches=total_batches,
                produced=total_produced,
                needs=tuple(dict.fromkeys([*prev.needs, *step.needs])),
            )
        else:
            consolidated.append(step)
    return consolidated


def next_executable_step(
    data: GameData,
    target: str,
    count: int = 1,
    inventory: Mapping[str, int] | None = None,
    nearby_blocks: Sequence[str] = (),
    *,
    blocked_blocks: Sequence[str] = (),
) -> GoalStep | None:
    """Recompute live dependencies and return the single immediate next GoalStep."""
    plan = plan_item_goal(
        data,
        target,
        count,
        inventory,
        nearby_blocks,
        blocked_blocks=blocked_blocks,
    )
    return plan.steps[0] if plan.steps else None


def format_plan_hint_parts(
    target: str,
    count: int,
    satisfied: bool,
    steps: Sequence[GoalStep],
    missing_raw: Mapping[str, int],
) -> str:
    if satisfied:
        return f"目标 {target}×{count} 在当前背包中已满足，可直接进行交付或使用。"
    step_lines = " -> ".join(f"{s.action}({s.item}×{s.count})" for s in steps[:8])
    if len(steps) > 8:
        step_lines += f" -> ...(共{len(steps)}步)"
    raw = ", ".join(f"{k}×{v}" for k, v in list(missing_raw.items())[:6]) or "无"
    return f"目标 {target}×{count} 依赖路径：{step_lines}；仍缺原材料：{raw}"


def format_plan_hint(plan: ItemGoalPlan) -> str:
    return plan.summary
