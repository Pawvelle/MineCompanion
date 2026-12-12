"""Register allowlisted skills and validate parameters at the execution boundary."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pydantic import ValidationError

from .client import GameClient, GameError
from .scheduler import ActionOwner, TaskScheduler
from .schemas import SkillResult, StrictModel

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class SkillContext:
    game: GameClient
    scheduler: TaskScheduler
    player: str
    owner: bool
    generation: int

    def is_cancelled(self) -> bool:
        return not self.scheduler.is_current(self.generation)

    def check_cancelled(self) -> None:
        if self.is_cancelled():
            raise asyncio.CancelledError("任务代际已失效")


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

    def resolve(self, name: str) -> Skill | None:
        skill = self.skills.get(name)
        if skill is not None:
            return skill
        lowered = name.strip().lower()
        for key, candidate in self.skills.items():
            if key.lower() == lowered:
                return candidate
        return None

    async def run(self, name: str, arguments: dict, context: SkillContext) -> SkillResult:
        skill = self.resolve(name)
        if not skill:
            return SkillResult(status="failed", message=f"该技能未注册：{name}。")
        if skill.owner_only and not context.owner:
            return SkillResult(status="failed", message="只有授权玩家可以下达动作指令。")
        if context.is_cancelled():
            return SkillResult(status="cancelled", message="指令已失效。")
        try:
            parameters = skill.parameters.model_validate(arguments)
        except ValidationError as exc:
            fields = ", ".join(
                ".".join(map(str, err["loc"])) or "arguments"
                for err in exc.errors(include_input=False)
            )
            return SkillResult(
                status="failed",
                message=(
                    f"技能参数无效（字段 {fields} 不符合 schema，"
                    "请按参数类型与范围修正或省略可选字段）。"
                ),
            )

        scheduler = context.scheduler
        action_owner = ActionOwner()
        try:
            async with asyncio.timeout(skill.timeout):
                result = SkillResult.model_validate(
                    await scheduler.run_for_generation(
                        context.generation, skill.execute(context, parameters), owner=action_owner
                    )
                )
            if context.is_cancelled() and not (
                name == "stop" and result.data.get("stop_generation") == scheduler.generation
            ):
                return SkillResult(status="cancelled", message="指令已失效。")
            return result
        except TimeoutError:
            action_owner.valid = False
            if context.is_cancelled():
                return SkillResult(status="cancelled", message="指令已失效。")
            if skill.cancellation != "scheduler":
                return SkillResult(status="timed_out", message="技能执行超时。")
            applied, cancel_result = await scheduler.cancel_for_timeout(
                context.generation, owner=action_owner
            )
            if not applied:
                return SkillResult(status="cancelled", message="指令已失效。")
            message = "技能执行超时。"
            if not cancel_result.data["cancel_confirmed"]:
                message = "技能执行超时，但游戏端尚未确认动作停止。"
            return SkillResult(status="timed_out", message=message, data=cancel_result.data)
        except asyncio.CancelledError:
            caller = asyncio.current_task()
            if context.is_cancelled() and caller is not None and not caller.cancelling():
                return SkillResult(status="cancelled", message="指令已失效。")
            raise
        except Exception as exc:
            action_owner.valid = False
            if isinstance(exc, GameError):
                message = str(exc)
            else:
                LOGGER.exception("技能 %s 执行异常", name)
                message = f"技能执行异常：{exc}"
            if (
                skill.cancellation == "scheduler"
                and scheduler.active_generation == context.generation
            ):
                cleanup = await scheduler.cancel_active_for(context.generation, owner=action_owner)
                if not cleanup.data.get("cancel_confirmed") and not context.is_cancelled():
                    message += " 游戏端尚未确认动作停止。"
            return SkillResult(status="failed", message=message)
        finally:
            action_owner.valid = False
