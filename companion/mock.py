"""Deterministic game and model substitutes for development without Minecraft."""

import asyncio
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Literal
from uuid import uuid4

from .client import GameError
from .schemas import ACTIVE, Action, ActionStatus, Decision, Event, State


class MockBridge:
    def __init__(self, *, navigation_delay: float = 0.02):
        self.navigation_delay = navigation_delay
        self.pending: dict[str, asyncio.TimerHandle] = {}
        self.snapshot = State(
            connected=True,
            username="MineCompanion",
            version="mock",
            position={"x": 2.0, "y": 64.0, "z": 3.0},
            health=20,
            food=20,
            players=["Steve"],
        )
        self.history: list[Event] = []
        self.session = uuid4().hex
        self.replies: list[str] = []
        self.actions: dict[str, Action] = {}

    def emit(self, kind: Literal["chat", "action", "connection"], **data) -> None:
        self.history.append(
            Event(seq=len(self.history) + 1, session=self.session, type=kind, data=data)
        )

    async def state(self) -> State:
        return self.snapshot.model_copy(deep=True)

    async def events(self, after: int) -> list[Event]:
        return self.history[after:]

    async def chat(self, text: str) -> None:
        if not self.snapshot.connected:
            raise GameError("机器人尚未连接")
        self.replies.append(text)

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        if action_id in self.actions:
            return self.actions[action_id]
        if not self.snapshot.connected:
            raise GameError("机器人尚未连接")
        if self.snapshot.action:
            return Action(id=action_id, name=name, status="failed", reason="动作冲突。")
        if name not in {"follow", "navigate_to"}:
            raise GameError("未知动作")
        if name == "follow" and arguments["player"] not in self.snapshot.players:
            action = Action(id=action_id, name=name, status="failed", reason="找不到指定玩家。")
        else:
            action = Action(id=action_id, name=name, status="running")
            self.snapshot.action = action
        self.actions[action_id] = action
        self.emit("action", **action.model_dump())
        if action.status in ACTIVE:
            completes = name == "navigate_to" and self.navigation_delay < timeout
            delay = self.navigation_delay if completes else timeout
            self.pending[action_id] = asyncio.get_running_loop().call_later(
                delay,
                self.finish,
                action_id,
                "succeeded" if completes else "timed_out",
                {"position": {axis: float(arguments[axis]) for axis in "xyz"}} if completes else {},
            )
        return action

    async def action(self, action_id: str) -> Action:
        if action_id not in self.actions:
            raise GameError("未知动作")
        return self.actions[action_id]

    async def cancel(self, action_id: str) -> Action:
        action = self.actions.get(action_id)
        if action is None:
            action = Action(id=action_id, name="", status="cancelled")
            self.actions[action_id] = action
        if action.status in ACTIVE:
            self.finish(action_id, "cancelled", {})
        return action

    def finish(self, action_id: str, status: ActionStatus, data: dict) -> None:
        action = self.actions[action_id]
        if action.status not in ACTIVE:
            return
        if timer := self.pending.pop(action_id, None):
            timer.cancel()
        action.status = status
        action.data = data
        if status == "timed_out":
            action.reason = "动作执行超时。"
        if status == "succeeded" and "position" in data:
            self.snapshot.position = data["position"].copy()
        self.snapshot.action = None
        self.emit("action", **action.model_dump())


class MockModel:
    def __init__(self, decisions: Sequence[Decision] = (), delay: float = 0):
        self.decisions = deque(decisions)
        self.delay = delay
        self.prompts: list[list[Mapping[str, str]]] = []

    async def decide(
        self, messages: Sequence[Mapping[str, str]], *, tools: Sequence[str] = ()
    ) -> Decision:
        self.prompts.append(list(messages))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.decisions:
            return self.decisions.popleft()
        return Decision(reply="你好，我是模拟陪玩助手。", tool=None, arguments={})
