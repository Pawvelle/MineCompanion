"""Proactive survival monitor with safe task preemption and resume.

Ported and adapted from Mindcraft `src/agent/modes.js` and
`src/agent/action_manager.js` (`resumeAction`, commit e1c1fc3ffa, MIT License).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from .client import GameError
from .registry import SkillContext
from .schemas import State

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


class SurvivalMonitor:
    """Periodic background survival checks (`auto_eat`, danger alerts, stuck watchdog)."""

    def __init__(self, config: SurvivalConfig | None = None) -> None:
        self.config = config or SurvivalConfig()
        self.suspended: SuspendedTask | None = None
        self._busy = False
        self._last_eat_at = -9999.0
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
            state = await agent.game.state()
            if not state.connected:
                self.clear_suspended()
                return False
            now = time.monotonic()
            await self._check_danger(agent, state, now)
            self._check_unstuck(state)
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

    async def _check_danger(self, agent: Agent, state: State, now: float) -> None:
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
        await self._safe_chat(agent, msg)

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

        food_name, _ = best_food
        self._last_eat_at = now
        suspended = self._capture_suspended(agent)
        self.suspended = suspended

        if suspended is not None or agent.scheduler.active is not None:
            await agent.scheduler.preempt()

        eat_gen = agent.scheduler.generation
        ctx = SkillContext(agent.game, agent.scheduler, agent.owner, True, eat_gen)
        eat_skill = agent.registry.skills["eat_food"]
        eat_fields = eat_skill.parameters.model_fields
        eat_args: dict[str, Any] = {}
        for field_name in ("item", "food", "food_name", "name"):
            if field_name in eat_fields:
                eat_args[field_name] = food_name
                break
        pre_state = await agent.game.state()
        result = await agent.registry.run("eat_food", eat_args, ctx)
        post_state = await agent.game.state()
        verification = agent.verifier.verify("eat_food", eat_args, pre_state, post_state, result)

        if verification.status != "succeeded":
            if result.status != "cancelled":
                await self._safe_chat(
                    agent, f"尝试进食 {food_name} 未生效：{verification.evidence}"
                )
            # Do not resume if cancelled by player stop; otherwise check stop_epoch below.
            if self.suspended is None or agent.scheduler.stop_epoch != (
                suspended.stop_epoch if suspended else agent.scheduler.stop_epoch
            ):
                self.clear_suspended()
                return True

        # Resume previously suspended task only if no player stop, preempt, or disconnect occurred.
        active_suspended = self.suspended
        self.clear_suspended()
        if active_suspended is None:
            return True
        if not post_state.connected:
            return True
        if agent.scheduler.stop_epoch != active_suspended.stop_epoch:
            return True
        if agent.scheduler.generation != eat_gen:
            return True

        await self._resume_suspended(agent, active_suspended)
        return True

    def _capture_suspended(self, agent: Agent) -> SuspendedTask | None:
        epoch = agent.scheduler.stop_epoch
        if agent.active_plan is not None and agent.active_plan.termination is None:
            return SuspendedTask(kind="plan", stop_epoch=epoch, plan=agent.active_plan)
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

    async def _resume_suspended(self, agent: Agent, suspended: SuspendedTask) -> None:
        fresh_gen = agent.scheduler.generation
        if suspended.kind == "continuous" and suspended.action_name:
            await self._safe_chat(agent, "已补充体力，继续之前的操作。")
            ctx = SkillContext(agent.game, agent.scheduler, agent.owner, True, fresh_gen)
            await agent.registry.run(suspended.action_name, suspended.action_args or {}, ctx)
        elif suspended.kind == "plan" and suspended.plan is not None:
            await self._safe_chat(agent, "已补充体力，继续刚才的任务。")
            reply = await agent.resume_plan(suspended.plan, fresh_gen)
            if reply:
                await self._safe_chat(agent, reply)

    @staticmethod
    async def _safe_chat(agent: Agent, text: str) -> None:
        try:
            await agent.game.chat(text)
            if agent.on_chat:
                st = await agent.game.state()
                agent.on_chat(st.username, text)
        except GameError:
            LOGGER.warning("生存提示发送失败：%s", text)
