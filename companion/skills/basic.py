"""Built-in follow, stop and state skills. All movement goes through the scheduler."""

from pydantic import Field

from ..registry import Skill, SkillContext, SkillRegistry
from ..schemas import SkillResult, StrictModel


class FollowParameters(StrictModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")


class NoParameters(StrictModel):
    pass


async def follow(context: SkillContext, parameters: FollowParameters) -> SkillResult:
    result = await context.scheduler.start(
        "follow",
        {"player": parameters.player},
        1800,
        context.generation,
        continuous=True,
    )
    if result.status == "running" and not result.message:
        result.message = f"已开始跟随 {parameters.player}。"
    return result


async def stop(context: SkillContext, _: NoParameters) -> SkillResult:
    generation_before = context.scheduler.generation
    result = await context.scheduler.stop()
    # Stamp only the stop that solely advanced generation. A concurrent external
    # stop or preempt leaves the result unmarked so the planner drops it.
    if context.scheduler.generation == generation_before + 1:
        result.data["stop_generation"] = context.scheduler.generation
    return result


async def get_state(context: SkillContext, _: NoParameters) -> SkillResult:
    state = await context.game.state()
    if not state.connected:
        return SkillResult(status="failed", message="机器人当前未连接到世界。")
    position = state.position
    location = (
        " ".join(f"{axis.upper()} {position[axis]:.1f}" for axis in "xyz")
        if position
        else "尚未获得坐标"
    )
    inventory = "、".join(f"{item['name']}×{item['count']}" for item in state.inventory[:8])
    inventory_label = "库存（前八项）" if len(state.inventory) > 8 else "库存"
    action = state.action.name if state.action else "空闲"
    message = (
        f"{location}；生命 {state.health}，饥饿 {state.food}；"
        f"{inventory_label} {inventory or '空'}；任务 {action}。"
    )
    return SkillResult(status="succeeded", message=message, data=state.model_dump())


def basic_registry() -> SkillRegistry:
    registry = SkillRegistry()
    registry.register(
        Skill(
            "follow",
            "持续跟随指定玩家；跟随我时使用发言者的用户名",
            FollowParameters,
            follow,
            15,
            True,
            "scheduler",
        )
    )
    registry.register(
        Skill(
            "stop",
            "停止当前跟随或移动并留在原地。玩家要求停下、等待、休息或结束当前动作时使用；"
            "询问和假设时不要使用",
            NoParameters,
            stop,
            15,
            True,
            "scheduler",
        )
    )
    registry.register(
        Skill(
            "get_state",
            "读取机器人真实坐标、生命、饥饿、库存和任务",
            NoParameters,
            get_state,
            10,
            False,
            "read-only",
        )
    )
    return registry
