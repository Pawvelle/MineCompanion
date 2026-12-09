"""Own the mutually exclusive Minecraft action and invalidate stale decisions on stop."""

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any, Literal, TypeVar
from uuid import uuid4

from .client import GameClient, GameError
from .schemas import ACTIVE, Action, SkillResult

StopReason = Literal["player_stop", "preempted", "skill_timeout", "disconnect", "shutdown"]
T = TypeVar("T")
LOGGER = logging.getLogger(__name__)


class TaskScheduler:
    def __init__(self, game: GameClient, *, cancel_timeout: float = 5.0):
        self.game = game
        self.cancel_timeout = cancel_timeout
        self.generation = 0
        self.stop_epoch = 0
        self.active: tuple[str, str, dict] | None = None
        self.active_generation: int | None = None
        self.last_continuous: tuple[str, dict, float] | None = None
        self.last_stop_reason: StopReason | None = None
        self.monitor: asyncio.Task | None = None
        self._tasks: dict[int, dict[asyncio.Task, asyncio.Future]] = {}
        self._cancel_jobs: dict[str, asyncio.Task[SkillResult]] = {}
        self._uncertain_action_id: str | None = None
        self._pending: set[asyncio.Task] = set()
        self._closed = False
        self._chat_lock = asyncio.Lock()

    def _track(self, task: asyncio.Task) -> None:
        self._pending.add(task)
        task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task) -> None:
        self._pending.discard(task)
        if not task.cancelled():
            task.exception()  # The waiter may have been invalidated while the task was unwinding.

    def register_task(self, generation: int, task: asyncio.Task[T]) -> asyncio.Future[T]:
        self._track(task)
        waiter = asyncio.shield(task)
        if self._closed or generation != self.generation:
            waiter.cancel()
            task.cancel()
        else:
            self._tasks.setdefault(generation, {})[task] = waiter
            task.add_done_callback(lambda done: self.unregister_task(generation, done))
        return waiter

    def unregister_task(self, generation: int, task: asyncio.Task) -> None:
        bucket = self._tasks.get(generation)
        if bucket is not None:
            bucket.pop(task, None)
            if not bucket:
                self._tasks.pop(generation, None)

    async def run_for_generation(self, generation: int, work: Coroutine[Any, Any, T]) -> T:
        task = asyncio.create_task(work)
        waiter = self.register_task(generation, task)
        try:
            return await waiter
        finally:
            self.unregister_task(generation, task)
            if not task.done() and not task.cancelling():
                task.cancel()

    def _cancel_stale_tasks(self, current_generation: int) -> None:
        current = asyncio.current_task()
        for generation, tasks in self._tasks.items():
            if generation < current_generation:
                for task, waiter in tasks.items():
                    if task is not current and not waiter.done():
                        waiter.cancel()
                        task.cancel()

    def _clear_active(self, action_id: str) -> None:
        if self.active is not None and self.active[0] == action_id:
            self.active = None
            self.active_generation = None
            self._uncertain_action_id = None
            self.last_continuous = None

    async def start(
        self,
        name: str,
        arguments: dict,
        timeout: float,
        generation: int,
        *,
        continuous: bool = False,
    ) -> SkillResult:
        if self._closed or generation != self.generation:
            return self._stale()
        if self.active and (
            self.active_generation != generation or self._uncertain_action_id == self.active[0]
        ):
            cleanup = await self._cancel_action(self.active[0])
            if self._closed or generation != self.generation:
                return self._stale()
            if not cleanup.data["cancel_confirmed"]:
                return cleanup
        if self.active:
            _, current, params = self.active
            message = (
                "该动作正在进行。"
                if (current, params) == (name, arguments)
                else "另一个动作仍在进行，请先停止。"
            )
            return SkillResult(status="running", message=message)

        # Reserve the ID before yielding. A stop can cancel an in-flight submit by ID,
        # and the Bridge remembers a cancel that arrives before its submit.
        action_id = uuid4().hex
        self.active = (action_id, name, dict(arguments))
        self.active_generation = generation
        self.last_continuous = None
        try:
            action = await self.game.submit(action_id, name, arguments, timeout)
            if generation != self.generation or not self.active or self.active[0] != action_id:
                return self._stale()
            if action.status not in ACTIVE:
                self._clear_active(action_id)
                return self.result(action)
            if continuous:
                self.last_continuous = (name, dict(arguments), timeout)
                self.monitor = asyncio.create_task(self._monitor(action_id, name, generation))
                self._track(self.monitor)
                return self.result(action)
            return self.result(await self._wait(action_id, generation))
        except asyncio.CancelledError:
            # If stop already advanced the generation, it owns cleanup for this ID.
            if generation == self.generation and self.active and self.active[0] == action_id:
                self._request_cancel(action_id, self.cancel_timeout)
            raise
        except GameError:
            if self.active and self.active[0] == action_id:
                await self._cancel_action(action_id)
            raise

    async def _wait(self, action_id: str, generation: int) -> Action:
        while generation == self.generation and self.active and self.active[0] == action_id:
            try:
                action = await self.game.action(action_id)
            except GameError:
                await asyncio.sleep(0.5)
                continue
            if generation != self.generation or not self.active or self.active[0] != action_id:
                break
            if action.status not in ACTIVE:
                self._clear_active(action_id)
                return action
            await asyncio.sleep(0.25)
        return Action(id=action_id, name="", status="cancelled")

    async def _monitor(self, action_id: str, name: str, generation: int) -> None:
        action = await self._wait(action_id, generation)
        if generation == self.generation and action.status in {"failed", "timed_out"}:
            try:
                await self.send_chat(f"{name} 已结束：{action.reason or action.status}", generation)
            except (GameError, TimeoutError):
                pass

    async def send_chat(self, text: str, generation: int) -> bool:
        """Serialize local sends and abandon waiting if their generation is invalidated."""
        if not text.strip():
            return False
        async with self._chat_lock:
            if self._closed or generation != self.generation:
                return False
            try:
                async with asyncio.timeout(self.cancel_timeout):
                    await self.run_for_generation(generation, self.game.chat(text))
            except asyncio.CancelledError:
                caller = asyncio.current_task()
                if generation != self.generation and caller is not None and not caller.cancelling():
                    return False
                raise
            return True

    def _request_cancel(self, action_id: str, timeout: float) -> asyncio.Task[SkillResult]:
        job = self._cancel_jobs.get(action_id)
        if job is None:
            self._uncertain_action_id = action_id
            job = asyncio.create_task(self._confirm_cancel(action_id, timeout))
            self._cancel_jobs[action_id] = job
            self._track(job)
        return job

    async def _cancel_action(
        self, action_id: str | None, timeout: float | None = None
    ) -> SkillResult:
        if action_id is None:
            return SkillResult(
                status="succeeded",
                message="当前没有正在执行的动作。",
                data={"cancel_confirmed": True},
            )
        job = self._request_cancel(action_id, self.cancel_timeout if timeout is None else timeout)
        result = await asyncio.shield(job)
        return result.model_copy(deep=True)

    async def _confirm_cancel(self, action_id: str, timeout: float) -> SkillResult:
        request = asyncio.create_task(self.game.cancel(action_id))
        self._track(request)
        message = "游戏端尚未确认停止。"
        try:
            async with asyncio.timeout(timeout):
                action = await asyncio.shield(request)
            if action.id == action_id and action.status not in ACTIVE:
                self._clear_active(action_id)
                status = "cancelled" if action.status == "cancelled" else "succeeded"
                message = action.reason or "动作已停止。"
                if action.status in {"failed", "timed_out"}:
                    message = f"先前动作已结束：{action.reason or action.status}"
                return SkillResult(status=status, message=message, data={"cancel_confirmed": True})
        except TimeoutError:
            message = "取消动作超时，游戏端尚未确认停止。"
        except GameError as exc:
            message = f"游戏端尚未确认停止：{exc}"
        finally:
            if not request.done():
                request.cancel()
            self._cancel_jobs.pop(action_id, None)
        return SkillResult(status="failed", message=message, data={"cancel_confirmed": False})

    async def cancel_active_for(self, expected_generation: int) -> SkillResult:
        """Cancel only the action owned by the current expected generation."""
        if expected_generation != self.generation:
            return self._stale()
        action_id = (
            self.active[0]
            if self.active and self.active_generation == expected_generation
            else None
        )
        return await self._cancel_action(action_id)

    def _advance(self, reason: StopReason) -> tuple[int, str | None]:
        action_id = self.active[0] if self.active else None
        self.generation += 1
        self.last_stop_reason = reason
        if reason in {"player_stop", "disconnect", "shutdown"}:
            self.stop_epoch += 1
        self.last_continuous = None
        self._cancel_stale_tasks(self.generation)
        if self.monitor and not self.monitor.done():
            self.monitor.cancel()
        return self.generation, action_id

    async def stop(
        self, *, reason: StopReason = "player_stop", expected_generation: int | None = None
    ) -> SkillResult:
        if expected_generation is not None and expected_generation != self.generation:
            return self._stale()
        generation, action_id = self._advance(reason)
        already_cancelling = action_id in self._cancel_jobs
        result = await self._cancel_action(action_id)
        if already_cancelling and result.data["cancel_confirmed"]:
            result = await self._cancel_action(None)
        result.data["stop_generation"] = generation
        return result

    async def preempt(self, *, reason: StopReason = "preempted") -> SkillResult:
        """Invalidate old work without advancing the player-stop epoch."""
        return await self.stop(reason=reason)

    async def cancel_for_timeout(
        self, expected_generation: int, *, cancel_timeout: float | None = None
    ) -> tuple[bool, SkillResult]:
        if expected_generation != self.generation:
            return False, self._stale()
        owns_action = self.active_generation == expected_generation
        generation, action_id = self._advance("skill_timeout")
        result = await self._cancel_action(action_id if owns_action else None, cancel_timeout)
        if action_id is not None and not owns_action:
            result.data["cancel_confirmed"] = False
        result.data["stop_generation"] = generation
        return True, result

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self.stop(reason="shutdown")
        pending = {
            task for task in self._pending if not task.done() and task is not asyncio.current_task()
        }
        for task in pending:
            if not task.cancelling():
                task.cancel()
        if pending:
            _, outstanding = await asyncio.wait(pending, timeout=self.cancel_timeout)
            if outstanding:
                LOGGER.warning("%d 个协程在关闭期限内未退出", len(outstanding))

    @staticmethod
    def _stale() -> SkillResult:
        return SkillResult(status="cancelled", message="指令已失效。")

    @staticmethod
    def result(action: Action) -> SkillResult:
        return SkillResult(
            status=action.status,
            message=action.reason or "",
            data={**action.data, "action_id": action.id},
        )
