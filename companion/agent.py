"""Handle game chats, multi-step planning, verification, and survival hooks."""

from __future__ import annotations

import asyncio
import logging
import re
from collections import deque
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from .client import GameClient, GameError
from .context import ContextBuilder
from .dialogue import readable, task_reply
from .events import EventJournal
from .grounding import is_hypothetical
from .mcdata import GameData, load_game_data
from .memory import Memory
from .models import ModelClient, ModelError
from .planner import TaskPlan, TaskRunner, parse_goal_intent
from .registry import SkillRegistry
from .scheduler import TaskScheduler
from .schemas import Event, SkillResult, State
from .survival import SurvivalMonitor, SuspendedTask
from .verifier import ExecutionVerifier

if TYPE_CHECKING:
    from .persona import PersonaConfig

LOGGER = logging.getLogger(__name__)
STOP = re.compile(
    r"^(?:!stop\b|停止(?:(?:当前|现在|目前|所有|一切)?(?:跟随|动作|任务))?"
    r"|停下|别跟了|先别跟了|原地等我)(?:[，。！,.!\s]|$)",
    re.IGNORECASE,
)

QUIET_CHAT = re.compile(
    r"^(?:你好|嗨|在吗|早上好|晚上好|聊聊|想聊|现在想聊|进度怎么样|"
    r"进行得怎么样|做到哪了|你现在在哪|你现在在做什么|how(?:’|')?s it going|hi\b)",
    re.IGNORECASE,
)


@dataclass
class InputTurn:
    id: str
    origin: Literal["vanilla", "client"]
    finished: bool = False


@dataclass(frozen=True)
class InputCommand:
    id: str
    generation: int
    text: str | None


