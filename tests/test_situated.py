"""Deterministic diagnoses. Simulated world and scripted decisions, no model server."""

from dataclasses import replace

import pytest

from companion.schemas import Decision, SkillResult
from tests.test_resource_planning import SimulatedWorld, make_agent


def scripted(world, *arguments):
    agent = make_agent(world)
    agent.model.decisions.clear()
    agent.model.decisions.extend(
        Decision(tool="obtain", arguments=args, reply="") for args in arguments
    )
    return agent


async def test_reconsider_before_moving_and_reuse_only_local_evidence():
    world = SimulatedWorld(resources=["oak_log", "spruce_log", "crafting_table"])
    world.snapshot.game_session = "local"
    agent = scripted(world, *({"items": {name: 1}} for name in ("bowl", "stick", "bowl")))
    skills = agent.registry.skills
    collect = skills["collect_block"]
    attempts = []

    async def detour(ctx, params):
        attempts.append(params.block)
        if len(attempts) == 1:
            return SkillResult(status="failed", data={"code": "no_safe_route"})
        return await collect.execute(ctx, params)

    skills["collect_block"] = replace(collect, execute=detour)
    try:
        for idx, text in enumerate(("做个碗", "制作木棍", "做个碗")):
            world.inv.clear()
            if idx == 2:
                world.snapshot.position["x"] = 48
            await agent.handle("Steve", text, agent.scheduler.generation)
            assert agent.last_plan.termination == "completed"
            assert all(s.tool != "explore_area" for s in agent.last_plan.steps)
        assert attempts == ["oak_log", "spruce_log", "spruce_log", "oak_log"]
    finally:
        await agent.scheduler.close()


@pytest.mark.parametrize(
    "status,code,limit",
    [
        ("failed", "route_interrupted", 2),
        ("timed_out", "route_interrupted", 1),
        ("failed", "unknown", 1),
    ],
)
async def test_retry_budget_is_for_identified_interruptions_only(status, code, limit):
    world = SimulatedWorld(inventory={"spruce_log": 1})
    agent = scripted(world, {"items": {"spruce_planks": 4}})
    skills = agent.registry.skills
    calls = []

    async def fail(ctx, params):
        calls.append(params)
        return SkillResult(status=status, data={"code": code})

    skills["craft_item"] = replace(skills["craft_item"], execute=fail)
    try:
        await agent.handle("Steve", "做四块云杉木板", 0)
        assert len(calls) == limit
        assert agent.last_plan.termination != "completed"
    finally:
        await agent.scheduler.close()


async def test_local_learning_retires_stale_views_and_expires(monkeypatch):
    world = SimulatedWorld(resources=["spruce_log"])
    world.snapshot.game_session = "one"
    agent = scripted(world, {"items": {"stick": 2}})
    try:
        await agent.handle("Steve", "制作木棍", 0)
        index = agent.runner.runtime.world
        state = await world.state()
        assert index.confidence(state) == {"spruce_log": 1}
        unseen = state.model_copy(update={"resources": []})
        index.observe(unseen, surface=True)
        assert not index.confidence(unseen)
        assert index.recall("spruce_log") is None
        with monkeypatch.context() as m:
            m.setattr("companion.episode.time.monotonic", lambda: 1e12)
            assert not index.confidence(state)
        index.observe(state.model_copy(update={"connected": False}), surface=True)
        assert not index.confidence(state)
    finally:
        await agent.scheduler.close()


async def test_interruption_after_product_arrives_reconciles_without_repeating():
    world = SimulatedWorld(inventory={"spruce_log": 1})
    agent = scripted(world, {"items": {"spruce_planks": 4}})
    skills = agent.registry.skills
    craft = skills["craft_item"]

    async def late_failure(ctx, params):
        await craft.execute(ctx, params)
        return SkillResult(status="failed", data={"code": "route_interrupted"})

    skills["craft_item"] = replace(craft, execute=late_failure)
    try:
        await agent.handle("Steve", "做四块云杉木板", 0)
        assert agent.last_plan.termination == "completed"
        assert not agent.last_plan.episode.retried_interruption
        assert len(agent.last_plan.steps) == 1
    finally:
        await agent.scheduler.close()


async def test_deictic_output_rebinds_after_inventory_change_without_transfer():
    world = SimulatedWorld(inventory={"oak_planks": 20}, resources=["crafting_table"])
    world.snapshot.game_session = "s"
    agent = scripted(
        world,
        {"items": {"bowl": 1, "stick": 2}},
        {"items": {"@2": 3}, "additional": True},
    )
    try:
        await agent.handle("Steve", "做一个碗和两根木棍", 0)
        assert agent.last_plan.termination == "completed"
        world.inv["stick"] = 7
        await agent.handle("Steve", "后者再追加三根", 0)
        assert agent.last_plan.termination == "completed"
        assert agent.last_plan.target_count == 10
        assert world.inv["stick"] == 11
        assert '"@2":{"id":"stick","held_now":7}' in agent.model.prompts[-1][1]["content"]
        assert not agent.last_plan.delivered
        await agent.handle("Alex", "你刚才做了什么？", 0)
        assert '"previous"' not in agent.model.prompts[-1][1]["content"]
    finally:
        await agent.scheduler.close()


