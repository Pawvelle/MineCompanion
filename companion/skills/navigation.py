"""Finite navigation example. Pathfinder owns movement and confirms arrival."""

from typing import Annotated

from pydantic import Field

from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

Coordinate = Annotated[int, Field(ge=-30_000_000, le=30_000_000)]


class NavigationParameters(StrictModel):
    x: Coordinate
    y: Coordinate
    z: Coordinate


async def navigate(context: SkillContext, params: NavigationParameters) -> SkillResult:
    result = await context.scheduler.start(
        "navigate_to", params.model_dump(), 30, context.generation
    )
    if result.status == "succeeded":
        position = result.data.get("position")
        if not position:
            return SkillResult(status="failed", message="游戏端没有确认到达位置。")
        result.message = f"已到达 X {params.x} Y {params.y} Z {params.z}。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "navigate_to",
            "导航到指定的绝对方块坐标 x、y、z",
            NavigationParameters,
            navigate,
            35,
            True,
            "scheduler",
        )
    )
