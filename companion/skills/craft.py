"""Item crafting skill backed by the Mineflayer craft_item action."""

from __future__ import annotations

from pydantic import Field

from ..mcdata import load_game_data
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"


class CraftItemParameters(StrictModel):
    item: str = Field(pattern=_ID_PATTERN)
    count: int = Field(default=1, ge=1, le=64)


async def craft_item(context: SkillContext, params: CraftItemParameters) -> SkillResult:
    """Craft an item in the 2x2 inventory or a nearby/placed crafting table."""
    data = load_game_data()
    if data.version != "fallback":
        if data.item_by_name(params.item) is None:
            return SkillResult(status="failed", message=f"未知物品 {params.item}。")
        if not data.recipes_for(params.item):
            return SkillResult(status="failed", message=f"物品 {params.item} 不存在合成配方。")

    result = await context.scheduler.start(
        "craft_item",
        params.model_dump(),
        30,
        context.generation,
    )
    if result.status == "succeeded":
        crafted = result.data.get("crafted", params.count)
        if not result.message:
            result.message = f"已合成 {params.item}×{crafted}。"
    elif result.status == "failed" and not result.message:
        result.message = f"合成 {params.item} 失败。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "craft_item",
            "合成指定物品，需要时使用或放置工作台",
            CraftItemParameters,
            craft_item,
            35,
            True,
            "scheduler",
        )
    )
