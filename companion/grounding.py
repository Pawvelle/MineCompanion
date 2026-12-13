"""Reject operational claims that contradict the live game state.

The model may chat freely. A reply may not tell the player that an action
finished, an item was obtained, or a target was defeated unless the current
state or a completed tool result supports it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .schemas import ACTIVE, State
from .skills.navigation import format_block, has_other_block_reference, position_in_block

if TYPE_CHECKING:
    from .planner import TaskStep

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
    clauses = [clause.strip() for clause in re.split(r"[。！!？?]", text) if clause.strip()]
    claim_patterns = (_STOP_DONE, _WAITING_DONE, _ARRIVED, _ACQUIRED, _DEFEATED)
    if any(pattern.search(clause) for clause in clauses[:-1] for pattern in claim_patterns):
        return False
    if not clauses or not any(pattern.search(clauses[-1]) for pattern in claim_patterns):
        return True
    return re.search(r"(?:吗|么|没有)\s*[?？]", text) is not None


def asks_current_position(text: str) -> bool:
    """Recognize a direct request for the companion's own current location."""
    return bool(
        re.fullmatch(
            r"(?:你(?:现在|目前)?在哪(?:里|儿)?|你(?:现在|目前)?的?(?:坐标|位置)(?:是(?:多少|什么|哪儿|哪里))?"
            r"|where are you(?: right now| now)?|what(?:'s| is) your (?:current )?position)"
            r"[？?。.!！ ]*",
            text.strip(),
            re.I,
        )
    )


def is_hypothetical(text: str) -> bool:
    return _HYPOTHETICAL.match(text.lstrip()) is not None


def _last_navigation(steps: Sequence[TaskStep]) -> TaskStep | None:
    step = next((step for step in reversed(steps) if step.tool == "navigate_to"), None)
    if step and step.verification and step.verification.status == "succeeded":
        return step
    return None


def conflicting_claim(
    reply: str,
    state: State,
    *,
    inventory: Mapping[str, int],
    mentioned_items: Sequence[str],
    steps: Sequence[TaskStep] = (),
) -> ClaimConflict | None:
    """Resolve recognized completion claims using observations from this plan."""
    text = reply.strip()
    if not text or _asks_without_claiming(text) or is_hypothetical(text):
        return None

    active = state.action is not None and state.action.status in ACTIVE
    action_name = state.action.name if state.action else ""
    stop_claim = _STOP_DONE.search(text) and not _NEGATED.search(text)
    waiting_claim = _WAITING_DONE.search(text) and not _PAST_OR_PREFERENCE.search(text)
    if active and (stop_claim or waiting_claim):
        return ClaimConflict(
            critique=(
                "当前动作仍在运行。若要停止必须调用 stop，"
                "不要在 reply 里声称已经停止或已在原地等待。"
            ),
            player_reply=_still_acting(action_name),
        )
    if stop_claim:
        return ClaimConflict("", "当前没有正在执行的动作。")

    if _ARRIVED.search(text):
        step = _last_navigation(steps)
        if step:
            coordinates = format_block(step.arguments)
            if position_in_block(state.position, step.arguments):
                return ClaimConflict("", f"已到达 {coordinates}。")
            return ClaimConflict("", f"本次曾到达 {coordinates}，目前未确认仍在该方块。")
        return ClaimConflict(
            critique="没有到达结果。不要声称已经到达；需要移动时调用导航技能。",
            player_reply="我暂时无法确认已到达目的地。",
        )

    if _ACQUIRED.search(text):
        for step in reversed(steps):
            if step.verification is None:
                continue
            acquired = step.verification.acquired
            observed = [
                f"{item}×{count}"
                for item, count in acquired.items()
                if not mentioned_items or item in mentioned_items
            ]
            if observed:
                return ClaimConflict("", f"本次已确认背包增加 {'、'.join(observed)}。")
        held = [f"{item}×{inventory[item]}" for item in mentioned_items if inventory.get(item, 0)]
        holding = f"当前背包已有 {'、'.join(held)}，" if held else ""
        return ClaimConflict(
            critique="没有本次获取物品的执行证据。请区分现有库存和本次获得的物品。",
            player_reply=f"{holding}本次获取尚未确认。",
        )

    if _DEFEATED.search(text):
        for step in reversed(steps):
            target = step.arguments.get("target")
            if (
                step.tool == "attack_entity"
                and isinstance(target, str)
                and target
                and step.verification
                and step.verification.status == "succeeded"
                and _DEFEATED.search(step.message)
            ):
                return ClaimConflict("", f"战斗技能结果（目标 {target}）{step.message}")
        return ClaimConflict(
            critique="没有对应目标的击败结果。不要声称战斗已经完成。",
            player_reply="我暂时无法确认击败目标。",
        )
    return None


def premature_arrival(reply: str, tool: str, state: State, steps: Sequence[TaskStep]) -> str | None:
    """Require arrival evidence before acting on a reply that assumes arrival."""
    text = reply.strip()
    if tool == "navigate_to" or not _ARRIVED.search(text):
        return None
    if _asks_without_claiming(text) or is_hypothetical(text):
        return None
    step = _last_navigation(steps)
    if (
        step
        and position_in_block(state.position, step.arguments)
        and not has_other_block_reference(text, step.arguments)
    ):
        return None
    return (
        "还没有到达该目标的结果。走到具体坐标请调用 navigate_to；"
        "不要改成其他技能，也不要在 reply 里声称已经到达。"
    )


def _still_acting(action_name: str) -> str:
    if action_name == "follow":
        return "我还在跟着你，没有停下。"
    if action_name == "navigate_to":
        return "我还在移动，没有停下。"
    return "当前动作还在进行，没有完成。"
