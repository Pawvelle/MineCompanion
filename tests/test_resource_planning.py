"""Agent integration with synthetic terrain, scripted model, and 26.1 recipes."""

from dataclasses import replace

import pytest

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockModel
from companion.registry import Skill
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, SkillResult
from companion.skills.explore import ExploreAreaParameters
from companion.skills.navigation import NavigationParameters
from tests.test_agent_planning import SimulatedWorld, build_simulated_registry

REQUEST = "帮我采集制作一个石斧和石稿"


def make_agent(world, steps=28):
    model = MockModel([Decision(tool=None, arguments={}, reply="我还缺圆石。")])
    return Agent(
        world,
        model,
        build_simulated_registry(world),
        TaskScheduler(world),
        Memory(None),
        "Steve",
        max_steps=steps,
    )


@pytest.mark.parametrize("wood", ["oak", "birch", "spruce"])
async def test_combined_goal_uses_one_tool_and_six_stone(wood):
    world = SimulatedWorld(resources=[f"{wood}_log", "stone"])
    agent = make_agent(world)
    try:
        await agent.handle("Steve", REQUEST, 0)
        plan = agent.last_plan
        assert plan.termination == "completed" and plan.target_verified
        assert world.inv["stone_axe"] == world.inv["stone_pickaxe"] == 1
        assert world.inv["wooden_pickaxe"] == 1
        assert plan.model_calls == 1 and not plan.help
        assert [step.arguments for step in plan.steps if step.tool == "collect_block"] == [
            {"block": f"{wood}_log", "count": 3},
            {"block": "stone", "count": 6},
        ]
        assert "石斧" in world.replies[-1] and "石镐" in world.replies[-1]
    finally:
        await agent.scheduler.close()


async def test_existing_tools_and_per_item_counts_with_confirmed_delivery():
    world = SimulatedWorld(
        inventory={"iron_pickaxe": 1, "stick": 6, "cobblestone": 4},
        resources=["stone", "crafting_table"],
        confirmed_delivery=True,
    )
    agent = make_agent(world)
    try:
        await agent.handle("Steve", "帮我做两把石斧和一把石镐拿给我", 0)
        plan = agent.last_plan
        assert plan.delivered and plan.receipt_confirmed
        assert [step.arguments["count"] for step in plan.steps if step.tool == "give_item"] == [
            2,
            1,
        ]
        assert [step.arguments for step in plan.steps if step.tool == "collect_block"] == [
            {"block": "stone", "count": 5}
        ]
        assert world.inv == {"iron_pickaxe": 1}
    finally:
        await agent.scheduler.close()


def terrain(agent, world, found_on):
    """Use production argument validation, but only synthetic movement and discoveries."""
    calls = []

    async def search(context, params):
        calls.append(params)
        assert "wooden_pickaxe" in world.inv
        start = world.snapshot.position.copy()
        pos = dict(start)
        if params.strategy == "stairs":
            pos["y"] -= 1
        pos["x"] += 1 if params.strategy == "stairs" else 8
        world.snapshot.position = pos
        found = len(calls) == found_on
        if found:
            world.world_blocks.append("stone")
        return SkillResult(
            status="succeeded",
            data={
                "position": pos,
                "trail": [start, pos],
                "found_target": found,
                "heading": params.heading,
            },
        )

    async def navigate(context, params):
        world.snapshot.position = {"x": params.x, "y": params.y, "z": params.z}
        return SkillResult(status="succeeded", data={"position": world.snapshot.position})

    agent.registry.skills["explore_area"] = Skill(
        "explore_area", "模拟探索", ExploreAreaParameters, search, 10, True, "scheduler"
    )
    agent.registry.register(
        Skill("navigate_to", "模拟导航", NavigationParameters, navigate, 10, True, "scheduler")
    )
    return calls


@pytest.mark.parametrize("found_on", [2, 5])
async def test_unseen_stone_quarry_recovery_and_safe_exit(found_on):
    world = SimulatedWorld(resources=["oak_log"])
    agent = make_agent(world)
    calls = terrain(agent, world, found_on)
    try:
        await agent.handle("Steve", REQUEST, 0)
        assert agent.last_plan.termination == "completed"
        assert len(calls) == found_on
        assert calls[0].strategy == "surface" and calls[1].strategy == "stairs"
        assert sum(p.strategy == "stairs" for p in calls) <= 2
        assert world.snapshot.position["y"] == 64
        assert world.inv["stone_axe"] == world.inv["stone_pickaxe"] == 1
    finally:
        await agent.scheduler.close()


