"""Food consumption skill backed by the Mineflayer eat_food action."""

from __future__ import annotations

from pydantic import Field

from ..mcdata import load_game_data
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"
_ALWAYS_EDIBLE = frozenset({"golden_apple", "enchanted_golden_apple", "chorus_fruit"})


class EatFoodParameters(StrictModel):
    food: str | None = Field(default=None, pattern=_ID_PATTERN)


async def eat_food(context: SkillContext, params: EatFoodParameters) -> SkillResult:
    """Eat an explicit or best safe inventory food item and verify state change."""
    state = await context.game.state()
    if not state.connected:
        return SkillResult(status="failed", message="机器人当前未连接到世界。")

    data = load_game_data()
    inv = data.normalize_inventory(state.inventory)
    chosen_food = params.food
    if chosen_food is not None:
        if not data.is_edible(chosen_food):
            return SkillResult(status="failed", message=f"{chosen_food} 不可食用。")
        if inv.get(chosen_food, 0) <= 0:
            return SkillResult(status="failed", message=f"背包中没有 {chosen_food}。")
    else:
        best = data.best_food_in_inventory(inv)
        if best is None:
            return SkillResult(status="failed", message="背包中没有可食用的食物。")
        chosen_food = best[0]

    if state.food is not None and state.food >= 20 and chosen_food not in _ALWAYS_EDIBLE:
        return SkillResult(status="failed", message="当前饥饿值已满，无需进食。")

    result = await context.scheduler.start(
        "eat_food",
        {"food": chosen_food},
        10,
        context.generation,
    )
    if result.status == "succeeded" and not result.message:
        food_after = result.data.get("food_after")
        suffix = f"（当前饥饿 {food_after}）" if food_after is not None else ""
        result.message = f"已进食 {chosen_food}{suffix}。"
    elif result.status == "failed" and not result.message:
        result.message = f"进食 {chosen_food} 失败。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "eat_food",
            "选择背包里的安全食物进食以恢复饥饿值",
            EatFoodParameters,
            eat_food,
            15,
            True,
            "scheduler",
        )
    )
