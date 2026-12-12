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
