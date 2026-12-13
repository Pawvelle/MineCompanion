"""Private workbench capability, deliberately absent from the conversational model catalog."""

from pydantic import Field

from ..architect.terrain_states import transition
from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel


class Batch(StrictModel):
    plan: str = Field(pattern="^[0-9a-f]{64}$")
    bounds: list[int] = Field(min_length=6, max_length=6)
    changes: list[tuple[int, int, int, str, str]] = Field(min_length=1, max_length=256)


async def apply_batch(context: SkillContext, params: Batch) -> SkillResult:
    context.check_cancelled()
    x, y, z, a, b, c = params.bounds
    palette = getattr(context.game, "materials", frozenset())
    if any(
        not (x <= i <= a and y <= j <= b and z <= k <= c and transition(old, new, palette))
        for i, j, k, old, new in params.changes
    ):
        return SkillResult(status="failed", message="批次越界或包含不允许的替换")
    return await context.scheduler.start(
        "architect_batch", params.model_dump(), 10, context.generation
    )


def register(registry: SkillRegistry) -> None:
    registry.register(
        Skill(
            "architect_batch",
            "提交已授权的本地建筑批次",
            Batch,
            apply_batch,
            timeout=12,
            owner_only=True,
            cancellation="scheduler",
        )
    )
