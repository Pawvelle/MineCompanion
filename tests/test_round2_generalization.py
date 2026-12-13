"""Round 2 generalization, recovery, config wiring, and concurrency race tests.

All world states and integration skills (collect_block, craft_item, smelt_item,
give_item, eat_food, explore_area) in this suite are explicit test doubles
compliant with contracts/skill-protocol.md until feature/integration merges.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest

from companion.agent import Agent
from companion.config import load_settings
from companion.controller import ApplicationController
from companion.memory import Memory
from companion.mock import MockModel
from companion.registry import Skill, SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, SkillResult
from tests.test_agent_planning import CollectParams, SimulatedWorld, build_simulated_registry


def _d(tool: str | None = None, reply: str = "", cont: bool = False, **args) -> Decision:
    return Decision(tool=tool, reply=reply, arguments=args, continue_task=cont)


@pytest.mark.parametrize(
    ("request_text", "initial_inv", "resources", "expected_item", "expected_min", "deliver"),
    [
        ("帮我从零开始做一把石镐并拿给我", {}, ["oak_log", "stone"], "stone_pickaxe", 1, True),
        ("帮我制作两把木剑", {}, ["oak_log"], "wooden_sword", 2, False),
        ("帮我获取16个木板", {}, ["oak_log"], "oak_planks", 16, False),
        ("帮我制作一个工作台", {}, ["oak_log"], "crafting_table", 1, False),
        ("帮我获取8个圆石", {"wooden_pickaxe": 1}, ["stone"], "cobblestone", 8, False),
        (
            "帮我制作一个熔炉",
            {"wooden_pickaxe": 1, "crafting_table": 1},
            ["stone", "crafting_table"],
            "furnace",
            1,
            False,
        ),
        ("帮我做一个箱子", {}, ["oak_log"], "chest", 1, False),
        (
            "帮我做一把石斧",
            {"wooden_pickaxe": 1, "crafting_table": 1},
            ["oak_log", "stone", "crafting_table"],
            "stone_axe",
            1,
            False,
        ),
        ("帮我做4个火把", {"stick": 2}, ["coal_ore"], "torch", 4, False),
        ("帮我做3个梯子", {"oak_planks": 8}, ["oak_log"], "ladder", 3, False),
    ],
)
async def test_generalized_item_tasks_from_single_generic_agent(
    request_text, initial_inv, resources, expected_item, expected_min, deliver
):
    world = SimulatedWorld(inventory=initial_inv, resources=resources)
    registry = build_simulated_registry(world)
    # Turn 1 LLM simply confirms item-workflow intent; deterministic ItemGoalExecutor executes.
    model = MockModel([_d("craft_item", item=expected_item, count=expected_min)])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve", max_steps=10)
    await agent.handle("Steve", request_text, 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert agent.last_plan.model_calls == 1
    # Verify `follow` was dynamically filtered out during item tasks!
    assert '"follow"' not in model.prompts[0][0]["content"]
    if deliver:
        assert agent.last_plan.delivered is True
        assert world.inv.get(expected_item, 0) == 0
    else:
        assert world.inv.get(expected_item, 0) >= expected_min


async def test_alternative_birch_wood_fallback_when_oak_absent():
    world = SimulatedWorld(inventory={}, resources=["birch_log"])
    registry = build_simulated_registry(world)
    model = MockModel([_d("collect_block", block="birch_log", count=4)])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "帮我获取16个木板", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert world.inv.get("birch_planks", 0) >= 16


async def test_partial_collect_progress_loops_until_target_met():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["stone"])
    registry = build_simulated_registry(world)

    # Override collect_block so each call yields at most 1 cobblestone (simulating partial collect).
    async def partial_collect(context: SkillContext, params: CollectParams) -> SkillResult:
        world.inv["cobblestone"] = world.inv.get("cobblestone", 0) + 1
        return SkillResult(
            status="succeeded",
            message="采集到 1 个圆石",
            data={"collected": 1, "drop": "cobblestone"},
        )

    registry.skills["collect_block"] = Skill(
        "collect_block", "部分采集", CollectParams, partial_collect, 30, True, "scheduler"
    )
    model = MockModel([_d("collect_block", block="stone", count=3)])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "帮我获取3个圆石", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert world.inv.get("cobblestone") == 3
    assert agent.last_plan.skill_calls == 3


async def test_transient_collect_failure_recovers_via_explore():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["oak_log"])
    registry = build_simulated_registry(world)
    model = MockModel([_d("collect_block", block="stone", count=3)])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "帮我挖3个圆石", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert any(s.tool == "explore_area" for s in agent.last_plan.steps)
    assert world.inv.get("cobblestone") == 3


async def test_query_question_not_mistaken_for_craft_task():
    world = SimulatedWorld(inventory={"stone_pickaxe": 1}, resources=["stone"])
    registry = build_simulated_registry(world)
    model = MockModel([_d("get_state")])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "查一下你有没有石镐？", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.target_item is None
    assert world.replies[-1] == "我包里有 1 把石镐。"
    assert world.inv == {"stone_pickaxe": 1}
    assert [step.tool for step in agent.last_plan.steps] == ["get_state"]
    assert "stone_pickaxe" not in world.replies[-1]


async def test_mid_task_stop_disconnect_and_new_task_override():
    world = SimulatedWorld(inventory={}, resources=["oak_log", "stone"])
    registry = build_simulated_registry(world)

    # Inject each interruption only after the corresponding mock decision was consumed.
    collecting = asyncio.Event()

    async def slow_collect(context: SkillContext, params: CollectParams) -> SkillResult:
        collecting.set()
        await asyncio.sleep(0.03)
        if context.generation != context.scheduler.generation:
            return SkillResult(status="cancelled", message="已取消")
        world.inv["oak_log"] = world.inv.get("oak_log", 0) + params.count
        return SkillResult(status="succeeded", data={"collected": params.count})

    registry.skills["collect_block"] = Skill(
        "collect_block", "慢速采集", CollectParams, slow_collect, 30, True, "scheduler"
    )

    # 1) !stop mid deterministic execution aborts immediately.
    sched = TaskScheduler(world)
    model = MockModel([_d("collect_block", block="oak_log", count=3)])
    agent = Agent(world, model, registry, sched, Memory(None), "Steve")
    t1 = asyncio.create_task(agent.handle("Steve", "帮我做一把石镐", 0))
    await asyncio.wait_for(collecting.wait(), timeout=5)
    await agent.handle("Steve", "!stop", 0)
    await t1
    assert agent.last_plan is not None and agent.last_plan.termination == "cancelled"

    # 2) Disconnect mid-plan aborts immediately.
    world2 = SimulatedWorld(inventory={}, resources=["oak_log", "stone"])
    reg2 = build_simulated_registry(world2)
    reg2.skills["collect_block"] = registry.skills["collect_block"]
    sched2 = TaskScheduler(world2)
    agent2 = Agent(
        world2,
        MockModel([_d("collect_block", block="oak_log", count=3)]),
        reg2,
        sched2,
        Memory(None),
        "Steve",
    )
    collecting.clear()
    t2 = asyncio.create_task(agent2.handle("Steve", "帮我做一把石镐", 0))
    await asyncio.wait_for(collecting.wait(), timeout=5)
    world2.snapshot.connected = False
    await agent2._invalidate()
    await t2
    assert agent2.last_plan is not None and agent2.last_plan.termination == "cancelled"

    # 3) New owner task overrides in-progress plan cleanly.
    world3 = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["oak_log", "stone"])
    reg3 = build_simulated_registry(world3)
    reg3.skills["collect_block"] = Skill(
        "collect_block",
        "慢速采集",
        CollectParams,
        lambda ctx, p: slow_collect(ctx, p),
        30,
        True,
        "scheduler",
    )
    sched3 = TaskScheduler(world3)
    agent3 = Agent(
        world3,
        MockModel(
            [
                _d("collect_block", block="oak_log", count=3),
                _d("get_state"),
            ]
        ),
        reg3,
        sched3,
        Memory(None),
        "Steve",
    )
    collecting.clear()
    old_task = asyncio.create_task(agent3.handle("Steve", "帮我做一把石镐", 0))
    await asyncio.wait_for(collecting.wait(), timeout=5)
    await agent3.handle("Steve", "查一下状态", 0)
    await old_task
    assert any("X 0.0" in r for r in world3.replies)


async def test_controller_wires_config_agent_settings(monkeypatch, tmp_path):
    world = SimulatedWorld(inventory={}, resources=["oak_log"])
    captured_agents = []
    orig_init = Agent.__init__

    def spy_init(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        captured_agents.append(self)

    monkeypatch.setattr(Agent, "__init__", spy_init)

    @asynccontextmanager
    async def fake_provider(config):
        yield MockModel()

    @asynccontextmanager
    async def fake_bridge(settings, key_env, *, on_device_login):
        yield world

    async def fake_wait_game(game, timeout):
        return None

    monkeypatch.setattr("companion.controller.model_provider", fake_provider)
    monkeypatch.setattr("companion.controller.bridge", fake_bridge)
    monkeypatch.setattr("companion.controller.wait_game", fake_wait_game)

    config = load_settings(
        "lite",
        None,
        {
            "provider": "api",
            "game": {"port": 25565, "owner_username": "Steve"},
            "memory_path": str(tmp_path / "mem.json"),
            "agent": {
                "max_steps": 14,
                "context_max_chars": 6000,
                "eat_threshold": 14.0,
                "persona": {"name": "小伴", "style": "concise", "owner_title": "队长"},
            },
        },
    )
    controller = ApplicationController()
    try:
        await controller.start(config)
        await controller.wait_until_ready()
        assert len(captured_agents) == 1
        ag = captured_agents[0]
        assert ag.max_steps == 14
        assert ag.context_builder.max_chars == 6000
        assert ag.survival is not None and ag.survival.config.eat_threshold == 14.0
        assert ag.persona is not None and ag.persona.name == "小伴"
    finally:
        await controller.stop_agent()
