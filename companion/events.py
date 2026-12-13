"""In-process event journal for transport replay and conversation history."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from typing import Any
from uuid import uuid4


class EventJournal:
    def __init__(self, redact: Callable[[str], str] = lambda text: text) -> None:
        self.redact = redact
        self.session = uuid4().hex
        self.sequence = 0
        self.events: deque[dict[str, Any]] = deque(maxlen=512)
        self.history: deque[dict[str, Any]] = deque(maxlen=200)
        self.changed = asyncio.Event()

    def publish(self, kind: str, data: dict[str, Any]) -> None:
        self.sequence += 1
        data = {
            key: self.redact(value) if key in {"text", "goal"} and isinstance(value, str) else value
            for key, value in data.items()
        }
        event = {"session": self.session, "seq": self.sequence, "type": kind, "data": data}
        self.events.append(event)
        if kind == "chat.received" or (kind == "chat.completed" and data.get("text")):
            self.history.append(event)
        self.changed.set()
        self.changed = asyncio.Event()

    def since(self, session: str | None, after: int) -> list[dict[str, Any]] | None:
        oldest = self.events[0]["seq"] if self.events else self.sequence + 1
        if session != self.session or not oldest - 1 <= after <= self.sequence:
            return None
        return [event for event in self.events if event["seq"] > after]
