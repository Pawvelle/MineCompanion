"""Reject operational claims that contradict the live game state.

The model may chat freely. A reply may not tell the player that an action
finished, an item was obtained, or a target was defeated unless the current
state or a completed tool result supports it.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass

from .schemas import ACTIVE, State

_QUESTION = re.compile(r"[?？]\s*$")
_HYPOTHETICAL = re.compile(r"如果|假如|要是|倘若|\bif\b", re.IGNORECASE)
_NEGATED = re.compile(
    r"没有停止|没停|不会停|还不(?:会|要)?停|继续跟|还在跟|仍在跟|不要停|"
    r"not stop|still follow|keep follow|won'?t stop|will not stop",
    re.IGNORECASE,
)
_STOP_DONE = re.compile(
    r"(?:已经|已)停止|停止了跟随|停止了当前|不再跟|"
    r"(?:i['’]?ve|i have) stopped|stopped following|no longer follow",
    re.IGNORECASE,
)
_WAITING_DONE = re.compile(
    r"留在原地|在原地(?:休息|等|待)|就在这里(?:休息|等|待)|"
    r"(?:已经|已)在这里(?:休息|等|待着)|在这里待着了"
)
_ARRIVED = re.compile(
    r"(?:已经|已)到达|(?:已经|已)走到|到了目的地|(?:i['’]?ve|i have) arrived",
    re.IGNORECASE,
)
_ACQUIRED = re.compile(r"(?:已经|已)(?:获得|拿到|采集到|挖到|合成了|做成了|收集到)")
_DEFEATED = re.compile(r"(?:已经|已)(?:击败|打败|打死)")
_PAST_OR_PREFERENCE = re.compile(r"喜欢|想要|昨天|刚才|之前|以前|曾经|可以在原地")


@dataclass(frozen=True)
class ClaimConflict:
    critique: str
    player_reply: str


def _asks_without_claiming(text: str) -> bool:
    """A trailing question does not excuse a completion claim in the same reply."""
    if not _QUESTION.search(text):
        return False
    claimed = (
        _STOP_DONE.search(text)
        or _WAITING_DONE.search(text)
        or _ARRIVED.search(text)
        or _ACQUIRED.search(text)
        or _DEFEATED.search(text)
    )
    if not claimed:
        return True
    return re.search(r"(?:吗|么|没有)\s*[?？]", text) is not None


def _has_verified_tool(verified_tools: Collection[str], keywords: tuple[str, ...]) -> bool:
    return any(any(k in tool.lower() for k in keywords) for tool in verified_tools)


def conflicting_claim(
    reply: str,
    state: State,
    *,
    held_items: set[str],
    mentioned_items: list[str],
    verified_tools: Collection[str] = (),
) -> ClaimConflict | None:
    """Return a model critique and a truthful player reply, or None."""
    text = reply.strip()
    if (
        not text
        or _asks_without_claiming(text)
        or _HYPOTHETICAL.search(text)
        or _NEGATED.search(text)
    ):
        return None
    if _PAST_OR_PREFERENCE.search(text) and not _STOP_DONE.search(text):
        return None

    active = state.action is not None and state.action.status in ACTIVE
    action_name = state.action.name if state.action else ""
    if active and (_STOP_DONE.search(text) or _WAITING_DONE.search(text)):
        return ClaimConflict(
            critique=(
                "当前动作仍在运行。若要停止必须调用 stop，"
                "不要在 reply 里声称已经停止或已在原地等待。"
            ),
            player_reply=_still_acting(action_name),
        )
    if _ARRIVED.search(text) and not _has_verified_tool(
        verified_tools, ("navigate", "goto", "move", "walk")
    ):
        arrived = "我还在跟着你，没有到达。" if action_name == "follow" else "我还没有到达。"
        return ClaimConflict(
            critique="没有到达结果。不要声称已经到达；需要移动时调用导航技能。",
            player_reply=arrived,
        )
    missing = [name for name in mentioned_items if name not in held_items]
    if _ACQUIRED.search(text) and missing:
        label = missing[0]
        return ClaimConflict(
            critique=f"背包中没有 {label}，也没有成功的采集或合成结果。不要声称已经获得。",
            player_reply="我还没有拿到该物品。",
        )
    if _DEFEATED.search(text) and not _has_verified_tool(
        verified_tools, ("attack", "fight", "kill", "defeat", "combat")
    ):
        return ClaimConflict(
            critique="没有击败目标的执行结果。不要声称已经击败。",
            player_reply="我还没有击败目标。",
        )
    return None


def premature_arrival(
    reply: str,
    tool: str | None,
    *,
    verified_tools: Collection[str] = (),
) -> str | None:
    """Critique a completed-arrival claim that the selected tool cannot confirm.

    The tool is not executed while this critique is outstanding. A navigation
    call may claim arrival because the skill result replaces that reply.
    """
    if tool == "navigate_to" or _has_verified_tool(
        verified_tools, ("navigate", "goto", "move", "walk")
    ):
        return None
    text = reply.strip()
    if not text or _asks_without_claiming(text) or _HYPOTHETICAL.search(text):
        return None
    if _PAST_OR_PREFERENCE.search(text):
        return None
    if not _ARRIVED.search(text):
        return None
    return (
        "还没有到达结果。走到具体坐标请调用 navigate_to；"
        "不要改成其他技能，也不要在 reply 里声称已经到达。"
    )


def _still_acting(action_name: str) -> str:
    if action_name == "follow":
        return "我还在跟着你，没有停下。"
    if action_name == "navigate_to":
        return "我还在移动，没有停下。"
    return "当前动作还在进行，没有完成。"
