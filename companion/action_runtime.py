"""Shared plan checkpoint and sole action commit boundary for both policies."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from .client import GameClient
from .cooperation import HelpRequest
from .episode import Episode, Receipt, WorldIndex
from .mcdata import GameData
from .objectives import SurveyObjective
from .registry import SkillContext, SkillRegistry
from .scheduler import StopReason, TaskScheduler
from .schemas import SkillResult, State
from .verifier import ExecutionVerifier, VerificationOutcome
from .world import Cell, SpatialMemory, StationMemory

TerminationReason = Literal[
    "completed",
    "continuous_started",
    "cancelled",
    "blocked",
    "stalled",
    "budget_exhausted",
    "waiting_for_player",
    "failed",
]


@dataclass
class TaskStep:
    index: int
    tool: str
    arguments: dict[str, Any]
    status: str
    message: str
    verification: VerificationOutcome | None = None

    def summary(self) -> str:
        status = self.verification.status if self.verification else self.status
        evidence = self.verification.evidence if self.verification else self.message
        return f"#{self.index} {self.tool}({status}): {evidence[:80]}"


@dataclass
class TaskPlan:
    goal: str
    player: str
    owner: bool
    generation: int
    max_steps: int = 10
    target_item: str | None = None
    target_count: int = 1
    deliver_to: str | None = None
    generic_wood_goal: bool = False
    generic_plank_goal: bool = False
    steps: list[TaskStep] = field(default_factory=list)
    termination: TerminationReason | None = None
    final_reply: str = ""
    last_failure: str = ""
    last_success: str = ""
    last_result_json: str = ""
    last_critique: str = ""
    consecutive_failures: int = 0
    no_tool_turns: int = 0
    deterministic_started: bool = False
    target_verified: bool = False
    delivered: bool = False
    receipt_confirmed: bool = False
    return_to_player: bool = False
    returned_to_player: bool = False
    help: HelpRequest | None = None
    guidance: Cell | None = None
    guided_by: str | None = None
    model_calls: int = 0
    skill_calls: int = 0
    deterministic_steps: int = 0
    replan_count: int = 0
    grounding_retries: int = 0
    repeat_pivots: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seen_fingerprints: set[tuple[str, str, str]] = field(default_factory=set)
    plan_id: int = 0
    goal_id: str = field(default_factory=lambda: uuid4().hex)
    event_started: bool = False
    reply_generation: int | None = None
    phase: Literal["idle", "planning", "executing"] = "idle"
    active_skill_name: str | None = None
    active_skill_cancellation: str | None = None
    stop_reason: StopReason | None = None
    navigation_target: dict[str, int] | None = None
    space: SpatialMemory = field(default_factory=SpatialMemory)
    deadline: float = field(default_factory=lambda: time.monotonic() + 480)
    batch: tuple[tuple[str, int], ...] = ()
    handed_over: int = 0
    confirmed_all: bool = True
    verified_stock: dict[str, int] = field(default_factory=dict)

    survey: SurveyObjective | None = None
    objective_retries: int = 0
    episode: Episode = field(default_factory=Episode)

    def checkpoint(self) -> TaskPlan:
        """Freeze confirmed work, including mutable navigation and recovery budgets."""
        return deepcopy(self)

    def outstanding(self) -> tuple[tuple[str, int], ...]:
        if self.batch:
            return self.batch[self.handed_over :]
        return ((self.target_item or "", self.target_count),)


def state_fingerprint(data: GameData, state: State) -> str:
    inv = data.normalize_inventory(state.inventory)
    inv_part = ",".join(f"{k}:{v}" for k, v in sorted(inv.items()))
    pos = state.position or {}
    pos_part = f"{round(pos.get('x', 0.0))},{round(pos.get('y', 0.0))},{round(pos.get('z', 0.0))}"
    food_part = f"{state.food}"
    resource_part = ",".join(sorted({resource.name for resource in state.resources}))
    return f"{inv_part}|{pos_part}|{food_part}|{resource_part}"


@dataclass
class ActionRuntime:
    game: GameClient
    registry: SkillRegistry
    scheduler: TaskScheduler
    verifier: ExecutionVerifier
    on_step: Callable[[TaskPlan, str, str], None] | None = None
    stations: StationMemory = field(default_factory=StationMemory)
    world: WorldIndex = field(default_factory=WorldIndex)

    def is_stale(self, plan: TaskPlan) -> bool:
        return plan.generation != self.scheduler.generation

    def cancel_plan(self, plan: TaskPlan) -> TaskPlan:
        plan.termination = "cancelled"
        plan.stop_reason = self.scheduler.stop_reason_for(plan.generation)
        plan.final_reply = ""
        plan.reply_generation = None
        return plan

    async def observe(self, plan: TaskPlan) -> State:
        state = await self.scheduler.run_for_generation(plan.generation, self.game.state())
        if self.is_stale(plan):
            raise asyncio.CancelledError
        if plan.space.scope != (state.game_session, state.dimension):
            plan.seen_fingerprints.clear()
            plan.episode.misses.clear()
        plan.space.observe(state)
        self.world.observe(state, surface=plan.space.shaft_entry is None)
        self.stations.observe(state)
        return state

    def _owns_single_stop(self, generation_before: int, result: SkillResult, *, tool: str) -> bool:
        """True when this result is the only generation bump and still current.

        The scheduler stamps the generation advanced by this request. A later
        preempt or external stop makes the stamp stale.
        """
        stamped = result.data.get("stop_generation")
        current = self.scheduler.generation
        if stamped is None:
            return (
                result.status == "timed_out"
                and "cancel_confirmed" in result.data
                and current == generation_before
            )
        if stamped != current or current != generation_before + 1:
            return False
        return tool == "stop" or result.status == "timed_out"

    @staticmethod
    def _controlled_stop_message(result: SkillResult) -> str:
        if result.message:
            return result.message
        if result.status == "timed_out":
            return "技能执行超时。"
        if result.status == "failed":
            return "游戏端尚未确认停止。"
        if result.status == "cancelled":
            return "动作已取消。"
        return "当前没有正在执行的动作。"

    def _stage_controlled_stop(self, plan: TaskPlan, result: SkillResult) -> None:
        message = self._controlled_stop_message(result)
        plan.final_reply = message
        if result.status == "cancelled":
            plan.termination = "cancelled"
            return
        if result.status in {"failed", "timed_out"}:
            plan.termination = "failed"
            plan.last_failure = message
            return
        plan.termination = "completed"

    def _finish_owned_stop(
        self,
        plan: TaskPlan,
        tool: str,
        arguments: dict[str, Any],
        pre_state: State,
        result: SkillResult,
        generation_before: int,
    ) -> bool:
        """Record a stop using its cancellation acknowledgement."""
        if not self._owns_single_stop(generation_before, result, tool=tool):
            return False
        self._stage_controlled_stop(plan, result)
        plan.reply_generation = result.data.get("stop_generation", generation_before)
        plan.stop_reason = "skill_timeout" if result.status == "timed_out" else "player_stop"
        verification = self.verifier.verify(tool, arguments, pre_state, pre_state, result)
        plan.steps.append(
            TaskStep(
                index=len(plan.steps) + 1,
                tool=tool,
                arguments=dict(arguments),
                status=result.status,
                message=result.message,
                verification=verification,
            )
        )
        plan.last_result_json = result.model_dump_json()
        if result.status in {"failed", "timed_out"}:
            plan.last_critique = verification.critique
        return True

    async def act(
        self,
        plan: TaskPlan,
        tool: str,
        args: dict[str, Any],
        context: SkillContext,
        pre_state: State,
    ) -> Receipt | None:
        """Single dispatch/observe/commit boundary for model and dependency actions."""
        if self.is_stale(plan):
            self.cancel_plan(plan)
            return None
        if time.monotonic() >= plan.deadline:
            plan.termination = "budget_exhausted"
            plan.final_reply = "任务已达到时间上限。"
            return None
        plan.skill_calls += 1
        skill = self.registry.skills.get(tool)
        generation_before = self.scheduler.generation
        plan.phase = "executing"
        plan.active_skill_name = tool
        plan.active_skill_cancellation = skill.cancellation if skill else None
        if self.on_step and skill and skill.owner_only:
            self.on_step(plan, tool, "executing")
        plan.episode.pending_transfer = tool == "give_item"
        try:
            result = await self.registry.run(tool, args, context)
        finally:
            plan.active_skill_name = None
            plan.active_skill_cancellation = None
        if self._finish_owned_stop(plan, tool, dict(args), pre_state, result, generation_before):
            return None
        if self.is_stale(plan):
            self.cancel_plan(plan)
            return None

        post_state = await self.observe(plan)
        if (pre_state.game_session, pre_state.dimension) != (
            post_state.game_session,
            post_state.dimension,
        ):
            self.cancel_plan(plan)
            return None
        verification = self.verifier.verify(tool, args, pre_state, post_state, result)
        receipt = Receipt(result, post_state, verification)
        plan.episode.pending_transfer = False
        plan.episode.record(tool, args, pre_state, receipt)
        plan.steps.append(
            TaskStep(
                index=len(plan.steps) + 1,
                tool=tool,
                arguments=dict(args),
                status=result.status,
                message=result.message,
                verification=verification,
            )
        )
        if self.on_step and skill and skill.owner_only:
            self.on_step(plan, tool, verification.status)
        plan.last_result_json = result.model_dump_json()

        if verification.status == "cancelled" or result.status == "cancelled":
            plan.termination = "cancelled"
            plan.final_reply = result.message or "动作已取消。"
            return None
        if verification.status == "running":
            plan.termination = "continuous_started"
            plan.final_reply = verification.evidence
            return None

        if verification.status in {"succeeded", "partial", "unverifiable"}:
            plan.last_failure = ""
            plan.consecutive_failures = 0
            plan.last_success = verification.evidence
            plan.last_critique = verification.critique
        else:
            plan.consecutive_failures += 1
            plan.last_failure = verification.evidence
            plan.last_critique = verification.critique
        return receipt