async def test_broken_tool_rebuild_before_any_exploration_and_partial_drops():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1, "oak_log": 4}, resources=["stone"])
    agent = make_agent(world)
    skill = agent.registry.skills["collect_block"]
    attempts = []

    async def collect(context, params):
        attempts.append(params.count)
        assert world.inv.get("wooden_pickaxe")
        if len(attempts) == 1:
            del world.inv["wooden_pickaxe"]
            return SkillResult(status="failed", data={"tool_broken": True})
        world.inv["cobblestone"] = world.inv.get("cobblestone", 0) + min(2, params.count)
        return SkillResult(status="succeeded", data={"collected": params.count})

    agent.registry.skills["collect_block"] = replace(skill, execute=collect)
    try:
        await agent.handle("Steve", REQUEST, 0)
        assert agent.last_plan.termination == "completed"
        assert attempts == [6, 6, 4, 2]
        assert all(step.tool != "explore_area" for step in agent.last_plan.steps)
    finally:
        await agent.scheduler.close()


async def test_exhausted_sites_ask_for_directions_and_resume_on_real_supply():
    world = SimulatedWorld(resources=["oak_log"])
    agent = make_agent(world)
    calls = terrain(agent, world, None)
    try:
        await agent.handle("Steve", REQUEST, 0)
        plan = agent.last_plan
        assert plan.termination == "waiting_for_player"
        assert plan.help.kind == "mine" and plan.help.count == 6
        assert "岩壁" in world.replies[-1] and "给我" not in world.replies[-1]
        assert len(calls) == 6 and sum(c.strategy == "stairs" for c in calls) == 2
        world.inv["cobblestone"] = 5
        await agent._background_tick()
        assert agent.paused_task.plan is plan
        world.inv["cobblestone"] = 6
        await agent._background_tick()
        assert agent.last_plan.goal_id == plan.goal_id
        assert agent.last_plan.termination == "completed" and not agent.paused_task
        assert world.inv["stone_axe"] == world.inv["stone_pickaxe"] == 1
    finally:
        await agent.scheduler.close()


@pytest.mark.parametrize(
    "text,item",
    [
        ("从零开始制作一个石稿", "stone_pickaxe"),
        ("然后用木搞去挖石头", "cobblestone"),
        ("你自己合成木稿去挖", "wooden_pickaxe"),
    ],
)
async def test_tool_typo_and_intent(text, item):
    world = SimulatedWorld(resources=["oak_log", "stone"])
    agent = make_agent(world)
    try:
        await agent.handle("Steve", text, 0)
        assert world.inv[item] == 1 and agent.last_plan.target_verified
    finally:
        await agent.scheduler.close()


async def test_no_execution_for_visitor_or_hypothetical():
    for player, text in [("Other", REQUEST), ("Steve", "如果我让你做石斧和石镐，你会怎么做？")]:
        world = SimulatedWorld()
        agent = make_agent(world)
        try:
            await agent.handle(player, text, 0)
            assert not world.inv and (agent.last_plan is None or not agent.last_plan.batch)
        finally:
            await agent.scheduler.close()


async def test_owner_tool_suggestion_resumes_batch_instead_of_replacing_it():
    world = SimulatedWorld(resources=["oak_log"])
    agent = make_agent(world)
    calls = terrain(agent, world, 7)
    try:
        await agent.handle("Steve", REQUEST, 0)
        previous = agent.last_plan
        assert previous.help.kind == "mine" and len(calls) == 6
        await agent.handle("Steve", "你自己合成木稿去挖", agent.scheduler.generation)
        assert agent.last_plan.goal_id == previous.goal_id
        assert agent.last_plan.termination == "completed"
        assert len(calls) == 7 and calls[-1].strategy == "surface"
        assert world.inv["stone_axe"] == world.inv["stone_pickaxe"] == 1
        assert world.inv["wooden_pickaxe"] == 1
    finally:
        await agent.scheduler.close()


async def test_batch_budget_partial_goal_is_not_completion():
    for limit, expected in [(7, "budget_exhausted"), (8, "completed")]:
        world = SimulatedWorld()
        agent = make_agent(world, limit)
        try:
            await agent.handle("Steve", REQUEST, 0)
            assert agent.last_plan.termination == expected
            assert agent.last_plan.skill_calls == limit
            assert agent.last_plan.target_verified == (limit == 8)
            assert ("都准备好了" in world.replies[-1]) == (limit == 8)
        finally:
            await agent.scheduler.close()


async def test_nearby_cobblestone_is_not_a_quarry_and_unsafe_state_prevents_digging():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["cobblestone"], health=6)
    agent = make_agent(world)
    calls = terrain(agent, world, 1)
    try:
        await agent.handle("Steve", "帮我挖3块圆石", 0)
        assert agent.last_plan.help.kind == "safety" and not calls
        world.snapshot.health = 20
        await agent._background_tick()
        assert [p.target for p in calls] == ["stone"]
        assert world.inv["cobblestone"] == 3
    finally:
        await agent.scheduler.close()


