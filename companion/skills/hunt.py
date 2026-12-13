"""Safe hunting skill for passive food animals backed by Bridge hunt_food."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

PassiveAnimal = Literal["cow", "pig", "sheep", "chicken", "rabbit"]


class HuntFoodParameters(StrictModel):
    target: PassiveAnimal | None = None
    count: int = Field(default=1, ge=1, le=8)
    max_distance: int = Field(default=16, ge=4, le=24)

    @field_validator("target", mode="before")
    @classmethod
    def _empty_target_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


async def hunt_food(context: SkillContext, params: HuntFoodParameters) -> SkillResult:
    """Safely hunt nearby passive animals (cow/pig/sheep/chicken/rabbit) for meat."""
    payload = params.model_dump(exclude_none=True)
    result = await context.scheduler.start("hunt_food", payload, 30, context.generation)
    if result.status == "succeeded" and not result.message:
        collected = result.data.get("collected", 0)
        result.message = f"已获取 {collected} 份肉类食物。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "hunt_food",
            "安全狩猎附近被动动物（cow/pig/sheep/chicken/rabbit）获取肉类，"
            "省略 target 则自动选最近动物",
            HuntFoodParameters,
            hunt_food,
            32,
            True,
            "scheduler",
        )
    )
