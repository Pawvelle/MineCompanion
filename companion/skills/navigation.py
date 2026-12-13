"""Finite navigation example. Pathfinder owns movement and confirms arrival."""

import math
import re
from collections.abc import Mapping
from typing import Annotated, Any

from pydantic import Field, ValidationError
from pydantic.json_schema import SkipJsonSchema

from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel

Coordinate = Annotated[int, Field(ge=-30_000_000, le=30_000_000)]
_AXES = "xyz"
_NUMBER = r"[+-]?\d{1,8}"
_SEPARATOR = r"(?:\s*[,，、]\s*|\s+)"
_LABELLED = re.compile(
    _SEPARATOR.join(rf"{axis}\s*[:：=]?\s*({_NUMBER})" for axis in _AXES),
    re.IGNORECASE,
)
_UNLABELLED = re.compile(_SEPARATOR.join(f"({_NUMBER})" for _ in _AXES))
_MOVE = r"(?:走到|前往|导航到|移动到|去到?)"
_COORDINATE_LABEL = r"(?:(?:绝对)?(?:方块)?坐标\s*[:：]?\s*)?"
_GOAL = re.compile(rf"(?:请(?:你)?|帮我)?\s*{_MOVE}\s*{_COORDINATE_LABEL}(.+?)[。！!]*")
_BARE_REFERENCE = re.compile(
    rf"(?:{_MOVE}|到达|坐标|[（(])\s*{_COORDINATE_LABEL}"
    rf"{_UNLABELLED.pattern}(?=$|[\s,，。.!！；;、)）])"
)


class NavigationParameters(StrictModel):
    x: Coordinate
    y: Coordinate
    z: Coordinate
    walk_only: SkipJsonSchema[bool] = False
    radius: SkipJsonSchema[int] = Field(default=0, ge=0, le=3)


def parse_absolute_navigation(text: str) -> dict[str, int] | None:
    """Recognize a complete single command with three absolute block coordinates."""
    goal = _GOAL.fullmatch(text.strip())
    if goal is None:
        return None
    coordinates = goal[1].strip()
    if coordinates.startswith("(") and coordinates.endswith(")"):
        coordinates = coordinates[1:-1].strip()
    match = _LABELLED.fullmatch(coordinates) or _UNLABELLED.fullmatch(coordinates)
    if match is None:
        return None
    try:
        return NavigationParameters.model_validate(
            dict(zip(_AXES, map(int, match.groups()), strict=True))
        ).model_dump(exclude_defaults=True)
    except ValidationError:
        return None


def position_in_block(position: object, target: Mapping[str, Any]) -> bool:
    if not isinstance(position, Mapping):
        return False
    offset = []
    for axis in _AXES:
        actual, expected = position.get(axis), target.get(axis)
        if type(expected) is not int or type(actual) not in {int, float}:
            return False
        if isinstance(actual, float) and not math.isfinite(actual):
            return False
        offset.append(math.floor(actual) - expected)
    radius = target.get("radius", 0)
    return type(radius) is int and 0 <= radius <= 3 and math.hypot(*offset) <= radius


def format_block(target: Mapping[str, Any]) -> str:
    return " ".join(f"{axis.upper()} {target[axis]}" for axis in _AXES)


def has_other_block_reference(text: str, target: Mapping[str, Any]) -> bool:
    expected = tuple(target[axis] for axis in _AXES)
    return any(
        tuple(map(int, match.groups())) != expected
        for pattern in (_LABELLED, _BARE_REFERENCE)
        for match in pattern.finditer(text)
    )


def without_coordinate_references(text: str) -> str:
    """Remove coordinate numbers before interpreting a separate item quantity."""
    return _BARE_REFERENCE.sub(" ", _LABELLED.sub(" ", text))


async def navigate(context: SkillContext, params: NavigationParameters) -> SkillResult:
    target = params.model_dump(exclude_defaults=True)
    result = await context.scheduler.start("navigate_to", target, 30, context.generation)
    if result.status == "succeeded":
        if not position_in_block(result.data.get("position"), target):
            return SkillResult(status="failed", message="游戏端未确认到达指定方块。")
        result.message = (
            f"已到达 {format_block(target)} 附近。"
            if params.radius
            else f"已到达 {format_block(target)}。"
        )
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
