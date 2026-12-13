"""Simulated transitions including interrupted, ambiguous external effects."""

import asyncio
from dataclasses import replace

from companion.episode import Episode, Receipt, WorldIndex
from companion.schemas import SkillResult
from companion.verifier import VerificationOutcome
from tests.test_resource_planning import SimulatedWorld, make_agent


async def test_world_cache_requires_same_live_scope_and_recent_observation(monkeypatch):
    world = SimulatedWorld(resources=["sand"])
    index = WorldIndex()
    state = await world.state()
    index.observe(state, surface=True)
    assert index.recall("sand") is None
    state.game_session = "one"
    with monkeypatch.context() as patch:
        patch.setattr("companion.episode.time.monotonic", lambda: 1)
        index.observe(state, surface=True)
        assert index.recall("sand") == (0, 64, 0)
        patch.setattr("companion.episode.time.monotonic", lambda: 125)
        assert index.recall("sand") is None
    index.observe(state, surface=True)
    state.dimension = "nether"
    state.resources.clear()
    index.observe(state, surface=True)
    assert not index.views


async def test_probe_recovery_is_target_specific_and_bounded():
    state = await SimulatedWorld().state()
    episode = Episode()
    args = {"category": "wood", "heading": 0}
    for i in range(4):
        result = SkillResult(status="failed", data={"heading": i})
        verdict = VerificationOutcome("failed", "transient", "blocked", "", True, {})
        episode.record("explore_area", args, state, Receipt(result, state, verdict))
        assert episode.pivot(args)["heading"] == (i + 1) % 4
        assert episode.pivot(dict(args, category="ore"))["heading"] == 0
        assert episode.pivot(dict(args, strategy="stairs"))["heading"] == 0


async def test_in_flight_transfer_checkpoint_is_not_replayed():
    world = SimulatedWorld(inventory={"chest": 1})
    agent = make_agent(world)
    started = asyncio.Event()
    attempts = []

    async def give(context, params):
        attempts.append(params.item)
        world.inv.clear()
        started.set()
        await asyncio.sleep(3)
        return SkillResult(status="succeeded")

    skills = agent.registry.skills
    skills["give_item"] = replace(skills["give_item"], execute=give)
    task = asyncio.create_task(agent.handle("Steve", "做一个箱子拿给我", 0))
    try:
        async with asyncio.timeout(4):
            await started.wait()
            captured = agent.survival.capture(agent)
            agent.active_plan.space.visited.clear()
            assert captured.plan.space.visited
            await agent.scheduler.preempt()
            await task
            resumed = await agent._resume_task_plan(captured.plan, agent.scheduler.generation)
            assert resumed.termination == "blocked" and "核对" in resumed.final_reply
            assert attempts == ["chest"]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await agent.scheduler.close()