async def test_batch_invalid_skill_arguments_do_not_authorize_execution():
    world = SimulatedWorld()
    agent = make_agent(world)
    agent.runner.model = MockModel([Decision(tool="collect_block", arguments={}, reply="")])
    try:
        await agent.handle("Steve", REQUEST, 0)
        assert not world.inv and not agent.last_plan.deterministic_steps
        assert agent.last_plan.termination == "failed"
    finally:
        await agent.scheduler.close()


async def test_shared_materials_for_other_recipes():
    world = SimulatedWorld(inventory={"cobblestone": 2})
    agent = make_agent(world)
    try:
        await agent.handle("Steve", "做一把石铲和一把石斧", 0)
        assert agent.last_plan.termination == "completed"
        assert world.inv["stone_shovel"] == world.inv["stone_axe"] == 1
        assert not world.inv.get("cobblestone")
        assert world.inv["wooden_pickaxe"] == 1
    finally:
        await agent.scheduler.close()


async def test_return_to_previous_stone_view_after_logging():
    world = SimulatedWorld(resources=["oak_log", "stone"])
    agent = make_agent(world)
    calls = terrain(agent, world, None)
    skills = agent.registry.skills
    collect = skills["collect_block"]
    navigate = skills["navigate_to"]

    async def gather(context, params):
        result = await collect.execute(context, params)
        if params.block == "oak_log":
            world.snapshot.position["x"] = 10
            world.world_blocks.remove("stone")
        return result

    async def travel(context, params):
        result = await navigate.execute(context, params)
        assert params.x == 0 and params.z == 0
        world.world_blocks.append("stone")
        return result

    skills["collect_block"] = replace(collect, execute=gather)
    skills["navigate_to"] = replace(navigate, execute=travel)
    try:
        await agent.handle("Steve", REQUEST, 0)
        assert agent.last_plan.termination == "completed"
        assert not calls
        assert [s.tool for s in agent.last_plan.steps].count("navigate_to") == 1
    finally:
        await agent.scheduler.close()


@pytest.mark.parametrize("found_on", [3, None])
async def test_finished_stone_is_not_a_reason_to_ask_for_handle_material(found_on):
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["stone", "crafting_table"])
    agent = make_agent(world)
    # Simulate the small model naming an ingredient in place of the product.
    agent.runner.model = MockModel(
        [Decision(tool="obtain", arguments={"items": {"minecraft:stone": 1}}, reply="")]
    )
    terrain(agent, world, None)
    calls = []

    async def look_for_trees(context, params):
        calls.append(params)
        world.snapshot.position["x"] += 8
        found = len(calls) == found_on
        if found:
            world.world_blocks.append("spruce_log")
        return SkillResult(
            status="succeeded",
            data={"position": world.snapshot.position, "found_target": found},
        )

    skills = agent.registry.skills
    skills["explore_area"] = replace(skills["explore_area"], execute=look_for_trees)
    try:
        await agent.handle("Steve", "制作一把石镐", 0)
        plan = agent.last_plan
        assert len(calls) == (found_on or 4)
        assert all(p.category == "wood" and not p.target and p.strategy == "surface" for p in calls)
        assert plan.steps[0].arguments == {"block": "stone", "count": 3}
        assert plan.model_calls == 1
        if found_on:
            assert plan.termination == "completed" and not plan.help
            assert world.inv["stone_pickaxe"] == 1
            assert any(s.arguments.get("block") == "spruce_log" for s in plan.steps)
        else:
            assert plan.termination == "waiting_for_player" and not plan.target_verified
            assert plan.help.seeking_trees and "坐标" in world.replies[-1]
            await agent.handle("Steve", "坐标 90 64 0", 0)
            assert agent.paused_task.plan is plan
            world.snapshot.player_positions["Steve"] = {"x": 36, "y": 64, "z": 0}
            world.world_blocks.append("birch_log")
            await agent.handle("Steve", "坐标 36 64 0", 0)
            assert agent.last_plan.goal_id == plan.goal_id
            assert agent.last_plan.termination == "completed"
            assert world.inv["stone_pickaxe"] == 1
    finally:
        await agent.scheduler.close()


