"""Area exploration skill backed by the Mineflayer explore_area action."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

_ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"


class ExploreAreaParameters(StrictModel):
    target: str | None = Field(default=None, pattern=_ID_PATTERN)
    category: Literal["food", "wood", "ore", "any"] | None = None
    distance: int = Field(default=16, ge=4, le=48)
    strategy: Literal["surface", "stairs"] | None = None
    heading: int | None = Field(default=None, ge=0, le=3)
    relocate: SkipJsonSchema[bool | None] = None

    @field_validator("target", "category", "strategy", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


async def explore_area(context: SkillContext, params: ExploreAreaParameters) -> SkillResult:
    """Move outward to search nearby terrain for a target resource, category, or open area."""
    payload = params.model_dump(exclude_none=True)
    result = await context.scheduler.start(
        "explore_area",
        payload,
        30,
        context.generation,
    )
    if result.status == "succeeded" and not result.message:
        discovered = result.data.get("discovered") or []
        names = []
        for item in discovered:
            if isinstance(item, dict) and item.get("name") and item["name"] not in names:
                names.append(str(item["name"]))
        if result.data.get("found_target"):
            fallback_name = params.target or params.category or "目标"
            found_str = "、".join(names[:4]) if names else fallback_name
            result.message = f"探索周围后发现了 {found_str}。"
        elif names:
            result.message = f"向周围探索了一段距离，看到 {'、'.join(names[:4])}。"
        else:
            result.message = "已向周围区域探索移动，暂未发现明确目标。"
    elif result.status == "failed" and not result.message:
        result.message = "周围区域探索受阻。"
    return result


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "explore_area",
            "向周围探索移动。可指定 category(food/wood/ore/any) 或方块 target；"
            "均可省略进行自由探索，省略 heading 自动选择方向",
            ExploreAreaParameters,
            explore_area,
            35,
            True,
            "scheduler",
        )
    )
