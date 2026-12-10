"""Block collection skill backed by the Mineflayer collect_block action."""

from __future__ import annotations

from pydantic import Field

from ..mcdata import load_game_data
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"


class CollectBlockParameters(StrictModel):
    block: str = Field(pattern=_ID_PATTERN)
    count: int = Field(default=1, ge=1, le=64)


async def collect_block(context: SkillContext, params: CollectBlockParameters) -> SkillResult:
    """Locate, pathfind to, equip tools for, dig, and pick up a block type."""
    data = load_game_data()
    if data.version != "fallback":
        block_spec = data.block_by_name(params.block)
        if block_spec is None or not block_spec.diggable:
            return SkillResult(
                status="failed",
                message=f"方块 {params.block} 不存在或不可挖掘。",
                data={"collected": 0},
            )

    bridge_timeout = min(115.0, max(45.0, 25.0 + params.count * 8.0))
    result = await context.scheduler.start(
        "collect_block",
        params.model_dump(),
        bridge_timeout,
        context.generation,
    )
    if result.status == "succeeded":
        collected = result.data.get("collected", 0)
        if not result.message:
            result.message = f"已采集 {params.block}，获得 {collected} 个。"
    elif result.status == "failed" and not result.message:
        result.message = f"未能采集到 {params.block}。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "collect_block",
            "搜索并采集指定方块，自动选工具和拾取掉落物",
            CollectBlockParameters,
            collect_block,
            120,
            True,
            "scheduler",
        )
    )