async def test_stale_world_reference_rejected_before_execution():
    world = SimulatedWorld()
    world.snapshot.game_session = "s"
    agent = scripted(world, {"items": {"stick": 1}}, *[{"items": {"@1": 8}}] * 2)
    try:
        await agent.handle("Steve", "帮我做一根木棍", 0)
        assert agent.runner.runtime.world.focus
        world.snapshot.dimension = "nether"
        await agent.handle("Steve", "接着补齐八根", 0)
        assert agent.last_plan.termination == "blocked"
        assert not agent.last_plan.steps
        assert not agent.runner.runtime.world.focus
    finally:
        await agent.scheduler.close()


async def test_scope_bound_no_inference_for_direct_multi_stock():
    world = SimulatedWorld(inventory={"stick": 31})
    agent = scripted(world)
    try:
        await agent.handle("Steve", "库存里有多少碗和木棍？", 0)
        assert "木棍 × 31" in world.replies[-1] and "碗 × 0" in world.replies[-1]
        assert not agent.model.prompts
        assert [s.tool for s in agent.last_plan.steps] == ["get_state"]
    finally:
        await agent.scheduler.close()


async def test_new_intermediate_proves_recipe_ready_without_owner_repeating_goal():
    from companion.cooperation import HelpRequest
    from companion.survival import SuspendedTask

    world = SimulatedWorld(resources=["sand"])
    world.snapshot.game_session = "s"
    agent = scripted(world)
    try:
        plan = agent.runner.create_plan(
            goal="制作木棍", player="Steve", owner=True, generation=0, max_steps=6
        )
        plan.deterministic_started = True
        plan.help = HelpRequest.materials("stick", "oak_log", 1, 0)
        plan.episode.last_stock = {}
        plan.space.observe(await world.state())
        agent.paused_task = SuspendedTask(
            kind="plan", stop_epoch=agent.scheduler.stop_epoch, plan=plan, waiting_since=1
        )
        world.inv["spruce_planks"] = 1
        await agent._background_tick()
        assert agent.paused_task
        world.inv["spruce_planks"] = 2
        world.snapshot.health = 3
        await agent._background_tick()
        assert agent.paused_task
        world.snapshot.health = 20
        await agent._background_tick()
        assert not agent.paused_task and world.inv["stick"] == 4
        assert agent.last_plan.goal_id == plan.goal_id
        assert not agent.model.prompts
    finally:
        await agent.scheduler.close()


async def test_idle_sensing_and_private_sighting_do_not_restart_or_broadcast():
    from companion.cooperation import HelpRequest
    from companion.events import EventJournal
    from companion.persona import PersonaConfig
    from companion.survival import SuspendedTask

    world = SimulatedWorld(resources=["sand"])
    world.snapshot.game_session = "s"
    agent = scripted(world)
    agent.events = EventJournal()
    agent.persona = PersonaConfig(proactive_alerts=False)
    try:
        await agent.survival.tick(agent)
        assert agent.runner.runtime.world.recall("sand") == (0, 64, 0)
        plan = agent.runner.create_plan(
            goal="寻找煤矿", player="Steve", owner=True, generation=0, max_steps=6
        )
        plan.help = HelpRequest("mine", "coal", ("coal_ore",))
        plan.space.observe(await world.state())
        agent.paused_task = SuspendedTask(
            "plan", agent.scheduler.stop_epoch, plan=plan, waiting_since=1
        )
        world.world_blocks.append("coal_ore")
        await agent._background_tick()
        assert not agent.events.history
        agent.persona = PersonaConfig(proactive_alerts=True)
        await agent._background_tick()
        await agent._background_tick()
        assert len(agent.events.history) == 1
        assert agent.paused_task.plan is plan
        assert not world.replies and not agent.model.prompts and not plan.steps
    finally:
        await agent.scheduler.close()


async def test_unbound_expensive_inference_needs_confirmation_before_first_effect():
    world = SimulatedWorld()
    agent = scripted(world, {"items": {"barrel": 32}})
    try:
        await agent.handle("Steve", "替我筹备一批吧", 0)
        assert not world.inv and not agent.last_plan.steps
        assert agent.last_plan.termination == "blocked" and "？" in world.replies[-1]
    finally:
        await agent.scheduler.close()


async def test_repeated_read_only_proposal_cannot_complete_imperative():
    world = SimulatedWorld()
    agent = scripted(world)
    agent.model.decisions.extend(
        [Decision(tool="recipe", arguments={"item": "bowl"}, reply="")] * 2
    )
    try:
        await agent.handle("Steve", "制作一个碗", 0)
        assert not world.inv and not agent.last_plan.steps
        assert agent.last_plan.termination == "blocked"
        assert '"name":"recipe"' not in agent.model.prompts[0][0]["content"]
    finally:
        await agent.scheduler.close()


async def test_read_only_advice_checks_disjoint_ingredients_against_all_variants():
    from companion.objectives import RecipeQuery

    world = SimulatedWorld()
    state = await world.state()
    query = RecipeQuery(item="stick")
    assert "不能" in query.answer(world.data, state, "假如只用圆石做木棍呢")
    assert "不能" not in query.answer(world.data, state, "假如只用橡木木板做木棍呢")
