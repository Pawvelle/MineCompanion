"""Bounded spatial evidence and recovery state for a single goal."""

from __future__ import annotations

import math
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Literal

from .cooperation import QUARRY_BLOCKS, STATIONS
from .schemas import State

Cell = tuple[int, int, int]
STAIR_SEGMENT = 4
MAX_SHAFT_SEGMENTS = 3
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
    quarries: set[Cell] = field(default_factory=set)
    resource_views: dict[str, Cell] = field(default_factory=dict)
    attempted_views: set[tuple[str, Cell]] = field(default_factory=set)
    shaft_entry: Cell | None = None
    shaft_heading: int | None = None
    shaft_segments: int = 0
    shaft_target: str | None = None
    unusable_face: tuple[Cell, str] | None = None
    shaft_trail: list[Cell] = field(default_factory=list)
    last_cell: Cell | None = None
    last_discovery: tuple[Cell, str] | None = None

    def observe(self, state: State) -> None:
        scope = (state.game_session, state.dimension)
        if scope != self.scope:
            self.scope = scope
            self.visited.clear()
            self.sightings.clear()
            self.searches.clear()
            self.quarries.clear()
            self.resource_views.clear()
            self.attempted_views.clear()
            self.leave_shaft()
            self.last_discovery = None
        self.last_cell = block_cell(state.position)
        if self.last_cell is not None:
            self.visited.add(self.region(self.last_cell))
        for resource in state.resources:
            if (cell := block_cell(resource.position)) is not None:
                self.sightings[cell] = resource.name
                if (
                    self.last_cell
                    and self.shaft_entry is None
                    and resource.name in QUARRY_BLOCKS
                    and math.dist(self.last_cell, cell) <= 12
                ):
                    self.resource_views[resource.name] = self.last_cell
        while len(self.sightings) > 256:
            del self.sightings[next(iter(self.sightings))]

    @staticmethod
    def region(cell: Cell) -> Cell:
        x, y, z = cell
        return x // 8, y // 4, z // 8

    def revisit(self, target: str) -> Cell | None:
        """Try a previous observation point once. Reobserve before choosing a block."""
        view = self.resource_views.get(target)
        if not view or not self.last_cell or (target, view) in self.attempted_views:
            return None
        if 3 <= math.dist(self.last_cell, view) <= 24:
            self.attempted_views.add((target, view))
            return view
        return None

    def search(
        self, target: str, state: State, *, underground: bool, surface_limit: int = 2
    ) -> tuple[Literal["surface", "stairs"], int] | None:
        surface = self.searches[(target, "surface")]
        cell = block_cell(state.position)
        if (
            underground
            and target in QUARRY_BLOCKS
            and surface > 0
            and self.shaft_entry is None
            and cell is not None
            and self.region(cell) not in self.quarries
            and len(self.quarries) < 2
        ):
            self.quarries.add(self.region(cell))
            strategy = "stairs"
        elif surface < surface_limit and self.shaft_entry is None:
            strategy = "surface"
        else:
            return None

        offset = self.searches[(target, strategy)]
        candidates = [(offset + i) % len(_HEADINGS) for i in range(len(_HEADINGS))]
        if self.shaft_heading is not None:
            heading = self.shaft_heading
        elif cell is not None:
            x, y, z = cell
            rock_faces: Counter[int] = Counter()
            if strategy == "surface" and (target.endswith("_ore") or target in QUARRY_BLOCKS):
                # Only current visible faces count. A stone wall is a hint, never proof of ore.
                for resource in state.resources:
                    face = block_cell(resource.position)
                    if resource.name not in QUARRY_BLOCKS or face is None:
                        continue
                    dx, dz = face[0] - x, face[2] - z
                    if max(abs(dx), abs(dz)) < 2:
                        continue
                    if abs(dx) > abs(dz):
                        rock_faces[0 if dx > 0 else 2] += 1
                    else:
                        rock_faces[1 if dz > 0 else 3] += 1
            heading = min(
                candidates,
                key=lambda i: (
                    self.region((x + 16 * _HEADINGS[i][0], y, z + 16 * _HEADINGS[i][1]))
                    in self.visited,
                    -rock_faces[i],
                ),
            )
        else:
            heading = candidates[0]
        self.searches[(target, strategy)] += 1
        return strategy, heading

    def relocate_for_quarry(self, target: str) -> tuple[Literal["surface"], int] | None:
        """After local probes, try two other surface headings. Never extend the dig budget."""
        if target not in QUARRY_BLOCKS or self.shaft_entry or not self.last_cell:
            return None
        key = (target, "relocate")
        if self.searches[key] >= 2:
            return None
        heading = (2 + self.searches[key]) % len(_HEADINGS)
        self.searches[key] += 1
        return "surface", heading

    def record_stairs(
        self,
        trail: list[dict[str, float]],
        heading: int,
        *,
        target: str | None = None,
    ) -> None:
        """Only join consecutive one-block descents, never arbitrary reported waypoints."""
        self.shaft_target = None
        if not trail or not isinstance(trail[0], dict):
            return
        first = block_cell(trail[0])
        if first is None or (self.shaft_trail and self.shaft_trail[-1] != first):
            return
        cells = [first]
        for point in trail[1 : STAIR_SEGMENT + 1]:
            cell = block_cell(point) if isinstance(point, dict) else None
            x, y, z = cells[-1]
            if not cell or cell[1] != y - 1 or abs(cell[0] - x) + abs(cell[2] - z) != 1:
                break
            cells.append(cell)
        if len(cells) < 2:
            return
        if self.shaft_entry is None:
            self.shaft_entry = first
            self.shaft_trail.append(first)
        self.shaft_trail.extend(cells[1:])
        self.visited.update(self.region(c) for c in cells)
        self.shaft_segments += 1
        if type(heading) is int and heading in range(4):
            self.shaft_heading = heading
            if len(cells) == len(trail):
                self.shaft_target = target

    def extend_shaft(self, target: str) -> tuple[Literal["stairs"], int] | None:
        """A permit is consumed once. Only a new verified descent can grant another."""
        if (
            target not in QUARRY_BLOCKS
            or target != self.shaft_target
            or self.shaft_heading is None
            or self.shaft_segments >= MAX_SHAFT_SEGMENTS
            or not self.shaft_trail
            or self.last_cell != self.shaft_trail[-1]
            or len(self.shaft_trail) - 1 + STAIR_SEGMENT > STAIR_SEGMENT * MAX_SHAFT_SEGMENTS
        ):
            return None
        self.shaft_target = None
        return "stairs", self.shaft_heading

    def leave_shaft(self) -> None:
        self.shaft_entry = self.shaft_heading = None
        self.shaft_trail.clear()
        self.unusable_face = None
        self.shaft_target = None
        self.shaft_segments = 0


@dataclass
class StationMemory:
    """Reachable observation points for stations in the current game and dimension."""

    scope: tuple[str | None, str | None] = (None, None)
    points: dict[str, tuple[Cell, Cell, float]] = field(default_factory=dict)

    def observe(self, state: State) -> None:
        scope = state.game_session, state.dimension
        if scope != self.scope or not state.connected:
            self.scope = scope
            self.points.clear()
        observer = block_cell(state.position)
        if not state.connected or observer is None:
            return
        now = time.monotonic()
        for resource in state.resources:
            if resource.name not in STATIONS or (station := block_cell(resource.position)) is None:
                continue
            distance = math.dist(observer, station)
            previous = self.points.get(resource.name)
            if distance <= 8 and (
                previous is None
                or station != previous[0]
                or now - previous[2] > 300
                or distance <= math.dist(previous[1], station)
            ):
                self.points[resource.name] = station, observer, now

    def approach(self, station: str, origin: Cell) -> Cell | None:
        remembered = self.points.get(station)
        if remembered is None:
            return None
        _, vantage, last_seen = remembered
        if time.monotonic() - last_seen <= 300 and 2 <= math.dist(origin, vantage) <= 20:
            return vantage
        return None
