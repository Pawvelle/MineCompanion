"""Bounded spatial evidence and recovery state for a single goal."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Literal

from .schemas import State

Cell = tuple[int, int, int]
_AXES = ("x", "y", "z")
_HEADINGS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def block_cell(position: dict[str, Any] | None) -> Cell | None:
    if position is None:
        return None
    x, y, z = (position.get(axis) for axis in _AXES)
    if any(type(value) not in (int, float) or not math.isfinite(value) for value in (x, y, z)):
        return None
    return math.floor(x), math.floor(y), math.floor(z)


@dataclass
class SpatialMemory:
    scope: tuple[str | None, str | None] = (None, None)
    visited: set[Cell] = field(default_factory=set)
    sightings: dict[Cell, str] = field(default_factory=dict)
    searches: Counter[tuple[str, str]] = field(default_factory=Counter)
    shaft_entry: Cell | None = None
    shaft_heading: int | None = None
    shaft_trail: list[Cell] = field(default_factory=list)
    last_discovery: tuple[Cell, str] | None = None

    def observe(self, state: State) -> None:
        scope = (state.game_session, state.dimension)
        if scope != self.scope:
            self.scope = scope
            self.visited.clear()
            self.sightings.clear()
            self.searches.clear()
            self.leave_shaft()
            self.last_discovery = None
        if (cell := block_cell(state.position)) is not None:
            self.visited.add(self.region(cell))
        for resource in state.resources:
            if (cell := block_cell(resource.position)) is not None:
                self.sightings[cell] = resource.name
        while len(self.sightings) > 256:
            del self.sightings[next(iter(self.sightings))]

    @staticmethod
    def region(cell: Cell) -> Cell:
        x, y, z = cell
        return x // 8, y // 4, z // 8

    def search(
        self, target: str, state: State, *, underground: bool
    ) -> tuple[Literal["surface", "stairs"], int] | None:
        surface = self.searches[(target, "surface")]
        stairs = self.searches[(target, "stairs")]
        if underground and (surface > 0 or self.shaft_entry is not None) and stairs < 4:
            strategy = "stairs"
        elif surface < 2 and self.shaft_entry is None:
            strategy = "surface"
        else:
            return None

        cell = block_cell(state.position)
        offset = self.searches[(target, strategy)]
        candidates = [(offset + i) % len(_HEADINGS) for i in range(len(_HEADINGS))]
        if self.shaft_heading is not None:
            heading = self.shaft_heading
        elif cell is not None:
            x, y, z = cell
            heading = min(
                candidates,
                key=lambda i: (
                    self.region((x + 16 * _HEADINGS[i][0], y, z + 16 * _HEADINGS[i][1]))
                    in self.visited
                ),
            )
        else:
            heading = candidates[0]
        self.searches[(target, strategy)] += 1
        return strategy, heading

    def record_stairs(self, trail: list[dict[str, float]], heading: int) -> None:
        if len(trail) < 2:
            return
        if self.shaft_entry is None:
            self.shaft_entry = block_cell(trail[0])
            self.shaft_heading = heading
        for position in trail:
            if (cell := block_cell(position)) is not None:
                self.visited.add(self.region(cell))
                if cell not in self.shaft_trail:
                    self.shaft_trail.append(cell)

    def leave_shaft(self) -> None:
        self.shaft_entry = self.shaft_heading = None
        self.shaft_trail.clear()
