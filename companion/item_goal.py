"""General recursive Minecraft item dependency and acquisition planner.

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
) -> tuple[str, ...]:
    if not source_blocks:
        return ()
    ordered = sorted(
        source_blocks,
        key=lambda b: (0 if b in nearby else 1, source_blocks.index(b)),
    )
    return tuple(ordered[:4])


def _score_recipe(
    data: GameData,
    recipe: RecipeSpec,
    remaining_inv: Mapping[str, int],
    nearby: set[str],
) -> tuple[int, int, int, str]:
    """Rank recipes to match actual inventory & nearby resources (lower score wins)."""
    # Count how many ingredient units are already in inventory or directly harvestable nearby.
    missing_cost = 0
    nearby_bonus = 0
    penalized = 0
    for ing, need in recipe.ingredients.items():
        have = remaining_inv.get(ing, 0)
        deficit = max(0, need - have)
        missing_cost += deficit
        if have > 0:
            nearby_bonus -= 2
        if ing.startswith("bamboo") and recipe.output == "stick":
            penalized += 10
        if ing in {"blackstone", "cobbled_deepslate"} and "stone" in nearby:
            penalized += 5
        if ing.endswith("_log") and ing in nearby:
            nearby_bonus -= 3
        if ing.endswith("_planks"):
            matching_log = ing.removesuffix("_planks") + "_log"
            if remaining_inv.get(matching_log, 0) > 0 or matching_log in nearby:
                nearby_bonus -= 4
        if ing == "cobblestone" and ("stone" in nearby or "cobblestone" in nearby):
            nearby_bonus -= 3
        for src in data.source_blocks_for(ing):
            if src in nearby:
                nearby_bonus -= 1
                break
    return (
        penalized,
        missing_cost,
        nearby_bonus,
        -recipe.output_count,
        ",".join(sorted(recipe.ingredients)),
    )


def plan_item_goal(
    data: GameData,
    target: str,
    count: int = 1,
    inventory: Mapping[str, int] | None = None,
    nearby_blocks: Sequence[str] = (),
    *,
    max_depth: int = 10,
) -> ItemGoalPlan:
    """Compute an ordered acquisition/crafting/smelting plan for any Minecraft 26.1 item."""
    target_count = max(1, int(count))
    inv: dict[str, int] = {k: v for k, v in (inventory or {}).items() if v > 0}
    nearby = set(nearby_blocks)
    steps: list[GoalStep] = []
    missing_raw: dict[str, int] = {}
    planned_table = inv.get("crafting_table", 0) > 0 or "crafting_table" in nearby
    planned_furnace = inv.get("furnace", 0) > 0 or "furnace" in nearby
    needs_table_any = False

    def _ensure_tool_for_block(block_name: str, depth: int, visiting: frozenset[str]) -> str | None:
        required_tools = data.required_tools_for_block(block_name)
        if not required_tools:
            return None
        # Check if any valid harvest tool is already in remaining inventory.
        for tool in reversed(required_tools):
            if inv.get(tool, 0) > 0:
                return tool
        # Otherwise pick the lowest-tier harvest tool (e.g. wooden_pickaxe for stone).
        chosen_tool = required_tools[0]
        if chosen_tool not in visiting and depth < max_depth:
            _expand(chosen_tool, 1, depth + 1, visiting)
            return chosen_tool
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
        # Prefer direct collection if the item itself comes from a nearby or simple raw block
        # and has no recipe, or is a natural block (logs, sand, dirt, stone, ore, cobblestone).
        source_blocks = data.source_blocks_for(item)
        recipes = data.recipes_for(item)
        smelt = data.smelting_source(item)

        prefer_smelt = bool(smelt) and not any(
            all(inv.get(ing, 0) > 0 for ing in r.ingredients) for r in recipes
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
                or any(b in nearby for b in source_blocks)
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
            preferred = _preferred_blocks(source_blocks, nearby)
            primary_block = preferred[0]
            tool = _ensure_tool_for_block(primary_block, depth, next_visiting)
            missing_raw[item] = missing_raw.get(item, 0) + deficit
            steps.append(
                GoalStep(
                    action="collect",
                    item=item,
                    count=deficit,
                    detail=f"采集 {primary_block} 获取 {item}×{deficit}"
                    + (f"（需 {tool}）" if tool else ""),
                    source_blocks=preferred,
                    required_tool=tool,
                )
            )
            return

        if recipes and not prefer_smelt:
            best = min(recipes, key=lambda r: _score_recipe(data, r, inv, nearby))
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
            steps.append(
                GoalStep(
                    action="craft",
                    item=item,
                    count=deficit,
                    detail=f"合成 {item}×{deficit}"
                    + ("（需工作台）" if best.requires_table else "（背包可合成）"),
                    requires_table=best.requires_table,
                )
            )
            return

        if smelt:
            raw_input, input_qty = smelt
            if not planned_furnace:
                _expand("furnace", 1, depth + 1, next_visiting)
                planned_furnace = True
            _expand(raw_input, input_qty * deficit, depth + 1, next_visiting)
            # Ensure basic fuel exists if neither coal nor charcoal is in inventory.
            if inv.get("coal", 0) == 0 and inv.get("charcoal", 0) == 0:
                _expand("coal", 1, depth + 1, next_visiting)
            steps.append(
                GoalStep(
                    action="smelt",
                    item=item,
                    count=deficit,
                    detail=f"用熔炉烧炼 {raw_input}×{input_qty * deficit} 得到 {item}×{deficit}",
                )
            )
            return

        if source_blocks:
            preferred = _preferred_blocks(source_blocks, nearby)
            primary_block = preferred[0]
            tool = _ensure_tool_for_block(primary_block, depth, next_visiting)
            missing_raw[item] = missing_raw.get(item, 0) + deficit
            steps.append(
                GoalStep(
                    action="collect",
                    item=item,
                    count=deficit,
                    detail=f"采集 {primary_block} 获取 {item}×{deficit}"
                    + (f"（需 {tool}）" if tool else ""),
                    source_blocks=preferred,
                    required_tool=tool,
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
            )
        )

    _expand(target, target_count, 0, frozenset())
    satisfied = len(steps) == 0 and not missing_raw
    merged_steps = _merge_adjacent_steps(steps)
    summary = format_plan_hint_parts(target, target_count, satisfied, merged_steps, missing_raw)
    return ItemGoalPlan(
        target=target,
        count=target_count,
        satisfied=satisfied,
        missing_raw=missing_raw,
        steps=merged_steps,
        needs_crafting_table=needs_table_any,
        summary=summary,
    )


def _merge_adjacent_steps(steps: list[GoalStep]) -> list[GoalStep]:
    merged: list[GoalStep] = []
    for step in steps:
        if (
            merged
            and merged[-1].action == step.action
            and merged[-1].item == step.item
            and merged[-1].required_tool == step.required_tool
            and merged[-1].requires_table == step.requires_table
        ):
            prev = merged[-1]
            total = prev.count + step.count
            merged[-1] = GoalStep(
                action=prev.action,
                item=prev.item,
                count=total,
                detail=f"{prev.action}:{prev.item}×{total}",
                source_blocks=prev.source_blocks or step.source_blocks,
                requires_table=prev.requires_table,
                required_tool=prev.required_tool,
            )
        else:
            merged.append(step)
    return merged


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
