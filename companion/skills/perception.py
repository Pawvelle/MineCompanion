"""Read-only environment perception skill for open-ended reasoning."""

from __future__ import annotations

from ..knowledge import summarize_surroundings
from ..mcdata import load_game_data
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel


class ScanParameters(StrictModel):
    pass


async def scan_surroundings(context: SkillContext, _: ScanParameters) -> SkillResult:
    """Inspect nearby food sources, animals, wood, ores, stations, threats, and inventory food."""
    state = await context.game.state()
    if not state.connected:
        return SkillResult(status="failed", message="机器人当前未连接到世界。")
    data = load_game_data("26.1")
    summary = summarize_surroundings(state, data)
    parts: list[str] = []
    if summary["inventory_food"]:
        inv_txt = "、".join(f"{k}×{v}" for k, v in summary["inventory_food"].items())
        parts.append(f"背包食物：{inv_txt}")
    if summary["visible_food_blocks"]:
        parts.append("可见食物方块：" + "、".join(summary["visible_food_blocks"]))
    if summary["visible_food_animals"]:
        animals = "、".join(
            f"{a['name']}({a['distance']}m)" for a in summary["visible_food_animals"][:4]
        )
        parts.append("附近动物：" + animals)
    if summary["visible_wood"]:
        parts.append("可见木材：" + "、".join(summary["visible_wood"]))
    if summary["visible_ores"]:
        parts.append("可见矿石：" + "、".join(summary["visible_ores"]))
    if summary["visible_stations"]:
        parts.append("可见设施：" + "、".join(summary["visible_stations"]))
    if summary["threats"]:
        threats = "、".join(f"{t['name']}({t['distance']}m)" for t in summary["threats"][:3])
        parts.append("附近威胁：" + threats)
    if not parts:
        parts.append("当前 16 格视野内暂无明显的食物、木材或矿石。")
    return SkillResult(status="succeeded", message="；".join(parts) + "。", data=summary)


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "scan_surroundings",
            "观察周围 16 格内的食物、动物、木材、矿石、设施与威胁，以及背包已有食物",
            ScanParameters,
            scan_surroundings,
            10,
            False,
            "read-only",
        )
    )
