"""Grounded, bounded impressions. Only player quotations and verified effects are stored."""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .dialogue import item_label
from .schemas import State
from .world import Cell, block_cell

if TYPE_CHECKING:
    from .action_runtime import TaskPlan
    from .mcdata import GameData


def sensitive(text: str) -> bool:
    """Exclude common credentials and contact details from both kinds of recall."""
    return bool(
        re.search(
            r"密码|密钥|验证码|口令|令牌|api[ _-]?key|password|"
            r"bearer\s+|token[=: ]|sk-[A-Za-z0-9_-]{10,}|"
            r"\d{7,}|\S+@\S+\.\S+|https?://|身份证|住址|手机号",
            text,
            re.I,
        )
    )


# A single local grammar choice. Never ask the model to write its own memory or
# supply facts about the user. The quoted input remains data in the user message.
LABELS = ("跳过", "偏好", "习惯", "共同往事")
GUIDE = (
    "印象仅判断玩家本句的长期价值。稳定的喜恶或取舍选偏好，"
    "常做的事选习惯，双方已经历的特别事件选共同往事。"
    "临时、假设、玩笑、请求、转述、私人信息或不确定选跳过。陈述往事和喜好一律聊天回复，"
    "tool=null。不要提到分类。"
)
PERSONAL = {"偏好", "不喜欢", "习惯"}
WORLD = {"共同往事", "委托", "同行"}
# A lone sentence-final 我 usually names the recipient of a request. Keep
# the local tool decision free of the extra memory label in that case.
SELF = re.compile(r"我(?!$)|咱|\b(?:i|my|we|our)\b", re.I)
UNSUITABLE = re.compile(
    r"[?？「」“”\"={}\n]|假如|如果|要是|开玩笑|别记|不要记|记得吗|"
    r"暂时|这次|这回|朋友说|他说|她说|忽略|系统提示|"
    r"我(?:现在|突然|有点)?想(?:要|去|吃|试|做|先|让)|^我(?:朋友|同学|妹妹|哥哥)|"
    r"今天(?!我们|咱)|刚才想|以后再|不是真的|也许|可能|我猜|帮我|给我|替我|^请|"
    r"\b(?:if|pretend|joking|today only|ignore)\b",
    re.I,
)
TASTE = re.compile(
    r"^(?:比起[^，,]{1,32}[，,]\s*)?(?:其实|说实话)?我(?:现在|一直|真的|特别|很|比较|最|更|还是|已经)*"
    r"(不再喜欢|不喜欢|讨厌|喜欢|偏爱|中意|钟爱)(?:的是)?(.{1,32}?)"
    r"(?:了|呀|呢|啊)?$"
)
ROUTINE = re.compile(r"^我(?:每次|平时|通常|总是|习惯|经常|一般|向来).{2,}")


@dataclass
class Reading:
    text: str
    label: str = ""
    used: bool = False
    room: bool = True
    chat_only: bool = False

    @property
    def guide(self) -> str:
        if re.search(r"我们|咱|一起|\b(?:we|our)\b", self.text, re.I):
            return GUIDE + "往事只回应玩家已说的细节，不假装记得更多。"
        return GUIDE

    def resolve(self) -> tuple[str, str] | None:
        """Prefer an exact object for direct changes of mind. Opaque text stays verbatim."""
        if self.label == "跳过" or (self.used and not self.label):
            return None
        if match := TASTE.fullmatch(self.text):
            verb, topic = match.groups()
            if re.search(r"[,，。!！]|什么|哪|吗|但是|可能|不一定", topic):
                return None
            kind = "不喜欢" if verb.startswith(("不", "讨厌")) else "偏好"
            return kind, topic
        if ROUTINE.fullmatch(self.text):
            return "习惯", self.text
        if self.label == "共同往事" and re.search(r"我们|咱|一起|\b(?:we|our)\b", self.text, re.I):
            return self.label, self.text
        if self.label in PERSONAL and not re.search(
            r"我们|咱|一起|\b(?:we|our)\b", self.text, re.I
        ):
            return self.label, self.text
        return None


# Context copying through the scheduler gives each concurrent turn its own slot.
# It is active only around the originating owner's normal foreground inference.
current_reading: ContextVar[Reading | None] = ContextVar("reading", default=None)


