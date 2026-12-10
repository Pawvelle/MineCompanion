"""Smelting skill backed by the Mineflayer smelt_item action."""

from __future__ import annotations

from pydantic import Field

from ..mcdata import load_game_data
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"


class SmeltItemParameters(StrictModel):
    item: str = Field(pattern=_ID_PATTERN)
    count: int = Field(default=1, ge=1, le=64)
    fuel: str | None = Field(default=None, pattern=_ID_PATTERN)


async def smelt_item(context: SkillContext, params: SmeltItemParameters) -> SkillResult:
    """Smelt raw items or ores in a furnace, managing fuel and collecting outputs."""
    data = load_game_data()
    output_item = params.item
    input_candidates = data.smelting_inputs_for(params.item)
    if not input_candidates:
        mapped_output = data.smelting_output_for(params.item)
        if mapped_output is None:
            return SkillResult(
                status="failed",
                message=f"物品 {params.item} 不存在烧炼配方。",
            )
        output_item = mapped_output
        input_candidates = [params.item, *data.smelting_inputs_for(mapped_output)]

    state = await context.game.state()
    if not state.connected:
        return SkillResult(status="failed", message="机器人当前未连接到世界。")

    inv = data.normalize_inventory(state.inventory)
    chosen_input = next(
        (cand for cand in dict.fromkeys(input_candidates) if inv.get(cand, 0) > 0),
        input_candidates[0],
    )
    if inv.get(chosen_input, 0) <= 0:
        return SkillResult(
            status="failed",
            message=f"背包中缺少待烧炼原料 {chosen_input}。",
            data={"missing_ingredients": True, "input": chosen_input, "output": output_item},
        )

    payload: dict[str, object] = {
        "input": chosen_input,
        "output": output_item,
        "count": params.count,
    }
    if params.fuel is not None:
        payload["fuel"] = params.fuel

    bridge_timeout = min(170.0, max(45.0, 25.0 + params.count * 13.0))
    result = await context.scheduler.start(
        "smelt_item",
        payload,
        bridge_timeout,
        context.generation,
    )
    if result.status == "succeeded":
        smelted = result.data.get("smelted", params.count)
        result.data.setdefault("output", output_item)
        result.data.setdefault("input", chosen_input)
        if not result.message:
            result.message = f"已烧炼得到 {output_item}×{smelted}。"
    elif result.status == "failed" and not result.message:
        result.message = f"烧炼 {output_item} 失败。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "smelt_item",
            "使用熔炉烧炼矿石或食物，管理燃料并取回产物",
            SmeltItemParameters,
            smelt_item,
            180,
            True,
            "scheduler",
        )
    )
