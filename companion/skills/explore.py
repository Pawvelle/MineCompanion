"""Area exploration skill backed by the Mineflayer explore_area action."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic.json_schema import SkipJsonSchema

from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"


class ExploreAreaParameters(StrictModel):
    target: str | None = Field(default=None, pattern=_ID_PATTERN)
    distance: int = Field(default=16, ge=4, le=64)
    strategy: Literal["surface", "stairs"] | None = None
    heading: int | None = Field(default=None, ge=0, le=3)
    relocate: SkipJsonSchema[bool | None] = None


async def explore_area(context: SkillContext, params: ExploreAreaParameters) -> SkillResult:
    """Move outward to search nearby terrain for a target resource or clear area."""
    payload = params.model_dump(exclude_none=True)
    result = await context.scheduler.start(
        "explore_area",
        payload,
        30,
        context.generation,
    )
    if result.status == "succeeded" and not result.message:
        if result.data.get("found_target"):
            result.message = f"探索周围后已靠近目标 {params.target or '区域'}。"
        else:
            result.message = "已向周围区域探索移动。"
    elif result.status == "failed" and not result.message:
        result.message = "周围区域探索受阻。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "explore_area",
            "向周围探索移动以寻找附近缺少的资源",
            ExploreAreaParameters,
            explore_area,
            35,
            True,
            "scheduler",
        )
    )
