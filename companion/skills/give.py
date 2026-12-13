"""Item delivery skill backed by the Mineflayer give_item action."""

from __future__ import annotations

from pydantic import Field

from ..mcdata import load_game_data
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"
_PLAYER_PATTERN = r"^[A-Za-z0-9_]{1,16}$"


class GiveItemParameters(StrictModel):
    item: str = Field(pattern=_ID_PATTERN)
    player: str = Field(pattern=_PLAYER_PATTERN)
    count: int = Field(default=1, ge=1, le=64)


async def give_item(context: SkillContext, params: GiveItemParameters) -> SkillResult:
    """Approach a player and drop items while reporting pickup confirmation honestly."""
    state = await context.game.state()
    if not state.connected:
        return SkillResult(
            status="failed",
            message="机器人当前未连接到世界。",
            data={"dropped_count": 0, "confirmed_received": False, "delivery_status": "failed"},
        )
    inv = load_game_data().normalize_inventory(state.inventory)
    held = inv.get(params.item, 0)
    if held < params.count:
        return SkillResult(
            status="failed",
            message=f"背包中 {params.item} 数量不足（有 {held}/需 {params.count}）。",
            data={"dropped_count": 0, "confirmed_received": False, "delivery_status": "failed"},
        )

    result = await context.scheduler.start(
        "give_item",
        params.model_dump(),
        30,
        context.generation,
    )
    if result.status == "succeeded":
        dropped = result.data.get("dropped_count", 0)
        confirmed = result.data.get("confirmed_received")
        result.data.setdefault("dropped_count", dropped)
        result.data.setdefault("confirmed_received", bool(confirmed))
        result.data.setdefault(
            "delivery_status",
            "confirmed_picked_up" if confirmed else "dropped_unconfirmed",
        )
        if not result.message:
            if confirmed is True or (isinstance(confirmed, int) and confirmed > 0):
                result.message = (
                    f"已将 {params.item}×{dropped} 交给 {params.player}，玩家已确认拾取。"
                )
            else:
                result.message = (
                    f"已走到 {params.player} 附近并丢出 {params.item}×{dropped}，"
                    "玩家是否拾取暂未确认。"
                )
    elif result.status == "failed":
        result.data.setdefault("dropped_count", 0)
        result.data.setdefault("confirmed_received", False)
        result.data.setdefault("delivery_status", "failed")
        if not result.message:
            result.message = f"未能向 {params.player} 交付 {params.item}。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "give_item",
            "走到指定玩家附近并丢出指定数量物品",
            GiveItemParameters,
            give_item,
            35,
            True,
            "scheduler",
        )
    )
