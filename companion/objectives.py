"""Bounded declarative outputs. These are planner inputs, never Bridge commands."""

from __future__ import annotations

import math
from typing import Annotated

from pydantic import Field

from .dialogue import english_for, item_label
from .mcdata import GameData, RecipeSpec
from .schemas import State, StrictModel

Count = Annotated[int, Field(ge=1, le=64)]


class InventoryObjective(StrictModel):
    items: dict[str, Count] = Field(min_length=1, max_length=6)
    additional: bool = False

    def bind(self, data: GameData, state: State) -> tuple[tuple[str, int], ...]:
        """Resolve relative quantities once, before any irreversible action."""
        held = data.normalize_inventory(state.inventory)
        bound = []
        for key, quantity in self.items.items():
            name = key.removeprefix("minecraft:")
            if any(existing == name for existing, _ in bound):
                raise ValueError("duplicate target")
            if not data.item_by_name(name):
                raise ValueError("unknown item")
            total = quantity + (held.get(name, 0) if self.additional else 0)
            if total > 64:
                raise ValueError("quantity exceeds budget")
            bound.append((name, total))
        return tuple(bound)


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

            def deficit(recipe: RecipeSpec) -> int:
                batches = math.ceil(self.count / recipe.output_count)
                return sum(
                    max(0, n * batches - held.get(k, 0)) for k, n in recipe.ingredients.items()
                )

            recipe = min(choices, key=deficit)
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
        if en:
            station = "a crafting table" if table else "the inventory grid"
            if not choices:
                station = "a furnace with fuel"
            return f"One option for {product} × {output} is {inputs}, using {station}."
        if not choices:
            return f"把{inputs}放进熔炉，加燃料烧制，可以得到{product} × {output}。"
        station = "工作台" if table else "背包合成栏"
        return f"可以用{inputs}，在{station}里做出{product} × {output}。"


def planner_catalog(can_obtain: bool) -> list[dict]:
    entries = [
        {
            "name": "recipe",
            "description": "只查配方，不执行",
            "parameters": RecipeQuery.model_json_schema(),
        }
    ]
    if can_obtain:
        entries.append(
            {
                "name": "obtain",
                "description": "自动备齐全部成品",
                "parameters": InventoryObjective.model_json_schema(),
            }
        )
    return entries
