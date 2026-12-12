"""Observed effects, local recovery and bounded recall. Never dispatch skills here."""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field

from .schemas import SkillResult, State
from .verifier import VerificationOutcome
from .world import Cell, block_cell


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


@dataclass
class WorldIndex:
    """Short-lived observation points across goals, scoped to a live world."""

    scope: tuple[str | None, str | None] = (None, None)
    views: dict[str, tuple[float, Cell]] = field(default_factory=dict)

    def observe(self, state: State, *, surface: bool) -> None:
        scope = state.game_session, state.dimension
        if scope != self.scope or not state.connected:
            self.views.clear()
            self.scope = scope
        here = block_cell(state.position)
        if not state.connected or not state.game_session or not here or not surface:
            return
        now = time.monotonic()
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
