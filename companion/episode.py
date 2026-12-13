"""Observed effects, local recovery and bounded recall. Never dispatch skills here."""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field

from .schemas import SkillResult, State
from .verifier import VerificationOutcome
from .world import Cell, SpatialMemory, block_cell


@dataclass(frozen=True)
class Receipt:
    result: SkillResult
    after: State
    verdict: VerificationOutcome

    def feedback(self) -> str:
        """Keep model input independent of unbounded raw tool payloads."""
        v = self.verdict
        facts = {
            "status": v.status,
            "failure": v.failure_kind,
            "delta": dict(list(v.inventory_delta.items())[:4]),
            "evidence": v.evidence[:96],
        }
        return json.dumps(facts, ensure_ascii=False, separators=(",", ":"))


@dataclass
class Episode:
    """Per-goal observations survive interruption, never control another goal."""

    feedback: str = ""
    misses: dict[str, set[int]] = field(default_factory=dict)
    unchanged: int = 0
    pending_transfer: bool = False
    retried_interruption: bool = False
    last_stock: dict[str, int] | None = None
    checked_stock: dict[str, int] | None = None
    craft_ready: bool = False
    sighting_announced: bool = False

    def record(self, tool: str, args: dict, before: State, receipt: Receipt) -> None:
        self.feedback = receipt.feedback()
        after = receipt.after
        progress = (
            receipt.verdict.inventory_delta
            or block_cell(before.position) != block_cell(after.position)
            or (before.food, before.health) != (after.food, after.health)
            or {r.name for r in before.resources} != {r.name for r in after.resources}
            or before.action != after.action
        )
        self.unchanged = 0 if progress else self.unchanged + 1
        if tool == "explore_area":
            key = self.search_key(args)
            heading = receipt.result.data.get("heading", args.get("heading"))
            if receipt.result.data.get("found_target"):
                self.misses.pop(key, None)
            elif type(heading) is int and heading in range(4):
                self.misses.setdefault(key, set()).add(heading)

    @staticmethod
    def search_key(args: dict) -> str:
        return str(args.get("target") or args.get("category") or "any")

    def pivot(self, args: dict) -> dict:
        """Redirect a redundant surface probe, never authorize a deeper excavation."""
        tried = self.misses.get(self.search_key(args))
        if not tried or args.get("strategy") == "stairs":
            return args
        if args.get("heading") is not None and args["heading"] not in tried:
            return args
        for heading in range(4):
            if heading not in tried:
                return {**args, "heading": heading}
        return args


@dataclass(frozen=True)
class CompletedFocus:
    """Ordered output identities only. Neither quantities nor permissions carry over."""

    player: str
    items: tuple[str, ...]
    at: float = field(default_factory=time.monotonic)

    def references(self, player: str) -> dict[str, str]:
        if player != self.player or time.monotonic() - self.at >= 120:
            return {}
        return {f"@{i}": item for i, item in enumerate(self.items, 1)}


@dataclass
class WorldIndex:
    """Short-lived observation points across goals, scoped to a live world."""

    scope: tuple[str | None, str | None] = (None, None)
    views: dict[str, tuple[float, Cell]] = field(default_factory=dict)

    routes: dict[tuple[Cell, str], tuple[float, int]] = field(default_factory=dict)
    focus: CompletedFocus | None = None

    def clear(self) -> None:
        self.views.clear()
        self.routes.clear()
        self.focus = None
        self.scope = (None, None)

    def learn_source(self, before: State, source: str, product: str, receipt: Receipt) -> None:
        """Evidence about a local approach, never an instruction to harvest."""
        cell = block_cell(before.position)
        if (
            not before.game_session
            or self.scope != (before.game_session, before.dimension)
            or not receipt.after.connected
            or not cell
            or not any(r.name == source for r in before.resources)
        ):
            return
        delta = receipt.verdict.inventory_delta
        if receipt.result.status == "succeeded" and delta.get(product, 0) > 0:
            score = 1
        elif (
            receipt.result.status == "failed"
            and receipt.result.data.get("code") == "no_safe_route"
            and not delta
        ):
            score = -1
        else:
            return
        key = SpatialMemory.region(cell), source
        self.routes.pop(key, None)
        self.routes[key] = time.monotonic(), score
        while len(self.routes) > 64:
            self.routes.pop(next(iter(self.routes)))

    def confidence(self, state: State) -> dict[str, int]:
        cell = block_cell(state.position)
        if not cell or not state.connected or self.scope != (state.game_session, state.dimension):
            return {}
        region = SpatialMemory.region(cell)
        now = time.monotonic()
        return {
            r.name: sample[1]
            for r in state.resources
            if (sample := self.routes.get((region, r.name))) and now - sample[0] < 90
        }

    def observe(self, state: State, *, surface: bool) -> None:
        scope = state.game_session, state.dimension
        if scope != self.scope or not state.connected:
            self.clear()
            self.scope = scope
        here = block_cell(state.position)
        if not state.connected or not state.game_session or not here or not surface:
            return
        now = time.monotonic()
        # Retire a waypoint once a fresh scan from that very viewpoint no longer sees it.
        seen = {r.name for r in state.resources}
        for name, (_, viewpoint) in list(self.views.items()):
            if viewpoint == here and name not in seen:
                del self.views[name]
        for resource in state.resources:
            target = block_cell(resource.position)
            if target and math.dist(here, target) <= 12:
                self.views.pop(resource.name, None)
                self.views[resource.name] = now, here
        while len(self.views) > 64:
            self.views.pop(next(iter(self.views)))

    def recall(self, name: str) -> Cell | None:
        entry = self.views.get(name)
        if entry and time.monotonic() - entry[0] < 120:
            return entry[1]
        self.views.pop(name, None)
        return None
