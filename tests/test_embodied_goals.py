"""Synthetic world observations, real registry schemas, no Minecraft connection."""

import pytest

from companion.agent import Agent
from companion.item_goal import plan_item_goal
from companion.mcdata import load_game_data
from companion.memory import Memory
from companion.mock import MockModel
from companion.scheduler import TaskScheduler
from companion.schemas import Decision
from companion.skills.catalog import create_registry
from tests.test_objectives import request
from tests.test_resource_planning import SimulatedWorld, make_agent
from tests.test_v3_cognitive import _ScanStubBridge


@pytest.mark.parametrize("found", [False, True])
async def test_observation_predicate_requires_coordinates_and_never_harvests(found):
    world = _ScanStubBridge(find_food=found)
    model = MockModel([Decision(tool="locate", arguments={"target": "food"}, reply="")])
    agent = Agent(world, model, create_registry(), TaskScheduler(world), Memory(None), "Steve")
    try:
        await agent.handle("Steve", "侦察一下附近的食物来源，告诉我位置", 0)
        plan = agent.last_plan
        assert [s.tool for s in plan.steps] == ["explore_area"] * (1 if found else 2)
        assert plan.model_calls == 1
        assert plan.termination == ("completed" if found else "blocked")
        assert ("X 9 Y 64 Z 5" in world.replies[-1]) == found
        assert all(probe["strategy"] == "surface" for probe in world.explored_calls)
        if not found:
            assert len({p["heading"] for p in world.explored_calls}) == 2
    finally:
        await agent.scheduler.close()


async def test_unsafe_survey_resumes_in_place_without_a_second_inference():
    world = _ScanStubBridge(find_food=True)
    world.snapshot.health = 6
    model = MockModel([Decision(tool="locate", arguments={"target": "food"}, reply="")])
    agent = Agent(world, model, create_registry(), TaskScheduler(world), Memory(None), "Steve")
    try:
        await agent.handle("Steve", "看看附近哪里有食物", 0)
        assert agent.help_needed.kind == "safety" and not world.explored_calls
        world.snapshot.health = 20
        await agent._background_tick()
        assert agent.last_plan.termination == "completed" and len(model.prompts) == 1
    finally:
        await agent.scheduler.close()


async def test_ore_dependency_recursion_with_reachable_raw_inputs():
    world = SimulatedWorld(resources=["spruce_log", "stone", "iron_ore"])
    agent = make_agent(world)
    agent.runner.model = MockModel([request({"raw_iron": 2})])
    try:
        await agent.handle("Steve", "采集两份粗铁", 0)
        assert agent.last_plan.target_verified and world.inv["raw_iron"] == 2
        assert world.inv["wooden_pickaxe"] == world.inv["stone_pickaxe"] == 1
        assert agent.last_plan.model_calls == 1
    finally:
        await agent.scheduler.close()


async def test_world_change_during_model_call_invalidates_proposed_collection():
    world = SimulatedWorld()
    world.snapshot.game_session = "first"

    class ChangingModel:
        async def decide(self, messages, *, tools):
            world.snapshot.game_session = "second"
            return request({"barrel": 1})

    agent = make_agent(world)
    agent.runner.model = ChangingModel()
    try:
        await agent.handle("Steve", "帮忙整理营地", 0)
        assert agent.last_plan.termination == "cancelled" and not world.inv
    finally:
        await agent.scheduler.close()


def test_routes_use_held_alternatives_and_do_not_dismantle_visible_storage():
    data = load_game_data()
    steps = plan_item_goal(data, "stick", 1, {"bamboo": 2}, ["oak_log"]).steps
    assert len(steps) == 1 and steps[0].needs == ("bamboo",)
    steps = plan_item_goal(data, "chest", 1, {}, ["chest", "birch_log"]).steps
    assert steps[0].item == "birch_log" and steps[-1].action == "craft"
    steps = plan_item_goal(
        data, "charcoal", 1, {"furnace": 1, "spruce_log": 1, "coal": 1}
    ).steps
    assert len(steps) == 1 and "spruce_log" in steps[0].needs