@pytest.mark.parametrize("scenario", ["success", "exhausted", "unsafe", "interrupted", "repair"])
async def test_layered_soil_preserves_an_exit_and_shares_one_quarry(scenario):
    world = SimulatedWorld(
        inventory={"wooden_pickaxe": 1, "stick": 4, "crafting_table": 1},
        resources=["dirt"],
    )
    agent = make_agent(world)
    terrain(agent, world, None)
    skills = agent.registry.skills
    navigate = skills["navigate_to"]
    depths = []
    moves = []

    async def descend(context, params):
        pos = world.snapshot.position
        trail = [pos.copy()]
        if params.strategy == "surface":
            pos["x"] += 8
        else:
            for _ in range(params.distance):
                pos["x"] += 1
                pos["y"] -= 1
                trail.append(pos.copy())
            depths.append(64 - pos["y"])
            if scenario == "unsafe":
                world.snapshot.health = 5
            if scenario in {"success", "repair"} and len(depths) == 1:
                # Stale visible block conflicts with the landing's negative face check.
                world.world_blocks.append("stone")
                return SkillResult(
                    status="succeeded",
                    data={"position": pos, "trail": trail, "found_target": False},
                )
            if len(depths) == 2 and scenario in {"success", "repair"}:
                # Stair excavation itself has already paid for the first product.
                world.inv["cobblestone"] = 3
            if scenario == "interrupted":
                return SkillResult(
                    status="failed",
                    data={"position": pos, "trail": trail, "code": "route_interrupted"},
                )
        return SkillResult(
            status="succeeded", data={"position": pos, "trail": trail, "heading": params.heading}
        )

    async def recover(context, params):
        moves.append(params)
        if scenario == "repair" and len(moves) <= 2:
            if len(moves) == 1:
                # The long walk failed after ascending three steps.
                world.snapshot.position.update(x=13, y=59)
            return SkillResult(status="failed", data={"code": "no_safe_route"})
        return await navigate.execute(context, params)

    skills["explore_area"] = replace(skills["explore_area"], execute=descend)
    skills["navigate_to"] = replace(navigate, execute=recover)
    try:
        await agent.handle("Steve", REQUEST, 0)
        plan = agent.last_plan
        assert moves and moves[0].walk_only and moves[0].y == 64
        assert not plan.space.shaft_entry and world.snapshot.position["y"] == 64
        if scenario in {"success", "repair"}:
            assert depths == [4, 8]
            assert plan.termination == "completed"
            assert world.inv["stone_axe"] == world.inv["stone_pickaxe"] == 1
            assert [s.arguments for s in plan.steps if s.tool == "collect_block"] == [
                {"block": "stone", "count": 3}
            ]
            if scenario == "repair":
                assert moves[1].walk_only and not moves[2].walk_only
                assert moves[1].y == moves[2].y == 60
                assert all(move.y >= 60 for move in moves)
        else:
            assert not plan.target_verified
            if scenario == "unsafe":
                assert depths == [4] and plan.help.kind == "safety"
            if scenario == "exhausted":
                assert depths == [4, 8, 12] * 2 and plan.help.kind == "mine"
            if scenario == "interrupted":
                assert depths == [4, 4]
    finally:
        await agent.scheduler.close()


async def test_use_previous_workbench_before_spending_wood_again():
    world = SimulatedWorld(
        inventory={"wooden_pickaxe": 1, "stick": 2},
        resources=["stone", "crafting_table"],
    )
    agent = make_agent(world)
    searches = terrain(agent, world, None)
    skills = agent.registry.skills
    collect, navigate = skills["collect_block"], skills["navigate_to"]

    async def gather(context, params):
        result = await collect.execute(context, params)
        world.snapshot.position["x"] = 14
        world.world_blocks.remove("crafting_table")
        return result

    async def travel(context, params):
        result = await navigate.execute(context, params)
        if params.x == 0:
            world.world_blocks.append("crafting_table")
        return result

    skills["collect_block"] = replace(collect, execute=gather)
    skills["navigate_to"] = replace(navigate, execute=travel)
    try:
        await agent.handle("Steve", "做一个石铲", 0)
        assert not searches
        assert world.inv["stone_shovel"] == 1
        assert [s.tool for s in agent.last_plan.steps] == [
            "collect_block",
            "navigate_to",
            "craft_item",
        ]
    finally:
        await agent.scheduler.close()


async def test_shallow_step_budget_cannot_pay_for_a_descent_and_exit():
    world = SimulatedWorld(
        inventory={"wooden_pickaxe": 1, "stick": 2, "crafting_table": 1},
        resources=["dirt"],
    )
    agent = make_agent(world, steps=3)
    calls = terrain(agent, world, None)
    try:
        await agent.handle("Steve", "做一把石镐", 0)
        assert calls and all(p.strategy == "surface" for p in calls)
        assert world.snapshot.position["y"] == 64
        assert not agent.last_plan.target_verified
    finally:
        await agent.scheduler.close()


async def test_named_planks_do_not_accept_an_unrequested_species():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["spruce_log"])
    agent = make_agent(world)
    calls = terrain(agent, world, None)
    try:
        await agent.handle("Steve", "制作四块橡木木板", 0)
        assert calls and all(p.target == "oak_log" and not p.category for p in calls)
        assert not agent.last_plan.target_verified
        assert "spruce_planks" not in world.inv
    finally:
        await agent.scheduler.close()
