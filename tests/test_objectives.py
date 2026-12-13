"""Behavioral contracts with simulated skills and scripted model responses."""

import pytest
from pydantic import ValidationError

from companion.context import select_memory
from companion.mcdata import load_game_data
from companion.mock import MockModel
from companion.objectives import InventoryObjective
from companion.schemas import Decision
from tests.test_resource_planning import SimulatedWorld, make_agent


def request(items, **flags):
    return Decision(tool="obtain", arguments={"items": items, **flags}, reply="")


@pytest.mark.parametrize("items", [{}, {"stick": True}, {"stick": 65}, {"x": -2}, {"x": 1.0}])
def test_invalid_counts_rejected(items):
    with pytest.raises(ValidationError):
        InventoryObjective(items=items)


async def test_semantic_targets_outside_aliases_and_relative_quantity():
    world = SimulatedWorld(inventory={"bowl": 4}, resources=["birch_log"])
    agent = make_agent(world)
    agent.runner.model = MockModel([request({"minecraft:bowl": 4, "barrel": 1}, additional=True)])
    try:
        await agent.handle("Steve", "餐具和储物容器都再添一点", 0)
        plan = agent.last_plan
        assert plan.model_calls == 1 and plan.target_verified
        assert world.inv["bowl"] == 8 and world.inv["barrel"] == 1
        assert all(s.tool != "obtain" for s in plan.steps)
    finally:
        await agent.scheduler.close()


async def test_unknown_member_cannot_commit_prefix_or_retry_forever():
    world = SimulatedWorld()
    agent = make_agent(world)
    agent.runner.model = MockModel([request({"chest": 1, "invented": 1})] * 3)
    try:
        await agent.handle("Steve", "备好这些", 0)
        assert not world.inv and not agent.last_plan.steps
        assert agent.last_plan.model_calls == 2 and agent.last_plan.termination == "blocked"
    finally:
        await agent.scheduler.close()


async def test_read_only_recipe_reports_batches_and_never_crafts():
    world = SimulatedWorld()
    agent = make_agent(world)
    agent.runner.model = MockModel(
        [Decision(tool="recipe", arguments={"item": "ladder", "count": 4}, reply="")]
    )
    try:
        await agent.handle("Steve", "如果要四架梯子，怎么做？", 0)
        assert not world.inv and "14" in world.replies[-1] and "6" in world.replies[-1]
    finally:
        await agent.scheduler.close()


async def test_visitor_cannot_set_objectives():
    world = SimulatedWorld()
    agent = make_agent(world)
    agent.runner.model = MockModel([request({"chest": 1})])
    try:
        await agent.handle("Visitor", "备齐这些", 0)
        assert not world.inv and not agent.plan_history[-1].steps
    finally:
        await agent.scheduler.close()


async def test_prompt_recalls_only_scoped_data_as_history():
    agent = make_agent(SimulatedWorld())
    agent.memory.remember("Steve", "刚才的选择", "在营地见")
    agent.memory.remember("Alex", "错误玩家", "无关")
    agent.memory.remember_place("营地", {"x": 1, "y": 2, "z": 3})
    agent.memory.record_failure_lesson("去营地", "道路受阻")
    try:
        await agent.handle("Steve", "营地附近景色如何", 0)
        system, user = agent.runner.model.prompts[0]
        assert "在营地见" in user["content"] and "在营地见" not in system["content"]
        assert "道路受阻" in user["content"] and "错误玩家" not in user["content"]
        snapshot = agent.memory.snapshot_for("Alex", "营地")
        assert "道路受阻" not in str(select_memory(snapshot, "营地", "Alex", False))
    finally:
        await agent.scheduler.close()


def test_namespaced_duplicates_do_not_overwrite():
    objective = InventoryObjective(items={"bowl": 1, "minecraft:bowl": 2})
    with pytest.raises(ValueError):
        objective.bind(load_game_data(), SimulatedWorld().snapshot)


async def test_local_constrained_decoder_selects_tool_before_reply():
    import json

    import httpx

    from companion.models import LocalProvider

    async def handler(request):
        schema = json.loads(request.content)["response_format"]["json_schema"]["schema"]
        assert list(schema["properties"])[:2] == ["tool", "arguments"]
        content = json.dumps({"tool": None, "arguments": {}, "reply": "hi"})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    async with httpx.AsyncClient(
        base_url="http://mock.invalid/", transport=httpx.MockTransport(handler)
    ) as http:
        assert (await LocalProvider(http).decide([])).reply == "hi"


@pytest.mark.parametrize("deliver", [True, False])
async def test_transfer_scope_and_actual_yields(deliver):
    world = SimulatedWorld(confirmed_delivery=True)
    agent = make_agent(world)
    agent.runner.model = MockModel([request({"stick": 2}, deliver=deliver)])
    try:
        goal = "做两根木棍交给我" if deliver else "给我备两根木棍，放你包里"
        await agent.handle("Steve", goal, 0)
        assert agent.last_plan.delivered == deliver
        assert world.inv["stick"] == (2 if deliver else 4)
        assert str(2 if deliver else 4) in world.replies[-1]
    finally:
        await agent.scheduler.close()


async def test_model_cannot_grant_itself_handoff_without_owner_cue():
    world = SimulatedWorld(inventory={"stick": 5})
    agent = make_agent(world)
    agent.runner.model = MockModel([request({"stick": 2}, deliver=True)] * 2)
    try:
        await agent.handle("Steve", "备好木棍", 0)
        assert agent.last_plan.termination == "blocked"
        assert not agent.last_plan.steps and world.inv["stick"] == 5
    finally:
        await agent.scheduler.close()


async def test_read_only_local_advice_uses_catalog_feedback_once():
    world = SimulatedWorld()
    agent = make_agent(world)
    model = MockModel(
        [
            Decision(tool=None, arguments={}, reply="只用沙子就能做箱子。"),
            Decision(tool=None, arguments={}, reply="还得准备木板。"),
        ]
    )
    model.local = True
    agent.runner.model = model
    try:
        await agent.handle("Steve", "假如我只有沙子，怎么做箱子？", 0)
        assert not world.inv and len(model.prompts) == 2
        assert "× 8" in model.prompts[1][1]["content"]
        assert "还得准备木板" in world.replies[-1]
    finally:
        await agent.scheduler.close()


async def test_recipe_lookup_is_not_an_acquisition_receipt():
    world = SimulatedWorld()
    agent = make_agent(world)
    agent.runner.model = MockModel(
        [
            Decision(tool="recipe", arguments={"item": "chest"}, reply=""),
            request({"chest": 1}),
        ]
    )
    try:
        await agent.handle("Steve", "请帮我从零开始做一个箱子", 0)
        assert agent.last_plan.model_calls == 2 and world.inv["chest"] == 1
    finally:
        await agent.scheduler.close()
