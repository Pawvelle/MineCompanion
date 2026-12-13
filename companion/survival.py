"""Proactive survival monitor with safe task preemption and resume.

Ported and adapted from Mindcraft `src/agent/modes.js` and
`src/agent/action_manager.js` (`resumeAction`, commit e1c1fc3ffa, MIT License).
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from .client import GameError
from .cooperation import safe_to_work
from .dialogue import task_reply
from .registry import SkillContext
from .schemas import NearbyEntity, State

if TYPE_CHECKING:
    from .agent import Agent
    from .planner import TaskPlan

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class SurvivalConfig:
    eat_threshold: float = 12.0
    urgent_eat_threshold: float = 6.0
    eat_cooldown: float = 15.0
    danger_distance: float = 6.0
    danger_cooldown: float = 30.0
    low_health_threshold: float = 8.0
    unstuck_ticks: int = 8


@dataclass
class SuspendedTask:
    kind: Literal["continuous", "plan"]
    stop_epoch: int
    action_name: str | None = None
    action_args: dict[str, Any] | None = None
    action_timeout: float = 1800.0
    plan: TaskPlan | None = None
    waiting_since: float | None = None
    guide_action_id: str | None = None
    client_only: bool = False
    resume_when_safe: bool = False


class SurvivalMonitor:
    """Periodic background survival checks (`auto_eat`, danger alerts, stuck watchdog)."""

    def __init__(self, config: SurvivalConfig | None = None) -> None:
        self.config = config or SurvivalConfig()
        self.suspended: SuspendedTask | None = None
        self.eating = False
        self._busy = False
        self._last_eat_at = -9999.0
        self._last_flee_at = -9999.0
        self._last_danger_at = -9999.0
        self._last_hungry_notice_at = -9999.0
        self._last_action_pos: tuple[str, tuple[int, int, int]] | None = None
        self._stuck_count = 0

    def clear_suspended(self) -> None:
        self.suspended = None

    async def tick(self, agent: Agent) -> bool:
        """Inspect current game state and trigger survival actions when needed."""
        if self._busy:
            return False
        self._busy = True
        try:
            generation = agent.scheduler.generation
            state = await agent.game.state()
            if not agent.scheduler.is_current(generation):
                return False
            # Piggyback passive perception on the existing safety tick. Active
            # navigation owns its own observations (including underground probes).
            if agent.active_plan is None and agent.paused_task is None:
                agent.runner.runtime.world.observe(state, surface=True)
            if not state.connected:
                self.clear_suspended()
                return False
            now = time.monotonic()
            await self._check_danger(agent, state, now, generation)
            if generation != agent.scheduler.generation:
                return False
            self._check_unstuck(state)
            threat = min(
                (
                    entity
                    for entity in state.entities
                    if entity.threat and entity.distance <= self.config.danger_distance
                ),
                key=lambda entity: entity.distance,
                default=None,
            )
            if threat and now - self._last_flee_at >= 2:
                if await self._retreat(agent, state, threat, now):
                    return True
            return await self._check_auto_eat(agent, state, now)
        except GameError:
            return False
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("SurvivalMonitor 检查异常")
            return False
        finally:
            self._busy = False

    async def _check_danger(self, agent: Agent, state: State, now: float, generation: int) -> None:
        if now - self._last_danger_at < self.config.danger_cooldown:
            return
        nearby_threats = [
            e for e in state.entities if e.threat and e.distance <= self.config.danger_distance
        ]
        low_health = state.health is not None and state.health <= self.config.low_health_threshold
        if not nearby_threats and not low_health:
            return
        self._last_danger_at = now
        if nearby_threats:
            nearest = min(nearby_threats, key=lambda e: e.distance)
            msg = f"注意安全，附近 {nearest.distance:.1f} 格有 {nearest.name}！"
        else:
            msg = f"当前生命值偏低（{state.health:.0f}/20），请注意周围危险。"
        await self._safe_chat(agent, msg, generation)

    async def _retreat(self, agent: Agent, state: State, threat: NearbyEntity, now: float) -> bool:
        skill = agent.registry.skills.get("navigate_to")
        if skill is None or "walk_only" not in skill.parameters.model_fields or not state.position:
            return False
        dx = state.position["x"] - threat.position["x"]
        dz = state.position["z"] - threat.position["z"]
        distance = math.hypot(dx, dz)
        if distance < 0.1:
            return False
        self._last_flee_at = now
        self.suspended = self.capture(agent)
        self.eating = True
        scheduler = agent.scheduler
        generation = scheduler.generation
        try:
            if self.suspended is not None or scheduler.active is not None:
                stop = await scheduler.preempt()
                generation = stop.data["stop_generation"]
                if not stop.data["cancel_confirmed"] or not scheduler.is_current(generation):
                    return True
            away = math.atan2(dz, dx)
            for angle in (away, away + math.pi / 3, away - math.pi / 3):
                if not scheduler.is_current(generation):
                    return True
                args = {
                    "x": math.floor(state.position["x"] + 10 * math.cos(angle)),
                    "y": math.floor(state.position["y"]),
                    "z": math.floor(state.position["z"] + 10 * math.sin(angle)),
                    "walk_only": True,
                }
                # A nearby dry cell suffices when terrain changes height along the escape.
                if "radius" in skill.parameters.model_fields:
                    args["radius"] = 2
                result = await scheduler.start("navigate_to", args, 5, generation)
                if result.status in {"succeeded", "cancelled", "timed_out"}:
                    break
            if not scheduler.is_current(generation):
                return True
            current = await agent.game.state()
            pending = self.suspended
            if pending is not None and scheduler.stop_epoch == pending.stop_epoch:
                if self.ready_to_resume(pending, current):
                    await self.resume(agent, pending, generation)
                elif agent.paused_task is None:
                    pending.resume_when_safe = True
                    agent.paused_task = pending
            return True
        finally:
            self.eating = False
            self.clear_suspended()

    @staticmethod
    def ready_to_resume(pending: SuspendedTask, state: State) -> bool:
        if not state.connected or not safe_to_work(state):
            return False
        if pending.action_name == "follow":
            player = (pending.action_args or {}).get("player")
            if player not in state.players:
                return False
            target = state.player_positions.get(player)
            if target and any(
                entity.threat
                and math.dist(
                    [target[axis] for axis in "xyz"],
                    [entity.position[axis] for axis in "xyz"],
                )
                <= 6
                for entity in state.entities
            ):
                return False
        return True

    def _check_unstuck(self, state: State) -> None:
        if not state.action or not state.position:
            self._last_action_pos = None
            self._stuck_count = 0
            return
        rounded = (
            round(state.position.get("x", 0.0)),
            round(state.position.get("y", 0.0)),
            round(state.position.get("z", 0.0)),
        )
        key = (state.action.id, rounded)
        if self._last_action_pos == key:
            self._stuck_count += 1
            if self._stuck_count == self.config.unstuck_ticks:
                LOGGER.warning("动作 %s 连续 %d 秒位置未变化", state.action.name, self._stuck_count)
        else:
            self._last_action_pos = key
            self._stuck_count = 0

    async def _check_auto_eat(self, agent: Agent, state: State, now: float) -> bool:
        if state.food is None or state.food > self.config.eat_threshold:
            return False
        urgent = state.food <= self.config.urgent_eat_threshold
        if not urgent and now - self._last_eat_at < self.config.eat_cooldown:
            return False

        inv = agent.data.normalize_inventory(state.inventory)
        best_food = agent.data.best_food_in_inventory(inv)
        if not best_food:
            if now - self._last_hungry_notice_at >= self.config.danger_cooldown:
                self._last_hungry_notice_at = now
                await self._safe_chat(agent, "我有点饿了，但背包里没有可吃的食物。")
            return False

        if "eat_food" not in agent.registry.skills:
            return False

        self._last_eat_at = now
        self.eating = True
        try:
            return await self._eat_and_resume(agent, best_food[0])
        finally:
            self.eating = False
            self.clear_suspended()

    async def _eat_and_resume(self, agent: Agent, food_name: str) -> bool:
        scheduler = agent.scheduler
        self.suspended = self.capture(agent)
        eat_gen = agent.scheduler.generation
        if self.suspended is not None or scheduler.active is not None:
            preempted = await scheduler.preempt()
            eat_gen = preempted.data["stop_generation"]
            if not preempted.data["cancel_confirmed"] or eat_gen != scheduler.generation:
                return False

        ctx = SkillContext(agent.game, scheduler, agent.owner, True, eat_gen)
        eat_skill = agent.registry.skills["eat_food"]
        eat_fields = eat_skill.parameters.model_fields
        eat_args: dict[str, Any] = {}
        for field_name in ("item", "food", "food_name", "name"):
            if field_name in eat_fields:
                eat_args[field_name] = food_name
                break
        pre_state = await agent.game.state()
        result = await agent.registry.run("eat_food", eat_args, ctx)
        resume_gen = eat_gen
        if result.status == "timed_out":
            resume_gen = result.data.get("stop_generation", eat_gen)
        if resume_gen != scheduler.generation or result.status == "cancelled":
            return True
        post_state = await agent.game.state()
        verification = agent.verifier.verify("eat_food", eat_args, pre_state, post_state, result)

        if verification.status == "running":
            return True
        if verification.status != "succeeded":
            await self._safe_chat(agent, "我刚才没吃成，先缓一下。", resume_gen)
            if result.status == "timed_out" and result.data.get("cancel_confirmed") is False:
                return True

        active_suspended = self.suspended
        if (
            active_suspended is not None
            and post_state.connected
            and scheduler.stop_epoch == active_suspended.stop_epoch
            and scheduler.generation == resume_gen
        ):
            await self.resume(agent, active_suspended, resume_gen)
        return True

    def capture(self, agent: Agent) -> SuspendedTask | None:
        epoch = agent.scheduler.stop_epoch
        if agent.active_plan is not None and agent.active_plan.termination is None:
            return SuspendedTask(kind="plan", stop_epoch=epoch, plan=agent.active_plan.checkpoint())
        if agent.scheduler.active is not None and agent.scheduler.last_continuous is not None:
            name, args, timeout = agent.scheduler.last_continuous
            return SuspendedTask(
                kind="continuous",
                stop_epoch=epoch,
                action_name=name,
                action_args=dict(args),
                action_timeout=timeout,
            )
        return None

    async def resume(self, agent: Agent, suspended: SuspendedTask, generation: int) -> None:
        if suspended.kind == "continuous" and suspended.action_name:
            ctx = SkillContext(agent.game, agent.scheduler, agent.owner, True, generation)
            result = await agent.registry.run(
                suspended.action_name, suspended.action_args or {}, ctx
            )
            if result.status == "running":
                if (
                    agent.paused_task
                    and agent.paused_task.guide_action_id
                    and agent.scheduler.active
                ):
                    agent.paused_task.guide_action_id = agent.scheduler.active[0]
                await self._safe_chat(agent, "已恢复之前的操作。", generation)
        elif suspended.kind == "plan" and suspended.plan is not None:
            completed = await agent._resume_task_plan(suspended.plan, generation)
            if completed.reply_generation is not None:
                await self._safe_chat(
                    agent, task_reply(completed, agent.data), completed.reply_generation
                )

    @staticmethod
    async def _safe_chat(agent: Agent, text: str, generation: int | None = None) -> None:
        try:
            await agent.report(text, generation=generation)
        except GameError:
            LOGGER.warning("生存提示发送失败：%s", text)
