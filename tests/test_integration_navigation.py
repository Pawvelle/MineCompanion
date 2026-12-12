import asyncio
import json

import pytest

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.registry import Skill, SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, NearbyEntity, Resource, SkillResult, StrictModel
from companion.skills.catalog import create_registry

TARGET = {"x": 7, "y": 64, "z": -4}


async def test_navigation_returns_confirmed_position_and_rejects_invalid_request():
    game = MockBridge()
    scheduler = TaskScheduler(game)
    registry = create_registry()
    owner = SkillContext(game, scheduler, "Steve", True, 0)
    guest = SkillContext(game, scheduler, "Alex", False, 0)
    assert (await registry.run("navigate_to", TARGET, guest)).status == "failed"
    assert (await registry.run("navigate_to", {**TARGET, "x": True}, owner)).status == "failed"
    result = await registry.run("navigate_to", TARGET, owner)
    assert result.status == "succeeded"
    assert result.data["position"] == TARGET == (await game.state()).position


async def test_navigation_can_be_cancelled_and_old_generation_cannot_restart():
    game = MockBridge(navigation_delay=5)
    scheduler = TaskScheduler(game)
    registry = create_registry()
    context = SkillContext(game, scheduler, "Steve", True, 0)
    task = asyncio.create_task(registry.run("navigate_to", TARGET, context))
    async with asyncio.timeout(5):
        while not game.snapshot.action:
            await asyncio.sleep(0.01)
    assert (await scheduler.stop()).status == "cancelled"
    assert (await task).status == "cancelled"
    assert (await registry.run("navigate_to", TARGET, context)).status == "cancelled"
    assert game.snapshot.position != TARGET


async def test_navigation_timeout_leaves_position_and_resource_available():
    game = MockBridge(navigation_delay=10)
    scheduler = TaskScheduler(game)
    result = await scheduler.start("navigate_to", TARGET, 0.02, 0)
    assert result.status == "timed_out"
    assert scheduler.active is None and game.snapshot.position != TARGET


async def test_successful_step_can_continue_using_actual_result_and_inventory():
    game = MockBridge()
    game.snapshot.inventory = [{"name": "oak_log", "count": 2}, {"name": "oak_log", "count": 3}]
    position = {"x": 1.0, "y": 63.0, "z": 2.0}
    game.snapshot.resources = [Resource(name="iron_ore", position=position)]
    game.snapshot.entities = [
        NearbyEntity(name="zombie", distance=3.0, position=position, threat=True)
    ]
    model = MockModel(
        [
            Decision(reply="", tool="navigate_to", arguments=TARGET, continue_task=True),
            Decision(reply="", tool="get_state", arguments={}),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "走到指定地点，然后告诉我位置。", 0)
    initial = json.loads(model.prompts[0][0]["content"].split("游戏观察：")[1])
    assert initial["state"]["inventory"] == [{"name": "oak_log", "count": 5}]
    assert initial["state"]["resources"][0]["name"] == "iron_ore"
    assert initial["state"]["entities"][0]["threat"] is True
    assert '"status":"succeeded"' in model.prompts[1][-1]["content"]
    assert "X 7.0" in game.replies[-1]


async def test_verified_absolute_goal_ignores_unnecessary_continue_task():
    game = MockBridge()
    model = MockModel(
        [
            Decision(reply="", tool="navigate_to", arguments=TARGET, continue_task=True),
            Decision(reply="", tool="follow", arguments={"player": "Steve"}),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "请走到绝对方块坐标 X 7、Y 64、Z -4。", 0)
        assert len(model.prompts) == 1
        assert [action.name for action in game.actions.values()] == ["navigate_to"]
        assert game.snapshot.position == TARGET
        assert game.snapshot.action is None
        assert game.replies == ["已到达 X 7 Y 64 Z -4。"]
    finally:
        await scheduler.close()


async def test_absolute_goal_rejects_wrong_tool_and_target_without_submitting_either():
    game = MockBridge()
    model = MockModel(
        [
            Decision(reply="", tool="follow", arguments={"player": "Steve"}),
            Decision(reply="", tool="navigate_to", arguments={**TARGET, "x": 28}),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "请前往坐标 X=7, Y=64, Z=-4。", 0)
        assert len(model.prompts) == 2
        assert game.actions == {}
        assert agent.last_plan.termination == "blocked"
        assert "X 7 Y 64 Z -4" in game.replies[-1]
    finally:
        await scheduler.close()


async def test_explicit_coordinates_with_a_followup_still_run_both_steps():
    game = MockBridge()
    model = MockModel(
        [
            Decision(reply="", tool="navigate_to", arguments=TARGET, continue_task=True),
            Decision(reply="", tool="navigate_to", arguments={**TARGET, "x": 12}),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "走到 X 7 Y 64 Z -4，然后再去 X 12 Y 64 Z -4。", 0)
        assert [action.data["position"]["x"] for action in game.actions.values()] == [7, 12]
        assert len(model.prompts) == 2
        assert game.snapshot.action is None
        assert game.snapshot.position == {**TARGET, "x": 12}
    finally:
        await scheduler.close()


@pytest.mark.parametrize("coordinates", ["X 7 Y 64 Z -4", "7 64 -4", "(7, 64, -4)"])
async def test_compound_navigation_then_gather_executes_verified_collection(coordinates):
    class CollectParameters(StrictModel):
        block: str
        count: int

    async def collect(context, parameters):
        if (await context.game.state()).position != TARGET:
            return SkillResult(status="failed", message="尚未到采集位置。")
        game.snapshot.inventory = [{"name": parameters.block, "count": parameters.count}]
        return SkillResult(status="succeeded", data={"collected": parameters.count})

    game = MockBridge()
    registry = create_registry()
    registry.skills["collect_block"] = Skill(
        "collect_block", "测试采集", CollectParameters, collect, 5, True, "scheduler"
    )
    model = MockModel(
        [
            Decision(reply="", tool="navigate_to", arguments=TARGET, continue_task=True),
            Decision(reply="", tool="collect_block", arguments={"block": "oak_log", "count": 2}),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", f"走到 {coordinates}，然后采集2个橡木原木。", 0)
        assert agent.last_plan.target_count == 2
        assert [step.tool for step in agent.last_plan.steps] == ["navigate_to", "collect_block"]
        assert game.snapshot.position == TARGET
        assert game.snapshot.action is None
        assert game.snapshot.inventory == [{"name": "oak_log", "count": 2}]
        assert "2 个橡木原木已经准备好了" in game.replies[-1]
    finally:
        await scheduler.close()
