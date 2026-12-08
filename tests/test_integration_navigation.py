import asyncio
import json

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.registry import SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, NearbyEntity, Resource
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