class Agent:
    def __init__(
        self,
        game: GameClient,
        model: ModelClient,
        registry: SkillRegistry,
        scheduler: TaskScheduler,
        memory: Memory,
        owner: str,
        max_steps: int = 10,
        on_chat: Callable[[str, str], None] | None = None,
        *,
        game_data: GameData | None = None,
        context_max_chars: int = 5200,
        context_max_tokens: int = 3200,
        persona: PersonaConfig | None = None,
        survival: SurvivalMonitor | None = None,
        events: EventJournal | None = None,
        native_chat: bool = True,
        on_error: Callable[[str], None] | None = None,
    ):
        self.game = game
        self.model = model
        self.registry = registry
        self.scheduler = scheduler
        self.memory = memory
        self.owner = owner
        self.max_steps = max_steps
        self.on_chat = on_chat
        self.on_error = on_error
        self.events = events
        self.native_chat = native_chat
        self.inbox: asyncio.Queue[InputCommand] = asyncio.Queue(maxsize=32)
        self._turn: ContextVar[InputTurn | None] = ContextVar("input_turn", default=None)
        self.data = game_data or load_game_data("26.1")
        self.context_builder = ContextBuilder(
            self.data, max_chars=context_max_chars, max_tokens=context_max_tokens
        )
        self.verifier = ExecutionVerifier(self.data)
        self.runner = TaskRunner(
            game=self.game,
            model=self.model,
            registry=self.registry,
            scheduler=self.scheduler,
            data=self.data,
            context_builder=self.context_builder,
            verifier=self.verifier,
            on_step=self._task_step,
        )
        self.persona = persona
        self.survival = survival if survival is not None else SurvivalMonitor()
        self.active_plan: TaskPlan | None = None
        self.paused_task: SuspendedTask | None = None
        self.last_plan: TaskPlan | None = None
        self.plan_history: deque[TaskPlan] = deque(maxlen=20)
        self._plan_seq = 0
        self._latest_owner_plan_id = 0
        self._owner_request = 0

    def _next_plan_id(self) -> int:
        self._plan_seq += 1
        return self._plan_seq

    async def prompt(self, player: str, text: str, owner: bool) -> list[dict[str, str]]:
        state = await self.game.state()
        goal_item, goal_count, _ = self._goal_for_prompt(text, player, owner)
        goal_plan = None
        if goal_item:
            from .item_goal import plan_item_goal

            goal_plan = plan_item_goal(
                self.data,
                goal_item,
                goal_count,
                self.data.normalize_inventory(state.inventory),
                [r.name for r in state.resources],
            )
        return self.context_builder.build_messages(
            player=player,
            owner=owner,
            text=text,
            state=state,
            skills_catalog=self.registry.catalog(),
            memory_context=self.memory.context(player),
            persona_prompt=self._persona_prompt(player),
            goal_plan=goal_plan,
        )

    def _goal_for_prompt(
        self, text: str, player: str, owner: bool
    ) -> tuple[str | None, int, str | None]:
        if not owner:
            return None, 1, None
        return parse_goal_intent(self.data, text, player)

    def _persona_prompt(self, player: str) -> str:
        if self.persona is None:
            return ""
        from .persona import render_persona_prompt

        prefs = getattr(self.memory, "get_preferences", lambda _p: {})(player)
        return render_persona_prompt(self.persona, prefs)

    @staticmethod
    def observation(state: State) -> dict:
        counts: dict[str, int] = {}
        for slot in state.inventory:
            name, count = slot.get("name"), slot.get("count")
            if isinstance(name, str) and type(count) is int:
                counts[name] = counts.get(name, 0) + count
        return {
            **state.model_dump(exclude={"inventory", "resources", "entities"}),
            "inventory": [
                {"name": name, "count": count} for name, count in list(counts.items())[:18]
            ],
            "inventory_truncated": len(counts) > 18,
            "resources": [item.model_dump() for item in state.resources[:6]],
            "entities": [item.model_dump() for item in state.entities[:6]],
        }

    def enqueue(self, command_id: str, text: str | None) -> bool:
        try:
            self.inbox.put_nowait(InputCommand(command_id, self.scheduler.generation, text))
        except asyncio.QueueFull:
            return False
        if text is not None and self.events:
            self.events.publish(
                "chat.received",
                {"id": command_id, "from": self.owner, "origin": "client", "text": text},
            )
        return True

    async def handle(
        self, player: str, text: str, generation: int, *, turn: InputTurn | None = None
    ) -> None:
        if turn is None and not self.native_chat:
            return
        if turn is None and self.events:
            turn = InputTurn(uuid4().hex, "vanilla")
            self.events.publish(
                "chat.received",
                {"id": turn.id, "from": player, "origin": turn.origin, "text": text},
            )
        token = self._turn.set(turn)
        try:
            await self._handle(player, text, generation)
        finally:
            if turn is not None and not turn.finished and self.events:
                self.events.publish("chat.completed", {"id": turn.id, "status": "interrupted"})
            self._turn.reset(token)

    async def _handle(self, player: str, text: str, generation: int) -> None:
        owner = player == self.owner
        fast_stop = owner and bool(STOP.match(text.strip()))
        concurrent_chat = (self.active_plan is not None or self.paused_task is not None) and bool(
            QUIET_CHAT.match(text.strip())
        )
        can_command = owner and not is_hypothetical(text) and not concurrent_chat
        if owner and not fast_stop and generation != self.scheduler.generation:
            return
        if can_command:
            self._owner_request += 1
        request = self._owner_request
        try:
            if fast_stop:
                await self._handle_stop(player, text)
                return
            state = await self.game.state()
            if not state.connected:
                if (turn := self._turn.get()) is not None and turn.origin == "client":
                    await self.report("我正在等 Minecraft 连接恢复。", generation=generation)
                return
            if state.username == player:
                return
            if self.on_chat:
                self.on_chat(player, text)
            if generation != self.scheduler.generation or (
                can_command and request != self._owner_request
            ):
                return
            memory_reply = self._try_memory_command(player, text, owner, state)
            if memory_reply is not None:
                await self._send_reply(
                    player, text, memory_reply, state.username, expected_generation=generation
                )
                return
            if can_command and (self.active_plan is not None or self.survival.eating):
                self.survival.clear_suspended()
                preempted = await self.scheduler.preempt()
                generation = preempted.data["stop_generation"]
                if generation != self.scheduler.generation or request != self._owner_request:
                    return
            if can_command:
                self.paused_task = None
            completed = await self._react_plan(player, text, can_command, generation)
            if completed.final_reply:
                await self._send_reply(
                    player,
                    text,
                    task_reply(completed, self.data),
                    state.username,
                    expected_generation=completed.reply_generation,
                )
        except (ModelError, GameError) as exc:
            if self.on_error:
                self.on_error(str(exc))
            await self.report("我刚才没能确认这件事，可以再试一次。", generation=generation)

    async def _handle_stop(self, player: str, text: str) -> None:
        prior_plan = self.active_plan
        phase = prior_plan.phase if prior_plan is not None else None
        scheduler_skill = (
            prior_plan is not None
            and prior_plan.active_skill_cancellation == "scheduler"
            and prior_plan.active_skill_name != "stop"
        )
        if self.on_chat:
            self.on_chat(player, text)
        # Invalidate before any state lookup can allow an earlier queued chat to run.
        result = await self.pause_task()
        reply = result.message
        if result.status == "succeeded":
            if phase == "planning":
                reply = "已取消当前任务规划。"
            elif phase == "executing" and scheduler_skill:
                reply = "已取消当前任务。"
        try:
            bot_username = (await self.game.state()).username
        except GameError:
            bot_username = None
        await self._send_reply(
            player,
            text,
            reply,
            bot_username,
            expected_generation=result.data["stop_generation"],
        )

    async def pause_task(self) -> SkillResult:
        self.paused_task = (
            self.survival.capture(self) or self.survival.suspended or self.paused_task
        )
        self.active_plan = None
        self.survival.clear_suspended()
        return await self.scheduler.stop(reason="player_stop")

    async def resume_paused(self, generation: int) -> bool:
        pending = self.paused_task
        if (
            pending is None
            or self.active_plan is not None
            or not self.scheduler.is_current(generation)
        ):
            return False
        state = await self.game.state()
        if (
            not state.connected
            or self.paused_task is not pending
            or not self.scheduler.is_current(generation)
            or any(entity.threat and entity.distance <= 6 for entity in state.entities)
        ):
            return False
        if pending.plan is not None:
            previous_world = pending.plan.space.scope
            current_world = (state.game_session, state.dimension)
            if pending.plan.navigation_target is not None and previous_world != current_world:
                return False
            pending.plan.space.observe(state)
        self.paused_task = None
        await self.survival.resume(self, pending, generation)
        return True

    async def _send_reply(
        self,
        player: str,
        text: str,
        reply: str,
        bot_username: str | None,
        *,
        expected_generation: int | None = None,
    ) -> bool:
        reply = readable(reply, self.data)
        if not await self._deliver_reply(reply, expected_generation):
            return False
        if self.on_chat and bot_username is not None:
            self.on_chat(bot_username, reply)
        try:
            self.memory.remember(player, text, reply)
        except OSError:
            LOGGER.warning("无法保存本地对话记忆")
        return True

    def _try_memory_command(self, player: str, text: str, owner: bool, state: State) -> str | None:
        """Handle explicit Chinese landmark save/query and owner title preferences."""
        if not owner:
            return None
        stripped = text.strip()
        save_match = re.match(
            r"^(?:记住|记下|保存)(?:这里|这个位置|当前位置)?(?:是|为|叫|作)?\s*"
            r"([A-Za-z0-9_\u4e00-\u9fff]{1,16})[。！! ]*$",
            stripped,
        )
        if save_match and hasattr(self.memory, "remember_place"):
            if not state.position:
                return "当前尚未获得坐标，暂时无法记录位置。"
            place_name = save_match.group(1)
            rec = self.memory.remember_place(place_name, state.position)
            return f"已记住「{place_name}」坐标：X {rec['x']} Y {rec['y']} Z {rec['z']}。"

        recall_match = re.match(
            r"^([A-Za-z0-9_\u4e00-\u9fff]{1,16})(?:在哪里|在哪|的坐标|位置)[？?！!。 ]*$",
            stripped,
        )
        if recall_match and hasattr(self.memory, "recall_place"):
            place_name = recall_match.group(1)
            rec = self.memory.recall_place(place_name)
            if rec:
                return f"「{place_name}」记录在 X {rec['x']} Y {rec['y']} Z {rec['z']}。"

        title_match = re.match(
            r"^(?:以后|请)?叫我\s*([A-Za-z0-9_\u4e00-\u9fff]{1,12})[。！! ]*$",
            stripped,
        )
        if title_match and hasattr(self.memory, "set_preference"):
            title = title_match.group(1)
            self.memory.set_preference(player, "owner_title", title)
            return f"好的，以后我就叫你{title}。"

        return None

    async def _react_plan(self, player: str, text: str, owner: bool, generation: int) -> TaskPlan:
        plan = self.runner.create_plan(
            goal=text,
            player=player,
            owner=owner,
            generation=generation,
            max_steps=self.max_steps,
        )
        return await self._run_task_plan(plan)

    async def react(self, player: str, text: str, owner: bool, generation: int) -> str:
        return (await self._react_plan(player, text, owner, generation)).final_reply

    async def resume_plan(self, plan: TaskPlan, generation: int) -> str:
        """Resume a suspended TaskPlan under a fresh scheduler generation."""
        return (await self._resume_task_plan(plan, generation)).final_reply

    async def _resume_task_plan(self, plan: TaskPlan, generation: int) -> TaskPlan:
        resumed = replace(
            plan,
            plan_id=0,
            event_started=False,
            generation=generation,
            steps=list(plan.steps),
            seen_fingerprints=set(plan.seen_fingerprints),
            termination=None,
            final_reply="",
            stop_reason=None,
            last_critique="已从短暂生存动作恢复，请继续检查当前状态并完成剩余步骤。",
        )
        return await self._run_task_plan(resumed)

    async def _run_task_plan(self, plan: TaskPlan) -> TaskPlan:
        if plan.plan_id == 0:
            plan.plan_id = self._next_plan_id()
        if plan.owner and plan.plan_id > self._latest_owner_plan_id:
            self._latest_owner_plan_id = plan.plan_id

        def _on_start(active: TaskPlan) -> None:
            if (
                active.owner
                and active.generation == self.scheduler.generation
                and active.plan_id >= self._latest_owner_plan_id
            ):
                self.active_plan = active

        def _on_finish(finished: TaskPlan) -> None:
            if self.active_plan is finished:
                self.active_plan = None
            self.plan_history.append(finished)
            if finished.event_started and self.events:
                outcome = finished.termination
                finished_event = {
                    "completed": "task.completed",
                    "continuous_started": "task.progress",
                    "cancelled": "task.paused" if self.paused_task else "task.cancelled",
                }.get(outcome, "task.failed")
                self.events.publish(
                    finished_event,
                    {
                        "id": finished.goal_id,
                        "run": finished.plan_id,
                        "status": outcome,
                        "steps": len(finished.steps),
                        "model_calls": finished.model_calls,
                        "recoveries": finished.replan_count,
                        "prompt_tokens": finished.prompt_tokens,
                        "completion_tokens": finished.completion_tokens,
                    },
                )
            if finished.owner and finished.plan_id == self._latest_owner_plan_id:
                self.last_plan = finished

        mem_ctx = (
            self.memory.snapshot_for(plan.player, plan.goal)
            if hasattr(self.memory, "snapshot_for")
            else self.memory.context(plan.player)
        )
        completed = await self.runner.run_plan(
            plan,
            memory_context=mem_ctx,
            persona_prompt=self._persona_prompt(plan.player),
            on_start=_on_start,
            on_finish=_on_finish,
        )
        if completed.owner and completed.steps and hasattr(self.memory, "record_task"):
            try:
                self.memory.record_task(
                    completed.goal,
                    completed.termination or "failed",
                    completed.final_reply,
                )
                if (
                    completed.termination in {"blocked", "stalled", "failed"}
                    and completed.last_critique
                    and hasattr(self.memory, "record_failure_lesson")
                ):
                    self.memory.record_failure_lesson(completed.goal, completed.last_critique)
            except OSError:
                LOGGER.warning("无法写入任务摘要记忆")
        return completed

    async def _send_chat(self, message: str, generation: int | None = None) -> bool:
        expected = self.scheduler.generation if generation is None else generation
        try:
            return await self.scheduler.send_chat(message, expected)
        except (GameError, TimeoutError):
            LOGGER.warning("游戏聊天发送未获得确认")
            return False

    def _task_step(self, plan: TaskPlan, tool: str, phase: str) -> None:
        if self.events is None or not plan.owner:
            return
        if not plan.event_started:
            turn = self._turn.get()
            self.events.publish(
                "task.started",
                {
                    "id": plan.goal_id,
                    "run": plan.plan_id,
                    "goal": plan.goal,
                    "message_id": turn.id if turn else None,
                },
            )
            plan.event_started = True
        self.events.publish(
            "task.progress",
            {
                "id": plan.goal_id,
                "run": plan.plan_id,
                "skill": tool,
                "phase": phase,
                "steps": len(plan.steps),
            },
        )

    async def _deliver_reply(self, text: str, generation: int | None) -> bool:
        if not self.scheduler.is_current(generation) or not text:
            return False
        turn = self._turn.get()
        if self.events is not None:
            text = self.events.redact(text)
            message_id = turn.id if turn else uuid4().hex
            self.events.publish("chat.delta", {"id": message_id, "text": text})
            self.events.publish(
                "chat.completed", {"id": message_id, "status": "completed", "text": text}
            )
            if turn:
                turn.finished = True
        if turn and turn.origin == "client" or not self.native_chat:
            return self.events is not None
        return await self._send_chat(text, generation)

    async def report(self, message: str, *, generation: int | None = None) -> None:
        await self._deliver_reply(readable(message, self.data), generation)

    async def _handle_client(self, command: InputCommand) -> None:
        if command.text is None:
            token = self._turn.set(InputTurn(command.id, "client"))
            try:
                restored = await self.resume_paused(command.generation)
            except GameError:
                restored = False
            finally:
                self._turn.reset(token)
            if not restored and self.events:
                self.events.publish("task.resume_rejected", {"request_id": command.id})
            return
        if self.scheduler.is_current(command.generation):
            await self.handle(
                self.owner, command.text, command.generation, turn=InputTurn(command.id, "client")
            )
        elif self.events:
            self.events.publish("chat.completed", {"id": command.id, "status": "interrupted"})

    async def run(self) -> None:
        cursor = 0
        session = ""
        tasks: set[asyncio.Task] = set()
        consecutive_errors = 0
        loop = asyncio.get_running_loop()
        last_survival_at = 0.0
        try:
            while True:
                while len(tasks) < 16 and not self.inbox.empty():
                    task = asyncio.create_task(self._handle_client(self.inbox.get_nowait()))
                    tasks.add(task)
                    task.add_done_callback(lambda done: self._chat_done(tasks, done))
                try:
                    events = await self.game.events(cursor)
                except GameError:
                    consecutive_errors += 1
                    if consecutive_errors >= 5:
                        raise
                    await asyncio.sleep(1)
                    continue
                consecutive_errors = 0
                for event in events:
                    cursor = event.seq
                    if event.session != session:
                        if session:
                            await self._invalidate()
                        session = event.session
                    if event.type == "connection" and event.data["connected"] is False:
                        await self._invalidate()
                    if event.type == "chat" and self.native_chat:
                        if self._is_stop(event):
                            # Invalidate immediately at this event's position in the stream.
                            await self.handle(
                                event.data["player"], event.data["text"], self.scheduler.generation
                            )
                        elif len(tasks) < 16:
                            task = asyncio.create_task(
                                self.handle(
                                    event.data["player"],
                                    event.data["text"],
                                    self.scheduler.generation,
                                )
                            )
                            tasks.add(task)
                            task.add_done_callback(lambda done: self._chat_done(tasks, done))
                now = loop.time()
                if self.survival and now - last_survival_at >= 1.0:
                    last_survival_at = now
                    if not any(t.get_name() == "survival_tick" and not t.done() for t in tasks):
                        stask = asyncio.create_task(self.survival.tick(self), name="survival_tick")
                        tasks.add(stask)
                        stask.add_done_callback(tasks.discard)
                await asyncio.sleep(0.2)
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                _, pending = await asyncio.wait(tasks, timeout=self.scheduler.cancel_timeout)
                if pending:
                    LOGGER.warning("%d 个消息处理协程在关闭期限内未退出", len(pending))
            await self.scheduler.close()

    @staticmethod
    def _chat_done(tasks: set[asyncio.Task], task: asyncio.Task) -> None:
        tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            LOGGER.error("后台消息处理失败", exc_info=error)

    def _is_stop(self, event: Event) -> bool:
        return event.data["player"] == self.owner and bool(STOP.match(event.data["text"].strip()))

    async def _invalidate(self) -> None:
        self.paused_task = (
            self.survival.capture(self) or self.survival.suspended or self.paused_task
        )
        self.active_plan = None
        if self.survival:
            self.survival.clear_suspended()
        try:
            await self.scheduler.stop(reason="disconnect")
        except GameError:
            LOGGER.warning("连接中断，等待 Bridge 恢复")
