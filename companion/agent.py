"""Handle game chats, multi-step planning, verification, and survival hooks."""

from __future__ import annotations

import asyncio
import logging
import math
import re
import time
from collections import deque
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from .client import GameClient, GameError
from .context import ContextBuilder
from .cooperation import HelpRequest, safe_to_work
from .dialogue import (
    english_for,
    help_reply,
    item_label,
    mining_knowledge,
    progress_reply,
    readable,
    task_reply,
)
from .episode import CompletedFocus
from .events import EventJournal
from .grounding import asks_current_position, is_hypothetical
from .item_goal import plan_item_batch
from .mcdata import GameData, load_game_data
from .memory import Memory, sensitive
from .models import ModelClient, ModelError
from .planner import TaskPlan, TaskRunner, parse_goal_intent
from .reflections import candidate, listen, personal_chat, verified_event
from .registry import SkillContext, SkillRegistry
from .scheduler import TaskScheduler
from .schemas import Action, Event, SkillResult, State
from .skills.navigation import parse_absolute_navigation
from .survival import SurvivalMonitor, SuspendedTask
from .task_manager import TaskManager
from .verifier import ExecutionVerifier
from .world import block_cell

if TYPE_CHECKING:
    from .persona import PersonaConfig

LOGGER = logging.getLogger(__name__)
STOP = re.compile(
    r"^(?:(?:stop|stay here|wait here)[.! ]*$|!stop\b"
    r"|停止(?:(?:当前|现在|目前|所有|一切)?(?:跟随|动作|任务))?"
    r"|停下|别跟了|先别跟了|原地等我)(?:[，。！,.!\s]|$)",
    re.IGNORECASE,
)

