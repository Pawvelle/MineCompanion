"""Bounded declarative outputs. These are planner inputs, never Bridge commands."""

from __future__ import annotations

import math
from typing import Annotated

from pydantic import Field

from .dialogue import english_for, item_label
from .grounding import is_hypothetical
from .item_goal import select_recipe
from .knowledge import RESOURCE_CATEGORIES
from .mcdata import GameData
from .schemas import State, StrictModel
from .world import Cell, block_cell

Count = Annotated[int, Field(ge=1, le=64)]


class InventoryObjective(StrictModel):
    items: dict[str, Count] = Field(min_length=1, max_length=6)
    additional: bool = False

    def bind(
        self, data: GameData, state: State, references: dict[str, str] | None = None
    ) -> tuple[tuple[str, int], ...]:
        """Resolve relative quantities once, before any irreversible action."""
        held = data.normalize_inventory(state.inventory)
        bound = []
        for key, quantity in self.items.items():
            name = (references or {}).get(key, key.removeprefix("minecraft:"))
            if any(existing == name for existing, _ in bound):
                raise ValueError("duplicate target")
            if not data.item_by_name(name):
                raise ValueError("unknown item")
            total = quantity + (held.get(name, 0) if self.additional else 0)
            if total > 64:
                raise ValueError("quantity exceeds budget")
            bound.append((name, total))
        return tuple(bound)


class TransferObjective(InventoryObjective):
    """Only available when the utterance already contains an owner handoff cue."""

    deliver: bool = False


class RecipeQuery(StrictModel):
    item: str
    count: Count = 1

    def answer(self, data: GameData, state: State, text: str) -> str:
        """Answer with one real recipe, accounting for yield and rounding."""
        item = self.item.removeprefix("minecraft:")
        choices = data.recipes_for(item)
        held = data.normalize_inventory(state.inventory)
        table = False
        if choices:
            recipe = select_recipe(
                data, choices, self.count, held, {r.name for r in state.resources}, set()
            )
            table = recipe.requires_table
            batches = math.ceil(self.count / recipe.output_count)
            output = recipe.output_count * batches
            ingredients = {k: n * batches for k, n in recipe.ingredients.items()}
        elif source := data.smelting_source(item):
            output = self.count
            ingredients = {source[0]: source[1] * self.count}
        else:
            raise ValueError("no recipe")
        en = english_for(text)
        inputs = ", ".join(
            f"{item_label(k, data, english=en)} × {n}" for k, n in ingredients.items()
        )
        product = item_label(item, data, english=en)
        prefix = ""
        if is_hypothetical(text):
            mentioned = set(data.resolve_item_alias(text)) - {item}
            valid = {k for choice in choices for k in choice.ingredients}
            valid.update(data.smelting_inputs_for(item))
            if mentioned and valid.isdisjoint(mentioned):
                prefix = (
                    "Those materials alone cannot make it directly. "
                    if en
                    else "只用提到的材料不能直接做出来。"
                )
        if en:
            station = "a crafting table" if table else "the inventory grid"
            if not choices:
                station = "a furnace with fuel"
            return prefix + f"One option for {product} × {output} is {inputs}, using {station}."
        if not choices:
            return prefix + f"把{inputs}放进熔炉，加燃料烧制，可以得到{product} × {output}。"
        station = "工作台" if table else "背包合成栏"
        return prefix + f"可以用{inputs}，在{station}里做出{product} × {output}。"


class SurveyObjective(StrictModel):
    """Seek evidence of a named block or a resource class, without harvesting."""

    target: str = Field(min_length=1, max_length=64)

    def names(self, data: GameData) -> tuple[str, ...]:
        name = self.target.removeprefix("minecraft:")
        if name in {"food", "wood", "ore"}:
            return RESOURCE_CATEGORIES[name]
        if data.block_by_name(name):
            return (name,)
        raise ValueError("unknown survey target")

    def closest(
        self, data: GameData, state: State, discoveries: list[dict]
    ) -> tuple[str, Cell] | None:
        names = self.names(data)
        observations = [(r.name, r.position) for r in (*state.resources, *state.entities)]
        observations.extend(
            (r.get("name"), r.get("position")) for r in discoveries if isinstance(r, dict)
        )
        origin = block_cell(state.position)
        if origin is None:
            return None
        matches = [
            (name, point)
            for name, position in observations
            if name in names
            and isinstance(position, dict)
            and (point := block_cell(position)) is not None
            and math.dist(origin, point) <= 64
        ]
        return min(matches, key=lambda entry: math.dist(origin, entry[1]), default=None)


def planner_catalog(can_obtain: bool, can_survey: bool, allow_transfer: bool) -> list[dict]:
    entries = [
        {
            "name": "recipe",
            "description": "查配方，item 填最终成品 ID，count 填需要的成品数",
            "parameters": RecipeQuery.model_json_schema(),
        }
    ]
    if can_obtain:
        schema = TransferObjective if allow_transfer else InventoryObjective
        entries.append(
            {
                "name": "obtain",
                "description": "自动备齐全部成品",
                "parameters": schema.model_json_schema(),
            }
        )
    if can_survey:
        entries.append(
            {
                "name": "locate",
                "description": "只寻找并报告坐标，target 填方块 ID 或 food/wood/ore，不采集",
                "parameters": SurveyObjective.model_json_schema(),
            }
        )
    return entries
