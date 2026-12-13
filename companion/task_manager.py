"""Intelligent task stack, follow-up queue, and player turn classifier for MineCompanion v3."""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .agent import SuspendedTask

TurnKind = Literal[
    "urgent_stop",
    "resume",
    "queue",
    "supplement",
    "chat",
    "command",
]

URGENT_STOP_RE = re.compile(
    r"^(?:(?:stop|halt|stay\s+here|wait\s+here)[.! ]*$|!stop\b"
    r"|(?:stop|wait)\s+(?:following|moving|now)(?:[.! \s]|$)"
    r"|停止(?:(?:当前|现在|目前|所有|一切)?(?:跟随|动作|任务))?(?:[，。！,.!\s]|$)"
    r"|(?:停下|别跟了|先别跟了|原地等我|别动|停住|算了别弄了)(?:[，。！,.!\s]|$))",
    re.I,
)

RESUME_RE = re.compile(
    r"^(?:!resume|resume|continue|继续|接着干|接着做|好了|可以了|开始吧|继续吧|"
    r"继续(?:刚才|之前)(?:没有?完成|没做完|停下|暂停)?的?(?:事|事情|任务)?|把(?:刚才|之前)的?(?:事|任务)做完)$",
    re.I,
)

QUEUE_PREFIX_RE = re.compile(
    r"(?:^顺便|^等下再|^待会再|^做完(?:这个|这件|之后|再)|^忙完(?:再|之后))",
    re.I,
)

SUPPLEMENT_RE = re.compile(
    r"(?:随便找|自由探索|哪个方向都行|你自己决定|不用问我|都行|都可以|看着办)",
    re.I,
)

QUIET_CHAT_RE = re.compile(
    r"^(?:(?:你好|嗨|哈喽|早安|晚安|谢谢|在吗|hello|hi|hey|thanks)[。.!！?？ ]*$"
    r"|你是谁[？?。.!！ ]*$"
    r"|聊一?聊|聊聊天|陪我聊|"
    r"你(?:在干嘛|在做什么|觉得|喜欢|会什么|能做什么)|为什么|怎么(?:了|办|样)|"
    r"who are you|what can you do|how are you)",
    re.I,
)

HELP_ACK_CHAT_RE = re.compile(
    r"^(?:我(?:去|来|现在去)(?:找|拿|弄)|等我(?:一[下会]儿?)?|稍等|马上好|先等一下)",
    re.I,
)


@dataclass(frozen=True)
class QueuedTask:
    goal: str
    command_id: str | None
    origin: str
    generation: int


class TaskManager:
    """Maintains bounded suspended task history and queued follow-up tasks."""

    def __init__(self, *, max_paused: int = 4, max_queued: int = 4) -> None:
        self.paused_stack: deque[SuspendedTask] = deque(maxlen=max_paused)
        self.task_queue: deque[QueuedTask] = deque(maxlen=max_queued)

    def push_paused(self, task: SuspendedTask | None) -> None:
        if task is None or any(existing is task for existing in self.paused_stack):
            return
        if task.plan is not None:
            # Avoid duplicate stack entries for the exact same goal_id.
            for existing in list(self.paused_stack):
                if existing.plan is not None and existing.plan.goal_id == task.plan.goal_id:
                    self.paused_stack.remove(existing)
                    break
        self.paused_stack.append(task)

    def peek_paused(self) -> SuspendedTask | None:
        return self.paused_stack[-1] if self.paused_stack else None

    def pop_paused(self) -> SuspendedTask | None:
        return self.paused_stack.pop() if self.paused_stack else None

    def clear_paused(self) -> None:
        self.paused_stack.clear()

    def enqueue_followup(
        self, goal: str, command_id: str | None, origin: str, generation: int
    ) -> bool:
        if len(self.task_queue) >= (self.task_queue.maxlen or 4):
            return False
        self.task_queue.append(
            QueuedTask(goal=goal, command_id=command_id, origin=origin, generation=generation)
        )
        return True

    def pop_followup(self) -> QueuedTask | None:
        return self.task_queue.popleft() if self.task_queue else None

    def clear_queue(self) -> None:
        self.task_queue.clear()

    @staticmethod
    def classify_turn(
        text: str,
        *,
        has_active_plan: bool,
        has_paused: bool,
        has_help: bool,
        has_active_action: bool,
        asks_position: bool,
        is_hypothetical_msg: bool,
    ) -> TurnKind:
        stripped = text.strip()
        if not is_hypothetical_msg and URGENT_STOP_RE.match(stripped):
            return "urgent_stop"
        if has_paused and RESUME_RE.fullmatch(stripped):
            return "resume"
        if has_active_plan and QUEUE_PREFIX_RE.search(stripped):
            return "queue"
        if (has_active_plan or has_help) and SUPPLEMENT_RE.search(stripped):
            return "supplement"
        if has_help and HELP_ACK_CHAT_RE.match(stripped):
            return "chat"
        if (has_active_plan or has_paused or has_active_action) and (
            QUIET_CHAT_RE.match(stripped)
            or asks_position
            or (
                stripped.endswith(("?", "？"))
                and not re.match(
                    r"^(?:能否|能不能|可不可以|可以|请|帮|麻烦|你能|can you|could you|would you)",
                    stripped,
                    re.I,
                )
            )
        ):
            return "chat"
        return "command"