QUIET_CHAT = re.compile(
    r"^(?:(?:你好|嗨|在吗|早上好|晚上好|谢谢|hi|hello|thanks)[。.!！?？ ]*$"
    r"|聊聊|想聊|现在想聊|进度怎么样|进行得怎么样|做到哪了|"
    r"你现在在哪|你现在在做什么|你觉得|为什么|怎么|"
    r"how(?:’|')?s it going|how do i |where can i |what |which )",
    re.IGNORECASE,
)
RESUME = re.compile(
    r"^(?:继续(?:吧|任务|之前的任务|刚才的任务|采矿)?|好了|给你了|拿到了|"
    r"resume|continue|ready|here you go)[。.!！ ]*$",
    re.IGNORECASE,
)
GUIDE = re.compile(r"^(?:跟我去|我?带你去|我来带路|跟我来|follow me|i.?ll lead|come with me)", re.I)
NEW_ACTION = re.compile(
    r"^(?:请|帮我)?(?:改成|换成|算了|取消|走到|前往|移动到|跟着|跟随|回来|过来|吃|"
    r"follow\b|come\b|go\b|move\b|eat\b|cancel\b|instead\b)",
    re.I,
)
WAYPOINT = re.compile(
    r"^(?:矿洞(?:在|坐标是)?|坐标(?:是)?|cave(?: is)? at|coordinates)"
    r"[：: ]*\(?\s*[xX]?\s*(-?\d{1,8})[,， ]+"
    r"[yY]?\s*(-?\d{1,8})[,， ]+[zZ]?\s*(-?\d{1,8})[) 。.!！]*$",
    re.I,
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
        auto_follow: bool = False,
        cognitive_mode: Literal["lightweight", "advanced"] = "lightweight",
        on_error: Callable[[str], None] | None = None,
    ):
        self.game = game
        self.model = model
        self.registry = registry
        self.scheduler = scheduler
        self.scheduler.on_continuous_failure = self._follow_ended
        self.memory = memory
        self.owner = owner
        self.max_steps = max_steps
        self.on_chat = on_chat
        self.on_error = on_error
        self.events = events
        self.native_chat = native_chat
        self.auto_follow = auto_follow
        self._stay_put = False
        self._background_follow = False
        self._auto_follow_cooldown_until = 0.0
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
            cognitive_mode=cognitive_mode,
            on_step=self._task_step,
        )
        self.persona = persona
        self.survival = survival if survival is not None else SurvivalMonitor()
        self.task_manager = TaskManager()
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
        self.memory.observe_scope(state.game_session, state.dimension)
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
            memory_context=self.memory.snapshot_for(player, text),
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
            **state.model_dump(
                exclude={
                    "inventory",
                    "inventory_slots",
                    "player_positions",
                    "resources",
                    "entities",
                }
            ),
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
        stripped = text.strip()
        asks_pos = asks_current_position(text)
        hypothetical = is_hypothetical(text)
        has_paused = self.paused_task is not None or self.task_manager.peek_paused() is not None
        turn_kind = self.task_manager.classify_turn(
            stripped,
            has_active_plan=self.active_plan is not None,
            has_paused=has_paused,
            has_help=self.help_needed is not None,
            has_active_action=self.scheduler.active is not None,
            asks_position=asks_pos,
            is_hypothetical_msg=hypothetical,
        )
        if (
            turn_kind == "command"
            and (self.active_plan or has_paused or self.scheduler.active)
            and QUIET_CHAT.match(stripped)
        ):
            turn_kind = "chat"
        fast_stop = owner and (bool(STOP.match(stripped)) or turn_kind == "urgent_stop")
        reading = candidate(text) if owner and not hypothetical else None
        chat_only = owner and personal_chat(text)
        if chat_only and turn_kind == "command":
            turn_kind = "chat"
        concurrent_chat = turn_kind == "chat"
        if not fast_stop and self.help_needed and NEW_ACTION.match(stripped) and owner:
            concurrent_chat = False
        can_command = owner and not hypothetical and not concurrent_chat and turn_kind != "queue"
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
            self.memory.observe_scope(state.game_session, state.dimension)
            try:
                memory_reply = self._try_memory_command(player, text, owner, state)
            except OSError:
                memory_reply = "这条记忆未能保存到磁盘，请检查本地目录的写入权限。"
            if memory_reply is not None:
                # Don't echo a deleted fact back into the conversation archive.
                await self.report(memory_reply, generation=generation)
                return
            if owner and turn_kind == "queue" and self.active_plan is not None:
                turn = self._turn.get()
                queued = self.task_manager.enqueue_followup(
                    stripped,
                    turn.id if turn else None,
                    turn.origin if turn else "vanilla",
                    generation,
                )
                reply = (
                    "好的，我先把眼前这件事处理完，紧接着就去办。"
                    if queued
                    else "待办队列已经排满，等手头忙完再告诉我吧。"
                )
                await self.report(reply, generation=generation)
                return
            if owner and has_paused and (turn_kind == "resume" or RESUME.fullmatch(stripped)):
                if not await self.resume_paused(generation):
                    help_req = self.help_needed
                    await self.report(
                        help_reply(help_req, self.data, english=english_for(text))
                        if help_req
                        else (
                            "I can't safely resume yet."
                            if english_for(text)
                            else "现在还不适合继续。"
                        ),
                        generation=generation,
                    )
                return
            if owner and self.help_needed and await self._accept_guidance(text, state, generation):
                return
            if (
                concurrent_chat
                and self.help_needed
                and text.strip().startswith(("进度怎么样", "进行得怎么样", "做到哪了"))
            ):
                await self.report(
                    help_reply(self.help_needed, self.data, english=False), generation=generation
                )
                return
            knowledge = mining_knowledge(text, self.data)
            if knowledge:
                await self._send_reply(
                    player, text, knowledge, state.username, expected_generation=generation
                )
                return

            guiding = self.paused_task and self.paused_task.guide_action_id
            switch_from_follow = (
                self.scheduler.last_continuous
                and self.scheduler.last_continuous[0] == "follow"
                and (
                    parse_goal_intent(self.data, text, player)[0] is not None
                    or parse_absolute_navigation(text) is not None
                )
            )
            if can_command and (
                self.active_plan is not None
                or self.survival.eating
                or guiding
                or switch_from_follow
            ):
                captured = self.survival.capture(self)
                if (
                    captured is not None
                    and captured.kind == "plan"
                    and captured.plan is not None
                    and (captured.plan.steps or captured.plan.target_item)
                    and not STOP.match(captured.plan.goal.strip())
                    and not asks_current_position(captured.plan.goal)
                ):
                    self.task_manager.push_paused(captured)
                elif self.paused_task is not None and self.paused_task.plan is not None:
                    self.task_manager.push_paused(self.paused_task)
                self.survival.clear_suspended()
                preempted = await self.scheduler.preempt()
                generation = preempted.data["stop_generation"]
                if generation != self.scheduler.generation or request != self._owner_request:
                    return
            if can_command:
                if self.paused_task is not None and self.paused_task.plan is not None:
                    self.task_manager.push_paused(self.paused_task)
                self.paused_task = None
            with listen(reading if self.memory.automatic else None, chat_only=chat_only):
                completed = await self._react_plan(player, text, can_command, generation)
            if completed.final_reply:
                delivered = await self._send_reply(
                    player,
                    text,
                    task_reply(completed, self.data),
                    state.username,
                    expected_generation=completed.reply_generation,
                )
                if (
                    delivered
                    and reading
                    and not completed.steps
                    and completed.termination == "completed"
                    and self.scheduler.is_current(generation)
                ):
                    try:
                        self.memory.reflect(player, reading)
                    except OSError:
                        LOGGER.warning("无法保存本地自动记忆")
            if (
                can_command
                and completed.termination
                not in {"cancelled", "waiting_for_player", "continuous_started"}
                and self.active_plan is None
                and self.paused_task is None
                and not self._stay_put
                and self.scheduler.active is None
                and self.task_manager.task_queue
            ):
                await self._drain_followup_queue(self.scheduler.generation)
        except (ModelError, GameError) as exc:
            if self.on_error:
                self.on_error(str(exc))
            reply = (
                "I couldn't confirm what happened. We can try again."
                if english_for(text)
                else "我刚才没能确认这件事，可以再试一次。"
            )
            await self.report(reply, generation=generation)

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
        if not text.strip().startswith("!") and english_for(text):
            reply = (
                "I'll wait here."
                if result.data.get("cancel_confirmed")
                else "I sent the stop request, but haven't confirmed that I've stopped."
            )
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

    async def _follow_ended(self, action: Action, generation: int) -> None:
        if action.name != "follow" or not self.scheduler.is_current(generation):
            return
        if self._background_follow:
            self._background_follow = False
            self._auto_follow_cooldown_until = time.monotonic() + 4.0
            return
        pending = self.paused_task
        guiding = pending is not None and pending.guide_action_id == action.id
        plan = pending.plan if guiding else self.last_plan
        if guiding:
            pending.guide_action_id = None
        if self.events and plan and (guiding or plan.termination == "continuous_started"):
            self.events.publish(
                "task.progress" if guiding else "task.failed",
                {
                    "id": plan.goal_id,
                    "run": plan.plan_id,
                    "skill": "follow",
                    "phase": "waiting_for_player" if guiding else action.status,
                    "steps": len(plan.steps),
                },
            )
        if action.data.get("code") == "died":
            return  # The connection event owns the respawn notice.
        if plan and english_for(plan.goal):
            message = (
                "I lost sight of you. I'll wait here."
                if action.data.get("code") == "player_lost"
                else "I couldn't keep up safely. I'll wait here."
            )
        else:
            message = (
                "我暂时看不到你，先在这里等你。"
                if action.data.get("code") == "player_lost"
                else "这段路我没能跟上，先在这里等你。"
            )
        # The scheduler monitor inherits the initiating turn. A later notice needs its own id.
        source = self._turn.get()
        token = self._turn.set(InputTurn(uuid4().hex, source.origin) if source else None)
        try:
            await self.report(message, generation=generation)
        finally:
            self._turn.reset(token)

    @property
    def help_needed(self) -> HelpRequest | None:
        pending = self.paused_task
        if pending and pending.waiting_since is not None and pending.plan:
            return pending.plan.help
        return None

    async def _accept_guidance(self, text: str, state: State, generation: int) -> bool:
        pending = self.paused_task
        if pending is None or pending.plan is None or not self.help_needed:
            return False
        if (
            self.help_needed.kind == "mine"
            and self.help_needed.target == "cobblestone"
            and re.fullmatch(
                r"(?:然后|你|自己|先|请|再)*(?:(?:合成|做|用|拿)(?:一把)?木[镐搞稿])?"
                r"(?:去)?挖(?:石头|圆石)?[。！!]*",
                text.strip(),
            )
        ):
            if not await self._resume_pending(generation, retry_quarry=True):
                await self.report("现在还不能安全继续采石。", generation=generation)
            return True
        match = WAYPOINT.fullmatch(text.strip())
        if self.help_needed.kind not in {"mine", "route", "player"} and not (
            self.help_needed.seeking_trees and match
        ):
            return False
        english = english_for(text)
        if match:
            point = tuple(map(int, match.groups()))
            current = block_cell(state.position)
            if current is None or math.dist(point, current) > 32:
                await self.report(
                    "That's outside my local range. Can you guide me there?"
                    if english
                    else "那儿有点远。你能带我走一段吗？",
                    generation=generation,
                )
                return True
            if (
                not await self.resume_paused(generation, guidance=point)
                and self.paused_task is pending
            ):
                await self.report(
                    "I can't head there safely right now. I'll wait here."
                    if english
                    else "我现在还不能安全过去，先在这里等一下。",
                    generation=generation,
                )
            return True
        if not GUIDE.match(text.strip()):
            return False
        if pending.guide_action_id and self.scheduler.active:
            await self.report("I'm with you." if english else "我跟着呢。", generation=generation)
            return True
        if self.scheduler.active is not None or not safe_to_work(state):
            await self.report(
                "I need to wait somewhere safe first." if english else "我先在安全的地方等一下。",
                generation=generation,
            )
            return True
        if self.owner not in state.players or "follow" not in self.registry.skills:
            await self.report(
                "Come into view and I'll follow you."
                if english
                else "你走到我能看见的地方，我就跟上。",
                generation=generation,
            )
            return True
        ctx = SkillContext(self.game, self.scheduler, self.owner, True, generation)
        result = await self.registry.run("follow", {"player": self.owner}, ctx)
        if (
            result.status == "running"
            and self.paused_task is pending
            and self.scheduler.is_current(generation)
            and self.scheduler.active
        ):
            self._stay_put = False
            self._background_follow = False
            pending.guide_action_id = self.scheduler.active[0]
            pending.plan.guided_by = self.owner
            await self.report(
                "I'll follow you and keep an eye out." if english else "我跟着你，路上会留意矿石。",
                generation=generation,
            )
        elif self.paused_task is pending and self.scheduler.is_current(generation):
            await self.report(
                "I haven't managed to follow you yet." if english else "我还没能跟上你。",
                generation=generation,
            )
        return True

    async def pause_task(self) -> SkillResult:
        self._stay_put = True
        self.task_manager.clear_queue()
        self._background_follow = False
        if self.help_needed and self.paused_task:
            self.paused_task = replace(self.paused_task, waiting_since=None, guide_action_id=None)
        else:
            self.paused_task = (
                self.survival.capture(self) or self.survival.suspended or self.paused_task
            )
        if self.paused_task:
            self.paused_task.resume_when_safe = False
            self.task_manager.push_paused(self.paused_task)
        self.active_plan = None
        self.survival.clear_suspended()
        return await self.scheduler.stop(reason="player_stop")

    def _goal_supplied(self, pending: SuspendedTask, state: State) -> bool:
        plan = pending.plan
        if plan is None or not plan.target_item or not plan.help:
            return False
        if plan.help.kind not in {"mine", "tool", "materials"}:
            return False
        held = self.data.normalize_inventory(state.inventory)
        if plan.help.kind == "mine" and plan.help.minimum_count and plan.help.target:
            if held.get(plan.help.target, 0) >= plan.help.minimum_count:
                return True
        if all(held.get(item, 0) >= count for item, count in plan.outstanding()):
            return True
        # An owner may supply intermediates or a different valid material. Only
        # wake on new stock that eliminates ALL gathering and travel requirements.
        episode = plan.episode
        if (
            plan.help.kind != "materials"
            or not plan.owner
            or not plan.deterministic_started
            or plan.deliver_to
            or plan.return_to_player
            or plan.space.shaft_entry
            or not state.game_session
            or (state.game_session, state.dimension) != plan.space.scope
            or not state.connected
            or not safe_to_work(state)
            or episode.last_stock is None
            or not any(n > episode.last_stock.get(k, 0) for k, n in held.items())
        ):
            return False
        if held != episode.checked_stock:
            proof = plan_item_batch(self.data, plan.outstanding(), held, [])
            episode.checked_stock = held
            episode.craft_ready = (
                not proof.missing_raw
                and 0 < len(proof.steps) <= plan.max_steps - len(plan.steps)
                and all(step.action == "craft" for step in proof.steps)
            )
        return episode.craft_ready

    async def resume_paused(
        self, generation: int, *, guidance: tuple[int, int, int] | None = None
    ) -> bool:
        return await self._resume_pending(generation, guidance=guidance)

    async def _resume_pending(
        self,
        generation: int,
        *,
        guidance: tuple[int, int, int] | None = None,
        retry_quarry: bool = False,
    ) -> bool:
        if self.active_plan is not None or not self.scheduler.is_current(generation):
            return False
        pending = self.paused_task
        if pending is None:
            pending = self.task_manager.pop_paused()
            self.paused_task = pending
        if pending is None:
            return False
        state = await self.game.state()
        if (
            not state.connected
            or self.paused_task is not pending
            or not self.scheduler.is_current(generation)
            or not safe_to_work(state)
        ):
            return False
        request = self.help_needed
        if pending.plan and pending.plan.space.scope != (state.game_session, state.dimension):
            if pending.plan.navigation_target is not None or guidance:
                return False
            # Only an explicit resume can revalidate an item goal after reconnect.
            pending.plan.guided_by = None
        if (
            request
            and not retry_quarry
            and guidance is None
            and not request.can_resume(state, self.owner)
            and not self._goal_supplied(pending, state)
        ):
            if request.kind != "route" or not pending.guide_action_id:
                return False
        if self.scheduler.active:
            preemptable = (
                self.scheduler.active[0] == pending.guide_action_id
                or self._background_follow
                or (
                    self.scheduler.last_continuous is not None
                    and self.scheduler.last_continuous[0] == "follow"
                )
            )
            if not preemptable:
                return False
            stopped = await self.scheduler.preempt()
            generation = stopped.data["stop_generation"]
            if (
                not stopped.data["cancel_confirmed"]
                or self.paused_task is not pending
                or not self.scheduler.is_current(generation)
            ):
                return False
        if pending.plan is not None:
            if pending.waiting_since is not None:
                pending.plan.deadline += max(0, time.monotonic() - pending.waiting_since)
            pending.plan.space.observe(state)
            pending.plan.guidance = guidance
            if pending.plan.guided_by or guidance:
                pending.plan.return_to_player = True
            if retry_quarry:
                # An explicit retry permits new surface probes, not extra excavation sites.
                pending.plan.space.searches.pop(("stone", "relocate"), None)
                pending.plan.space.last_discovery = None
            if guidance:
                pending.plan.space.searches.clear()
                pending.plan.space.last_discovery = None
        self._stay_put = False
        self._background_follow = False
        if pending.kind == "continuous" and pending in self.task_manager.paused_stack:
            self.task_manager.paused_stack.remove(pending)
        if pending.plan is not None:
            for queued_paused in list(self.task_manager.paused_stack):
                if queued_paused.plan and queued_paused.plan.goal_id == pending.plan.goal_id:
                    self.task_manager.paused_stack.remove(queued_paused)
                    break
        self.paused_task = None
        source = self._turn.get()
        if pending.client_only and source is None:
            token = self._turn.set(InputTurn(uuid4().hex, "client"))
            try:
                await self.survival.resume(self, pending, generation)
            finally:
                self._turn.reset(token)
        else:
            await self.survival.resume(self, pending, generation)
        return True

    async def _background_tick(self) -> None:
        if self.survival.eating:
            return
        pending = self.paused_task
        if pending and pending.resume_when_safe:
            generation = self.scheduler.generation
            state = await self.game.state()
            if (
                self.paused_task is pending
                and self.scheduler.stop_epoch == pending.stop_epoch
                and self.survival.ready_to_resume(pending, state)
            ):
                await self.resume_paused(generation)
            return
        request = self.help_needed
        if pending is None or pending.plan is None or request is None:
            return
        generation = self.scheduler.generation
        state = await self.game.state()
        if (
            self.paused_task is not pending
            or not self.scheduler.is_current(generation)
            or self.scheduler.stop_epoch != pending.stop_epoch
            or not state.connected
            or pending.plan.space.scope != (state.game_session, state.dimension)
        ):
            return
        supplied = self._goal_supplied(pending, state)
        if not supplied and request.kind in {"mine", "route", "player"}:
            start = pending.plan.space.last_cell
            current = block_cell(state.position)
            if (
                request.kind == "mine"
                and not pending.guide_action_id
                and self.events
                and self.persona
                and self.persona.proactive_alerts
                and not pending.plan.episode.sighting_announced
                and self.active_plan is None
                and state.game_session
                and current
                and safe_to_work(state)
            ):
                for resource in state.resources:
                    point = block_cell(resource.position)
                    if (
                        resource.name in request.options
                        and point
                        and math.dist(current, point) <= 12
                    ):
                        pending.plan.episode.sighting_announced = True
                        en = english_for(pending.plan.goal)
                        label = item_label(resource.name, self.data, english=en)
                        message = (
                            f"I can see {label} nearby. Say ‘resume’ when you're ready."
                            if en
                            else f"我看到附近有{label}了。准备好就说「继续」，我再去试试。"
                        )
                        # The local panel only. A sighting does not authorize movement.
                        self.events.publish(
                            "chat.completed",
                            {"id": uuid4().hex, "status": "completed", "text": message},
                        )
                        break
            if (
                request.kind != "mine"
                or not pending.guide_action_id
                or not self.scheduler.active
                or self.scheduler.active[0] != pending.guide_action_id
                or start is None
                or current is None
                or math.dist(start, current) < 3
            ):
                return
        if supplied or request.can_resume(state, self.owner):
            await self.resume_paused(generation)

    async def _send_reply(
        self,
        player: str,
        text: str,
        reply: str,
        bot_username: str | None,
        *,
        expected_generation: int | None = None,
    ) -> bool:
        reply = readable(reply, self.data, english=english_for(text))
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
        """Answer explicit notebook operations locally, without issuing any game action."""
        if not owner:
            return None
        memory = self.memory
        line = text.strip().rstrip("。！!？? ")
        prefs = memory.get_preferences(player)
        notes = memory.notes.get(player, {})
        if line in {"关闭自动记忆", "开启自动记忆"}:
            memory.enable_automatic(line.startswith("开启"))
            if memory.automatic:
                return "已开启自动记忆。"
            return "已暂停学习和使用自动印象。手动笔记、对话历史和任务记录仍保留。"
        if line in {"清空自动记忆", "忘记自动记忆"}:
            memory.forget_impressions(player)
            return "已清除个人和当前存档的自动印象。手动笔记和原始记录仍保留。"
        impressions = memory.impressions(player)
        habits = [
            r
            for r in impressions
            if r.kind == "习惯" or (r.kind in {"委托", "同行"} and r.times >= 3)
        ]
        moments = [r for r in impressions if r.kind in {"共同往事", "委托", "同行"}]
        if line in {"查看自动记忆", "你对我有什么印象"}:
            if not memory.automatic:
                return "自动记忆已暂停。可以说「开启自动记忆」。"
            if impressions:
                return "。".join(r.summary() for r in impressions[-4:])[:210] + "。"
            return "我们还在慢慢熟悉，我会留意你平时的喜好和习惯。"
        if re.fullmatch(r"(?:你还?记得)?我(?:平时|一般)?有(?:哪些|什么)(?:游戏)?习惯(?:吗)?", line):
            if habits:
                return "。".join(r.summary() for r in habits[-3:])[:210] + "。"
            return "我还没发现稳定的习惯，偶尔做一次的事我不会当成习惯。"
        if line in {"我们一起经历过什么", "我们有哪些回忆", "你还记得我们的经历吗"}:
            if moments:
                return "。".join(r.summary() for r in moments[-3:])[:210] + "。"
            return "这个世界里还没有留下共同经历。"

        if line in {"你记得什么", "你还记得什么", "查看记忆", "我的记忆"}:
            items = []
            if title := prefs.get("owner_title"):
                items.append("称呼是" + title)
            if value := prefs.get("favorite"):
                items.append("你喜欢" + value)
            if places := memory.list_places():
                items.append("地点有" + "、".join(list(places)[-4:]))
            if notes:
                items.append("笔记有" + "、".join(list(notes)[-4:]))
            if impressions:
                items.append(impressions[-1].summary())
            if items:
                return "我记得" + "，".join(items)[:188] + "。"
            return "还没记下你的偏好或这里的地点。可以说「记住这里是基地」。"

        if line in {"我叫什么", "你平时叫我什么", "你还记得我叫什么吗"}:
            if title := prefs.get("owner_title"):
                return f"你让我叫你{title}。"
            return f"游戏里你叫{player}，还没告诉我别的称呼。"
        if re.fullmatch(r"(?:你还?记得)?我(?:最)?喜欢什么(?:吗)?", line):
            likes = [r.summary() for r in impressions if r.kind == "偏好"]
            if favorite := prefs.get("favorite"):
                likes.append(f"你告诉过我，你喜欢{favorite}")
            if likes:
                return "。".join(likes[-3:])[:210] + "。"
            return "我还不太确定你喜欢什么，等我们多聊聊吧。"
        if line in {"我不喜欢什么", "我讨厌什么"}:
            dislikes = [r.summary() for r in impressions if r.kind == "不喜欢"]
            return "。".join(dislikes[-3:])[:210] + "。" if dislikes else "我还不太确定。"
        if match := re.fullmatch(r"(?:请)?忘(?:记|掉)(地点|笔记)?[ 「]*(.{1,32}?)[」 ]*", line):
            category, key = match.groups()
            pref = {"称呼": "owner_title", "喜好": "favorite", "偏好": "favorite"}.get(key)
            if not category and pref:
                deleted = memory.forget(player, pref, "preference")
                if pref == "favorite":
                    deleted = memory.forget_impressions(player, tastes=True) or deleted
            else:
                if not category and key in notes and key in memory.list_places():
                    return f"有同名记录，请说「忘记地点{key}」或「忘记笔记{key}」。"
                is_note = category == "笔记" or (not category and key in notes)
                deleted = memory.forget(player, key, "note" if is_note else "place")
                if not deleted and not category:
                    deleted = memory.forget_impressions(player, key)
            if deleted:
                return f"我已忘记「{key}」。"
            return f"没有找到「{key}」这条记忆。"

        if re.fullmatch(r"(?:你还?记得)?(?:我们|你)?上次(?:我们|你)?(?:做|干)了什么(?:吗)?", line):
            rows = memory.task_summaries
            if not rows:
                return "我还没有这个世界的任务记录。"
            last = rows[-1]
            status = {
                "completed": "当时完成了",
                "waiting_for_player": "当时停下来等你帮忙",
                "cancelled": "当时被取消了",
                "continuous_started": "当时开始了",
            }.get(last["status"], "当时没能完成")
            return f"上次的任务是「{last['goal'][:64]}」，{status}。"

        if match := re.fullmatch(r"(?:以后|请)?叫我\s*([\w]{1,12})", line):
            memory.set_preference(player, "owner_title", match[1])
            return f"好的，以后我就叫你{match[1]}。"

        if match := re.fullmatch(r"(?:请)?(?:记住|记下|保存)[：:，, ]*(.+)", line):
            body = match[1]
            if sensitive(body):
                return "这看起来包含敏感信息，我不会把它存为记忆。"
            scope = "" if memory.path else "仅本次连接有效。"
            if favorite := re.fullmatch(r"我(?:最)?喜欢(.{1,64})", body):
                memory.set_preference(player, "favorite", favorite[1])
                return f"记住了，你喜欢{favorite[1]}。"
            note = re.fullmatch(r"(?:笔记)?([\w]{1,24})[：:]\s*(.{1,96})", body)
            if note is None:
                note = re.fullmatch(r"我的([\w]{1,20}?)(?:叫|是)(.{1,96})", body)
            if note:
                memory.set_note(player, note[1], note[2])
                return f"记住了，「{note[1]}」是{note[2]}。{scope}"
            place = re.fullmatch(
                r"(?:这里|这个位置|当前位置)?(?:是|为|叫|作)?\s*([\w]{1,16})", body
            )
            if place and not body.startswith("我"):
                player_pos = state.player_positions.get(player)
                position = player_pos or state.position
                if not position:
                    return "当前尚未获得坐标，暂时无法记录位置。"
                if not player_pos and state.game_session:
                    return "我还看不到你的位置。请靠近我，在同一维度再说一次。"
                try:
                    rec = memory.remember_place(place[1], position)
                except ValueError:
                    return "还没拿到完整坐标，请站稳后再试一次。"
                return (
                    f"已记住「{place[1]}」的位置，X {rec['x']} Y {rec['y']} Z {rec['z']}。{scope}"
                )
            return "地点可以说「记住这里是基地」，笔记可以说「记住 猫的名字：白桃」。"

        place_key = re.fullmatch(
            r"(?:你还?记得)?([\w]{1,16}?)(?:在哪里|在哪|的坐标|位置)(?:吗)?", line
        )
        lookup_place = re.fullmatch(r"查看地点\s*([\w]{1,16})", line)
        if lookup_place or place_key:
            name = (lookup_place or place_key)[1]
            if name in memory.landmark_names_elsewhere():
                return "这个维度没有同名地点，我不会套用其他维度的坐标。"
            places = memory.list_places()
            if not lookup_place and name not in places:
                matches = [key for key in places if key in name]
                if len(matches) == 1:
                    name = matches[0]
            if rec := places.get(name):
                return f"「{name}」记在 X {rec['x']} Y {rec['y']} Z {rec['z']}。"
            if lookup_place:
                return f"这个维度没有记下「{name}」的位置。"
        note_key = re.fullmatch(
            r"(?:你还?记得)?(?:我的)?([\w]{1,24}?)(?:叫什么|是什么)(?:吗)?", line
        )
        lookup = re.fullmatch(r"(?:查看笔记|回忆)\s*([\w]{1,24})", line)
        if lookup or note_key:
            key = (lookup or note_key)[1]
            if key in notes:
                return f"你告诉过我，「{key}」是{notes[key]}。"
            if lookup:
                return f"这个世界没有「{key}」这条笔记。"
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
            plan.checkpoint(),
            plan_id=0,
            event_started=False,
            generation=generation,
            termination=None,
            final_reply="",
            stop_reason=None,
            help=None,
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
            if (
                finished.termination == "waiting_for_player"
                and finished.help
                and finished.owner
                and self.scheduler.is_current(finished.generation)
                and finished.plan_id == self._latest_owner_plan_id
            ):
                self.paused_task = SuspendedTask(
                    kind="plan",
                    stop_epoch=self.scheduler.stop_epoch,
                    plan=finished,
                    waiting_since=time.monotonic(),
                    client_only=bool((source := self._turn.get()) and source.origin == "client"),
                )
                self.task_manager.push_paused(self.paused_task)
                if self.events:
                    self._start_task_event(finished)
                    self.events.publish(
                        "task.help_requested",
                        {
                            "id": finished.goal_id,
                            "run": finished.plan_id,
                            "goal": finished.goal,
                            "help": finished.help.public(),
                            "text": help_reply(
                                finished.help, self.data, english=english_for(finished.goal)
                            ),
                        },
                    )
            if finished.event_started and self.events:
                outcome = finished.termination
                finished_event = {
                    "completed": "task.completed",
                    "waiting_for_player": "task.paused",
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
                        **({"received": finished.receipt_confirmed} if finished.delivered else {}),
                    },
                )
            if finished.owner and finished.plan_id == self._latest_owner_plan_id:
                self.last_plan = finished
                index = self.runner.runtime.world
                if (
                    self.scheduler.is_current(finished.generation)
                    and finished.space.scope == index.scope
                    and index.scope[0]
                ):
                    if (
                        finished.termination == "completed"
                        and finished.target_verified
                        and finished.verified_stock
                        and not finished.delivered
                    ):
                        index.focus = CompletedFocus(
                            finished.player, tuple(name for name, _ in finished.outstanding())
                        )
                    elif finished.target_item or any(
                        step.tool not in {"get_state", "scan_surroundings"}
                        for step in finished.steps
                    ):
                        index.focus = None
            if finished.owner:
                ran_stop = finished.stop_reason == "player_stop" or any(
                    step.tool == "stop" and step.status == "succeeded" for step in finished.steps
                )
                ran_work = any(step.tool not in {"stop", "get_state"} for step in finished.steps)
                if ran_stop:
                    self._stay_put = True
                    self._background_follow = False
                elif ran_work:
                    self._stay_put = False
                    if finished.termination == "continuous_started":
                        self._background_follow = False
                    elif finished.termination != "waiting_for_player":
                        self._auto_follow_cooldown_until = time.monotonic() + 2.0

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
                if self.scheduler.is_current(completed.generation) and self.memory.automatic:
                    if event := verified_event(completed, self.data):
                        self.memory.learn(completed.player, event)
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

    def _start_task_event(self, plan: TaskPlan) -> None:
        if self.events is None or plan.event_started:
            return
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

    def _task_step(self, plan: TaskPlan, tool: str, phase: str) -> None:
        if plan.owner and tool not in {"stop", "get_state"}:
            self._stay_put = False
            self._background_follow = False
        if self.events is None or not plan.owner:
            return
        self._start_task_event(plan)
        event = {
            "id": plan.goal_id,
            "run": plan.plan_id,
            "skill": tool,
            "phase": phase,
            "steps": len(plan.steps),
        }
        if phase == "executing":
            line = progress_reply(tool, english=english_for(plan.goal))
            if line:
                event["text"] = line
        self.events.publish("task.progress", event)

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
        await self._deliver_reply(
            readable(message, self.data, english=english_for(message)), generation
        )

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
        last_auto_follow_at = 0.0
        awaiting_respawn = False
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
                        awaiting_respawn = False
                    if event.type == "connection":
                        if event.data["connected"] is False:
                            awaiting_respawn = event.data.get("reason") == "death"
                            await self._invalidate(death=awaiting_respawn)
                        elif awaiting_respawn:
                            awaiting_respawn = False
                            await self.report(
                                "我已经重生了，先停在这里等你。",
                                generation=self.scheduler.generation,
                            )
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
                        stask.add_done_callback(lambda done: self._chat_done(tasks, done))
                    # A resumed production goal can outlive several safety checks.
                    automatic = self.help_needed or (
                        self.paused_task and self.paused_task.resume_when_safe
                    )
                    if automatic and not any(
                        t.get_name() == "help_tick" and not t.done() for t in tasks
                    ):
                        recovery = asyncio.create_task(self._background_tick(), name="help_tick")
                        tasks.add(recovery)
                        recovery.add_done_callback(lambda done: self._chat_done(tasks, done))
                if self.auto_follow and not awaiting_respawn and now - last_auto_follow_at >= 1.5:
                    last_auto_follow_at = now
                    if not any(t.get_name() == "auto_follow_tick" and not t.done() for t in tasks):
                        ftask = asyncio.create_task(
                            self._auto_follow_tick(), name="auto_follow_tick"
                        )
                        tasks.add(ftask)
                        ftask.add_done_callback(lambda done: self._chat_done(tasks, done))
                if (
                    self.task_manager.task_queue
                    and self.active_plan is None
                    and self.paused_task is None
                    and not self._stay_put
                    and (self.scheduler.active is None or self._background_follow)
                    and not any(t.get_name() == "followup_task" and not t.done() for t in tasks)
                ):
                    if self._background_follow and self.scheduler.active is not None:
                        await self.scheduler.preempt()
                    ft = asyncio.create_task(
                        self._drain_followup_queue(self.scheduler.generation),
                        name="followup_task",
                    )
                    tasks.add(ft)
                    ft.add_done_callback(lambda done: self._chat_done(tasks, done))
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

    async def _auto_follow_tick(self) -> None:
        if (
            not self.auto_follow
            or self._stay_put
            or self.active_plan is not None
            or self.paused_task is not None
            or self.scheduler.active is not None
            or (self.survival and self.survival.eating)
            or not self.inbox.empty()
            or time.monotonic() < self._auto_follow_cooldown_until
            or "follow" not in self.registry.skills
        ):
            return
        generation = self.scheduler.generation
        try:
            state = await self.game.state()
        except GameError:
            return
        if (
            not state.connected
            or self.owner not in state.players
            or self._stay_put
            or self.active_plan is not None
            or self.paused_task is not None
            or self.scheduler.active is not None
            or (self.survival and self.survival.eating)
            or not self.inbox.empty()
            or not self.scheduler.is_current(generation)
        ):
            return
        result = await self.scheduler.start(
            "follow",
            {"player": self.owner},
            1800,
            generation,
            continuous=True,
        )
        if result.status == "running":
            self._background_follow = True
        else:
            self._auto_follow_cooldown_until = time.monotonic() + 4.0

    async def _drain_followup_queue(self, generation: int) -> None:
        while self.task_manager.task_queue:
            if (
                not self.scheduler.is_current(generation)
                or self.active_plan is not None
                or self.paused_task is not None
                or self._stay_put
                or (self.scheduler.active is not None and not self._background_follow)
            ):
                return
            queued = self.task_manager.pop_followup()
            if queued is None:
                return
            origin: Literal["vanilla", "client"] = (
                "client" if queued.origin == "client" else "vanilla"
            )
            turn = InputTurn(queued.command_id or uuid4().hex, origin)
            token = self._turn.set(turn)
            try:
                completed = await self._react_plan(self.owner, queued.goal, True, generation)
                if completed.final_reply:
                    state = await self.game.state()
                    await self._send_reply(
                        self.owner,
                        queued.goal,
                        task_reply(completed, self.data),
                        state.username,
                        expected_generation=completed.reply_generation,
                    )
                if completed.termination in {
                    "cancelled",
                    "waiting_for_player",
                    "continuous_started",
                }:
                    return
                generation = self.scheduler.generation
            finally:
                if not turn.finished and self.events:
                    self.events.publish("chat.completed", {"id": turn.id, "status": "interrupted"})
                self._turn.reset(token)

    async def _invalidate(self, *, death: bool = False) -> None:
        self._background_follow = False
        self.runner.runtime.world.clear()
        self.task_manager.clear_queue()
        if death:
            self.paused_task = None
            self.task_manager.clear_paused()
            self._stay_put = False
            self._auto_follow_cooldown_until = time.monotonic() + 2.0
        elif self.help_needed and self.paused_task:
            self.paused_task.guide_action_id = None
        else:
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
