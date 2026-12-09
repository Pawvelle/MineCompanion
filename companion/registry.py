"""Register allowlisted skills and validate parameters at the execution boundary."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pydantic import ValidationError

from .client import GameClient, GameError
from .scheduler import TaskScheduler
from .schemas import SkillResult, StrictModel


@dataclass(frozen=True)
class SkillContext:
    game: GameClient
    scheduler: TaskScheduler
    player: str
    owner: bool
    generation: int


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    parameters: type[StrictModel]
    execute: Callable[[SkillContext, StrictModel], Awaitable[SkillResult]]
    timeout: float
    owner_only: bool
    cancellation: str


class SkillRegistry:
    def __init__(self):
        self.skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        if skill.name in self.skills:
            raise ValueError(f"技能名称重复：{skill.name}")
        self.skills[skill.name] = skill

    def catalog(self) -> list[dict]:
        return [
            {
                "name": skill.name,
                "description": skill.description,
                "parameters": skill.parameters.model_json_schema(),
                "owner_only": skill.owner_only,
            }
            for skill in self.skills.values()
        ]

    async def run(self, name: str, arguments: dict, context: SkillContext) -> SkillResult:
        skill = self.skills.get(name)
        if not skill:
            return SkillResult(status="failed", message="该技能未注册。")
        if skill.owner_only and not context.owner:
            return SkillResult(status="failed", message="只有授权玩家可以下达动作指令。")
        if context.generation != context.scheduler.generation:
            return SkillResult(status="cancelled", message="指令已失效。")
        try:
            parameters = skill.parameters.model_validate(arguments)
        except ValidationError:
            return SkillResult(status="failed", message="技能参数无效。")
        try:
            async with asyncio.timeout(skill.timeout):
                return SkillResult.model_validate(await skill.execute(context, parameters))
        except TimeoutError:
            data: dict = {}
            if skill.cancellation == "scheduler":
                generation_before = context.scheduler.generation
                await context.scheduler.stop()
                if context.scheduler.generation == generation_before + 1:
                    data["stop_generation"] = context.scheduler.generation
            return SkillResult(status="timed_out", message="技能执行超时。", data=data)
        except GameError as exc:
            return SkillResult(status="failed", message=str(exc))
