"""A bounded hand-off to the owner when a goal exceeds local capabilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from .knowledge import RESOURCE_CATEGORIES
from .schemas import State

HelpKind = Literal["tool", "mine", "materials", "route", "player", "safety"]
STATIONS = frozenset({"crafting_table", "furnace"})
QUARRY_BLOCKS = frozenset(
    {
        "stone",
        "deepslate",
        "tuff",
        "granite",
        "diorite",
        "andesite",
        "sandstone",
    }
)


@dataclass(frozen=True)
class HelpRequest:
    kind: HelpKind
    target: str | None = None
    options: tuple[str, ...] = ()
    count: int = 1
    minimum_count: int | None = None

    @classmethod
    def materials(cls, goal: str | None, name: str, deficit: int, held: int) -> HelpRequest:
        return cls("materials", goal, (name,), deficit, minimum_count=held + deficit)

    @property
    def seeking_trees(self) -> bool:
        return self.kind == "materials" and self.options == RESOURCE_CATEGORIES["wood"]

    def can_resume(self, state: State, player: str) -> bool:
        if self.kind in {"tool", "materials"}:
            present = sum(
                item["count"]
                for item in state.inventory
                if item.get("name") in self.options
                and type(item.get("count")) is int
                and (
                    self.kind != "tool"
                    or item.get("durability_remaining") is None
                    or (
                        type(item["durability_remaining"]) is int
                        and item["durability_remaining"] > 4
                    )
                )
            )
            return present >= (self.minimum_count or self.count)
        if self.kind == "mine":
            return any(resource.name in self.options for resource in state.resources)
        if self.kind == "player":
            return player in state.players
        if self.kind == "safety":
            return safe_to_work(state)
        return False

    def public(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "options": list(self.options),
            "count": self.count,
        }


def safe_to_work(state: State) -> bool:
    return not (
        (state.health is not None and state.health <= 8)
        or (state.food is not None and state.food <= 6)
        or any(entity.threat and entity.distance <= 6 for entity in state.entities)
    )
