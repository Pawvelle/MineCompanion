"""Own the mutually exclusive Minecraft action and invalidate stale decisions on stop."""

import asyncio
from uuid import uuid4

from .client import GameClient, GameError
from .schemas import ACTIVE, Action, SkillResult


class TaskScheduler:
    def __init__(self, game: GameClient):
        self.game = game
        self.generation = 0
        self.stop_epoch = 0
        self.lock = asyncio.Lock()
        self.active: tuple[str, str, dict] | None = None
        self.last_continuous: tuple[str, dict, float] | None = None
        self.monitor: asyncio.Task | None = None

    async def start(
        self,
        name: str,
        arguments: dict,
        timeout: float,
        generation: int,
        *,
        continuous: bool = False,
    ) -> SkillResult:
        async with self.lock:
            if generation != self.generation:
                return SkillResult(status="cancelled", message="指令已失效。")
            if self.active:
                _, current, params = self.active
                message = (
                    "该动作正在进行。"
                    if (current, params) == (name, arguments)
                    else ("另一个动作仍在进行，请先停止。")
                )
                return SkillResult(status="running", message=message)
            action_id = uuid4().hex
            self.active = (action_id, name, arguments)
            try:
                action = await self.game.submit(action_id, name, arguments, timeout)
            except GameError:
                # A lost response may still mean the action started. Cancel by its known ID.
                await self._cancel_active()
                raise
            if action.status not in ACTIVE:
                self.active = None
                return self.result(action)
            if continuous:
                self.last_continuous = (name, dict(arguments), timeout)
                self.monitor = asyncio.create_task(self._monitor(action_id, name))
                return self.result(action)

        return self.result(await self._wait(action_id))

    async def _wait(self, action_id: str) -> Action:
        while self.active and self.active[0] == action_id:
            try:
                action = await self.game.action(action_id)
            except GameError:
                await asyncio.sleep(0.5)
                continue
            if action.status not in ACTIVE:
                if self.active and self.active[0] == action_id:
                    self.active = None
                return action
            await asyncio.sleep(0.25)
        return Action(id=action_id, name="", status="cancelled")

    async def _monitor(self, action_id: str, name: str) -> None:
        action = await self._wait(action_id)
        if action.status in {"failed", "timed_out"}:
            try:
                await self.game.chat(f"{name} 已结束：{action.reason or action.status}")
            except GameError:
                pass

    async def _cancel_active(self) -> SkillResult:
        if self.active is None:
            return SkillResult(status="succeeded", message="当前没有正在执行的动作。")
        action = await self.game.cancel(self.active[0])
        if action.status in ACTIVE:
            return SkillResult(status="failed", message="游戏端尚未确认停止。")
        self.active = None
        return SkillResult(status=action.status, message=action.reason or "动作已停止。")

    async def stop(self) -> SkillResult:
        self.generation += 1
        self.stop_epoch += 1
        self.last_continuous = None
        async with self.lock:
            return await self._cancel_active()

    async def preempt(self) -> SkillResult:
        """Cancel active action for internal survival preemption without clearing stop_epoch."""
        self.generation += 1
        async with self.lock:
            return await self._cancel_active()

    async def close(self) -> None:
        try:
            await self.stop()
        except GameError:
            pass
        if self.monitor:
            self.monitor.cancel()
            await asyncio.gather(self.monitor, return_exceptions=True)

    @staticmethod
    def result(action: Action) -> SkillResult:
        return SkillResult(
            status=action.status,
            message=action.reason or "",
            data={**action.data, "action_id": action.id},
        )
