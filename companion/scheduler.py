"""Own the mutually exclusive Minecraft action and invalidate stale decisions on stop."""

import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from typing import Any, Literal, TypeVar
from uuid import uuid4

from .client import GameClient, GameError
from .schemas import ACTIVE, Action, SkillResult

StopReason = Literal["player_stop", "preempted", "skill_timeout", "disconnect", "shutdown"]
T = TypeVar("T")
LOGGER = logging.getLogger(__name__)


@dataclass(eq=False)
class ActionOwner:
    """Authority of one skill invocation to reserve new actions."""

    valid: bool = True


_ACTION_OWNER: ContextVar[ActionOwner | None] = ContextVar("action_owner", default=None)


class TaskScheduler:
    def __init__(self, game: GameClient, *, cancel_timeout: float = 5.0):
        self.game = game
        self.cancel_timeout = cancel_timeout
        self.generation = 0
        self.stop_epoch = 0
        self.active: tuple[str, str, dict] | None = None
        self.active_generation: int | None = None
        self._active_owner: ActionOwner | None = None
        self.last_continuous: tuple[str, dict, float] | None = None
        self.last_stop_reason: StopReason | None = None
        self._stop_reasons: deque[tuple[int, StopReason]] = deque(maxlen=64)
        self.monitor: asyncio.Task | None = None
        self.on_continuous_failure: Callable[[Action, int], Awaitable[None]] | None = None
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

    async def run_for_generation(
        self, generation: int, work: Coroutine[Any, Any, T], *, owner: ActionOwner | None = None
    ) -> T:
        task_context = copy_context()
        if owner is not None:
            task_context.run(_ACTION_OWNER.set, owner)
        task = asyncio.create_task(work, context=task_context)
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
            self._active_owner = None
            self._uncertain_action_id = None
            self.last_continuous = None

    def is_current(self, expected_generation: int | None) -> bool:
        owner = _ACTION_OWNER.get()
        return (owner is None or owner.valid) and (
            expected_generation is None or expected_generation == self.generation
        )

    async def start(
        self,
        name: str,
        arguments: dict,
        timeout: float,
        generation: int,
        *,
        continuous: bool = False,
    ) -> SkillResult:
        owner = _ACTION_OWNER.get()
        if self._closed or not self.is_current(generation):
            return self._stale()
        if self.active and (
            self.active_generation != generation or self._uncertain_action_id == self.active[0]
        ):
            cleanup = await self._cancel_action(self.active[0])
            if self._closed or not self.is_current(generation):
                return self._stale()
            if not cleanup.data["cancel_confirmed"]:
                return cleanup
        if self.active:
            _, current, params = self.active
            if (current, params) == (name, arguments):
                return SkillResult(status="running", message="该动作正在进行。")
            cleanup = await self._cancel_action(self.active[0])
            if self._closed or not self.is_current(generation):
                return self._stale()
            if not cleanup.data["cancel_confirmed"]:
                return cleanup

        # Reserve the ID before yielding. A stop can cancel an in-flight submit by ID,
        # and the Bridge remembers a cancel that arrives before its submit.
        action_id = uuid4().hex
        self.active = (action_id, name, dict(arguments))
        self.active_generation = generation
        self._active_owner = owner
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
                # The monitor belongs to the scheduler after the initiating skill returns.
                monitor_context = copy_context()
                monitor_context.run(_ACTION_OWNER.set, None)
                self.monitor = asyncio.create_task(
                    self._monitor(action_id, name, generation, timeout), context=monitor_context
                )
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

    async def _monitor(self, action_id: str, name: str, generation: int, timeout: float) -> None:
        try:
            async with asyncio.timeout(timeout + 1):
                action = await self._wait(action_id, generation)
        except TimeoutError:
            if not self.active or self.active[0] != action_id:
                return
            cleanup = await self._cancel_action(action_id)
            action = Action(
                id=action_id,
                name=name,
                status="timed_out",
                reason="持续动作监控超时。" + cleanup.message,
            )
        if generation == self.generation and action.status in {"failed", "timed_out"}:
            LOGGER.info("持续动作 %s 结束，状态 %s，原因 %s", name, action.status, action.reason)
            if self.on_continuous_failure:
                await self.on_continuous_failure(action, generation)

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

    def _owns_active(self, generation: int, owner: ActionOwner | None) -> bool:
        return self.active_generation == generation and (
            owner is None or self._active_owner is owner
        )

    async def cancel_active_for(
        self, expected_generation: int, *, owner: ActionOwner | None = None
    ) -> SkillResult:
        """Cancel only an action owned by this generation and, if supplied, this invocation."""
        if not self.is_current(expected_generation):
            return self._stale()
        owner = owner or _ACTION_OWNER.get()
        action_id = (
            self.active[0]
            if self.active and self._owns_active(expected_generation, owner)
            else None
        )
        return await self._cancel_action(action_id)

    def _advance(self, reason: StopReason) -> tuple[int, str | None]:
        action_id = self.active[0] if self.active else None
        self._stop_reasons.append((self.generation, reason))
        self.generation += 1
        self.last_stop_reason = reason
        if reason in {"player_stop", "disconnect", "shutdown"}:
            self.stop_epoch += 1
        self.last_continuous = None
        self._cancel_stale_tasks(self.generation)
        if self.monitor and not self.monitor.done():
            self.monitor.cancel()
        return self.generation, action_id

    def stop_reason_for(self, generation: int) -> StopReason | None:
        return next(
            (reason for stopped, reason in reversed(self._stop_reasons) if stopped == generation),
            None,
        )

    async def stop(
        self, *, reason: StopReason = "player_stop", expected_generation: int | None = None
    ) -> SkillResult:
        if not self.is_current(expected_generation):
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
        self,
        expected_generation: int,
        *,
        cancel_timeout: float | None = None,
        owner: ActionOwner | None = None,
    ) -> tuple[bool, SkillResult]:
        if not self.is_current(expected_generation):
            return False, self._stale()
        owner = owner or _ACTION_OWNER.get()
        owns_action = self._owns_active(expected_generation, owner)
        if owner is not None and self.active is not None and not owns_action:
            # This invocation may fail while an earlier continuous action is still running.
            return True, await self._cancel_action(None)
        generation, action_id = self._advance("skill_timeout")
        result = await self._cancel_action(action_id if owns_action else None, cancel_timeout)
        if action_id is not None and not owns_action:
            result.data["cancel_confirmed"] = False
        result.data["stop_generation"] = generation
        return True, result

    async def close(self) -> None:
        if self._closed or not self.is_current(None):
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