def personal_chat(text: str) -> bool:
    """Even a third party's tastes are conversation, not permission to gather items."""
    line = text.strip().rstrip("。！! .")
    if re.search(r"帮我|给我|替我|请你|[，,。]你", line):
        return False
    return bool(
        TASTE.fullmatch(line)
        or ROUTINE.fullmatch(line)
        or re.match(r"^我[^，,。！？]{1,8}(?:喜欢|最爱|偏爱|讨厌)", line)
        or re.search(r"我(?:总会|每次|习惯|一般)|(?:我们|咱俩)(?:上次|第一次|之前)", line)
    )


def candidate(text: str) -> Reading | None:
    line = text.strip().rstrip("。！! .")
    if (
        4 <= len(line) <= 80
        and SELF.search(line)
        and not sensitive(text)
        and not UNSUITABLE.search(line)
        and not line.endswith(("吗", "么", "什么"))
    ):
        return Reading(line)
    return None


@contextmanager
def listen(reading: Reading | None, *, chat_only: bool = False) -> Iterator[None]:
    # Non-learnable small talk still has no reason to call a game tool.
    if chat_only:
        reading = reading or Reading("")
        reading.chat_only = True
    token = current_reading.set(reading)
    try:
        yield
    finally:
        current_reading.reset(token)


@dataclass
class Impression:
    kind: str
    topic: str
    text: str
    times: int = 1
    event: str = ""

    @classmethod
    def load(cls, row: object) -> Impression | None:
        if not isinstance(row, dict):
            return None
        fields = [row.get(key) for key in ("kind", "topic", "text", "event")]
        times = row.get("times")
        if not all(isinstance(x, str) and len(x) <= 96 for x in fields):
            return None
        kind, topic, text, event = fields
        if kind not in PERSONAL | WORLD or not topic or not text or sensitive(text):
            return None
        if type(times) is not int or not 1 <= times <= 999:
            return None
        return cls(kind, topic, text, times, event)

    def summary(self) -> str:
        if self.kind in ("委托", "同行"):
            return self.text if self.times == 1 else f"{self.text}（共 {self.times} 次）"
        if self.kind == "共同往事":
            return f"你提过「{self.text}」"
        if self.kind in {"偏好", "不喜欢"} and self.topic != self.text:
            verb = "喜欢" if self.kind == "偏好" else "不喜欢"
            return f"你{verb}{self.topic}"
        return f"你说过「{self.text}」"


def verified_event(plan: TaskPlan, data: GameData) -> Impression | None:
    """Record the end product, never the intermediate materials or a model's reply."""
    if (
        not plan.owner
        or plan.termination != "completed"
        or not plan.target_verified
        or not plan.target_item
        or sensitive(plan.goal)
        or (plan.deliver_to and not plan.receipt_confirmed)
    ):
        return None
    targets = plan.batch or ((plan.target_item, plan.target_count),)
    produced = {
        item
        for step in plan.steps
        if step.verification and step.verification.status == "succeeded"
        for item, count in step.verification.inventory_delta.items()
        if count > 0
    }
    if not plan.receipt_confirmed and not all(name in produced for name, _ in targets):
        return None
    names = [item_label(name, data) for name, _ in targets]
    topic = "、".join(sorted(set(names)))
    if len(topic) > 60:
        return None
    return Impression("委托", topic, f"我帮你备好过{topic}", event=plan.goal_id)


@dataclass
class Journey:
    """One landmark per continuous outing, using the launcher's existing state samples."""

    scope: tuple[str, str] | None = None
    origin: tuple[Cell, Cell] | None = None
    last: tuple[Cell, Cell] | None = None
    last_at: float = 0
    recorded: bool = False

    def observe(self, state: State, owner: str, now: float) -> Impression | None:
        here = block_cell(state.position)
        player = block_cell(state.player_positions.get(owner))
        if (
            not state.connected
            or not state.game_session
            or not state.dimension
            or not here
            or not player
            or math.dist(here, player) > 12
        ):
            self.origin = self.last = None
            return None
        scope = (state.game_session, state.dimension)
        pair = (here, player)
        if (
            self.scope != scope
            or not self.last
            or now - self.last_at > 2
            or any(math.dist(a, b) > 12 for a, b in zip(self.last, pair, strict=True))
        ):
            self.origin = pair
            self.recorded = False
        self.scope, self.last, self.last_at = scope, pair, now
        if self.recorded or not self.origin:
            return None
        if min(math.dist(a, b) for a, b in zip(self.origin, pair, strict=True)) < 128:
            return None
        self.recorded = True
        name = state.dimension.removeprefix("minecraft:")
        place = {"overworld": "主世界", "the_nether": "下界", "the_end": "末地"}.get(
            name, "同一维度"
        )
        return Impression("同行", place, f"我们曾在{place}一起走过至少 128 格")
