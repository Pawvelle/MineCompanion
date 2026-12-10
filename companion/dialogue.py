"""Render player-facing language from verified plans and model replies."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .mcdata import ITEM_ALIASES_ZH, GameData

if TYPE_CHECKING:
    from .planner import TaskPlan

_LABELS: dict[str, str] = {
    "zombie": "僵尸",
    "creeper": "苦力怕",
    "skeleton": "骷髅",
    "cave_spider": "洞穴蜘蛛",
    "spider": "蜘蛛",
    "pillager": "掠夺者",
    "drowned": "溺尸",
    "furnace": "熔炉",
    "iron_ore": "铁矿石",
    "raw_iron": "粗铁",
    "birch_planks": "白桦木板",
    "navigate_to": "赶路",
    "collect_block": "采集",
    "craft_item": "合成",
    "smelt_item": "烧炼",
    "eat_food": "进食",
    "explore_area": "探索",
    "give_item": "交付",
}
for label, identifiers in ITEM_ALIASES_ZH.items():
    if len(identifiers) == 1:
        _LABELS.setdefault(identifiers[0], label)

_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*")
_TECHNICAL = re.compile(
    r"traceback|https?://|\b(?:error|exception|authorization)\s*:|(?-i:\b[A-Z]{3,}_[A-Z_]+\b)",
    re.I,
)


def readable(text: str, data: GameData) -> str:
    if _TECHNICAL.search(text) or text.lstrip().startswith(("{", "[", "```")):
        return "我现在没能确认结果，等会儿可以再试一次。"

    def replace(match: re.Match[str]) -> str:
        word = match[0]
        if word in _LABELS:
            return _LABELS[word]
        spec = data.item_by_name(word) or data.block_by_name(word)
        if "_" not in word and spec is None:
            return word
        return spec.display_name if spec else "这项操作"

    return _WORD.sub(replace, text.replace("任务 follow", "正在跟随"))


def task_reply(plan: TaskPlan, data: GameData) -> str:
    if plan.target_item and plan.termination == "completed":
        item = readable(plan.target_item, data)
        amount = "" if plan.target_count == 1 else f"{plan.target_count} 个"
        if plan.delivered:
            return f"{amount}{item}已经交到你手上了。"
        return f"{amount}{item}已经准备好了，在我背包里。"
    if plan.termination == "budget_exhausted":
        return "我试过几条路线，暂时还没找到能继续的办法。"
    if plan.termination == "stalled":
        return "我在这里卡住了，原来的任务还没有完成。"
    if plan.steps and plan.termination in {"blocked", "failed"}:
        step = plan.steps[-1]
        result = step.verification
        if step.tool == "give_item" and result and result.status == "unverifiable":
            return "我把东西放下了，还没确认你捡起来。"
        if step.tool == "explore_area":
            return "我找了一圈，目前没有发现能安全到达的目标。"
    return readable(plan.final_reply, data) if plan.final_reply else ""
