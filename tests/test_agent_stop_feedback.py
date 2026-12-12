"""Regression tests for stop and timeout feedback.

Model choices are scripted with MockModel. These tests do not call a live model.
"""

import asyncio

from pydantic import Field

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.registry import Skill, SkillContext, SkillRegistry
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, SkillResult, StrictModel
from companion.skills.basic import NoParameters, basic_registry
from tests.test_agent_planning import SimulatedWorld


def decision(tool=None, reply="", **arguments):
    return Decision(tool=tool, reply=reply, arguments=arguments)


def build(*decisions, registry=None, game=None):
    game = game or MockBridge()
    model = MockModel(decisions)
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry or basic_registry(), scheduler, Memory(None), "Steve")
    return agent, game, model, scheduler


class HoldCancel(MockBridge):
    """Pause the first cancel so another command can invalidate the caller."""

    def __init__(self):
        super().__init__()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.holds = 0

    async def cancel(self, action_id: str):
        self.holds += 1
        if self.holds == 1:
            self.entered.set()
            await asyncio.wait_for(self.release.wait(), 5)
        return await super().cancel(action_id)


class SilentCancel(MockBridge):
    async def cancel(self, action_id: str):
        return self.actions[action_id]


async def test_model_stop_confirms_cancel_and_records_result():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop", reply="任务已经全部完成。"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        action_id = game.snapshot.action.id
        await agent.handle("Steve", "不要继续了", scheduler.generation)

        assert (await game.action(action_id)).status == "cancelled"
        assert game.snapshot.action is None
        assert game.replies == ["已开始跟随 Steve。", "动作已停止。"]
        assert "任务已经全部完成。" not in game.replies
        plan = agent.last_plan
        assert plan is not None
        assert plan.termination == "cancelled"
        assert plan.final_reply == "动作已停止。"
        assert [(step.tool, step.status, step.message) for step in plan.steps] == [
            ("stop", "cancelled", "动作已停止。")
        ]
        assert agent.memory.context("Steve")[-1]["reply"] == "动作已停止。"
        assert agent.memory.task_summaries[-1] == {
            "goal": "不要继续了",
            "status": "cancelled",
            "note": "动作已停止。",
        }
    finally:
        await scheduler.close()


async def test_idle_model_stop_reports_no_active_action():
    agent, game, _, scheduler = build(decision("stop", reply="已经停好了"))
    try:
        await agent.handle("Steve", "取消当前任务", 0)
        assert game.replies == ["当前没有正在执行的动作。"]
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "completed"
        assert agent.last_plan.final_reply == "当前没有正在执行的动作。"
        assert agent.last_plan.steps[0].status == "succeeded"
        assert agent.memory.context("Steve")[-1]["reply"] == "当前没有正在执行的动作。"
    finally:
        await scheduler.close()


async def test_unconfirmed_cancel_reports_failure_without_claiming_success():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop", reply="动作已停止。"),
        game=SilentCancel(),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "停止一下", scheduler.generation)
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
        assert game.replies[-1] == "游戏端尚未确认停止。"
        assert "动作已停止。" not in game.replies
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "failed"
        assert agent.last_plan.steps[-1].status == "failed"
        assert agent.last_plan.steps[-1].message == "游戏端尚未确认停止。"
    finally:
        await scheduler.close()


async def test_skill_timeout_is_reported():
    async def linger(context: SkillContext, _: NoParameters) -> SkillResult:
        await asyncio.sleep(1)
        return SkillResult(status="succeeded", message="不应成功")

    registry = SkillRegistry()
    registry.register(Skill("linger", "慢动作", NoParameters, linger, 0.05, True, "scheduler"))
    agent, game, _, scheduler = build(decision("linger"), registry=registry)
    try:
        await agent.handle("Steve", "做很慢的事", 0)
        assert game.replies == ["技能执行超时。"]
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "failed"
        assert agent.last_plan.final_reply == "技能执行超时。"
        assert agent.last_plan.steps[-1].status == "timed_out"
    finally:
        await scheduler.close()


class SlowParams(StrictModel):
    block: str
    count: int = Field(default=1, ge=1, le=64)


class CraftParams(StrictModel):
    item: str
    count: int = Field(default=1, ge=1, le=64)


async def test_deterministic_skill_timeout_is_reported():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["stone"])

    async def collect_block(context: SkillContext, params: SlowParams) -> SkillResult:
        await asyncio.sleep(1)
        return SkillResult(status="succeeded", message="不应采到")

    async def craft_item(context: SkillContext, params: CraftParams) -> SkillResult:
        return SkillResult(status="succeeded", message="不应合成")

    registry = basic_registry()
    registry.register(
        Skill("collect_block", "采集", SlowParams, collect_block, 0.05, True, "scheduler")
    )
    registry.register(Skill("craft_item", "合成", CraftParams, craft_item, 5, True, "scheduler"))
    model = MockModel([decision("collect_block", block="stone", count=3)])
    scheduler = TaskScheduler(world)
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "帮我挖3个圆石", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.deterministic_steps >= 1
    assert world.replies == ["技能执行超时。"]
    assert agent.last_plan.termination == "failed"
    assert agent.last_plan.final_reply == "技能执行超时。"
    assert agent.last_plan.steps[-1].status == "timed_out"


async def test_regex_stop_still_confirms_once():
    agent, game, model, scheduler = build(decision("follow", player="Steve"))
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "先别跟了，在这里等我。", scheduler.generation)
        assert len(model.prompts) == 1
        assert game.replies == ["已开始跟随 Steve。", "动作已停止。"]
        assert game.snapshot.action is None
    finally:
        await scheduler.close()


async def test_external_stop_suppresses_stale_success():
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow(context: SkillContext, _: NoParameters) -> SkillResult:
        started.set()
        await asyncio.wait_for(release.wait(), 5)
        return SkillResult(status="succeeded", message="挖好了")

    registry = SkillRegistry()
    registry.register(Skill("slow", "慢动作", NoParameters, slow, 5, True, "read-only"))
    agent, game, _, scheduler = build(decision("slow"), registry=registry)
    pending = asyncio.create_task(agent.handle("Steve", "挖一下", 0))
    await asyncio.wait_for(started.wait(), 5)
    await agent.handle("Steve", "!stop", scheduler.generation)
    release.set()
    await pending

    assert game.replies == ["当前没有正在执行的动作。"]
    assert agent.last_plan is not None
    assert agent.last_plan.final_reply == ""
    assert agent.last_plan.termination == "cancelled"


async def test_external_stop_during_model_stop_keeps_one_current_reply():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop", reply="动作已停止。"),
        game=HoldCancel(),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        pending = asyncio.create_task(agent.handle("Steve", "不要继续了", scheduler.generation))
        await asyncio.wait_for(game.entered.wait(), 5)
        external = asyncio.create_task(agent.handle("Steve", "!stop", scheduler.generation))
        await asyncio.sleep(0)
        game.release.set()
        await pending
        await external

        assert game.snapshot.action is None
        assert game.replies == ["已开始跟随 Steve。", "当前没有正在执行的动作。"]
        assert agent.last_plan is not None
        assert agent.last_plan.final_reply == ""
    finally:
        await scheduler.close()


async def test_repeated_model_stops_match_live_state_then_new_task_runs():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop"),
        decision("stop"),
        decision("follow", player="Steve"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        first_id = game.snapshot.action.id
        await agent.handle("Steve", "不要继续了", scheduler.generation)
        await agent.handle("Steve", "取消当前任务", scheduler.generation)
        await agent.handle("Steve", "继续跟着我", scheduler.generation)
        assert game.replies == [
            "已开始跟随 Steve。",
            "动作已停止。",
            "当前没有正在执行的动作。",
            "已开始跟随 Steve。",
        ]
        assert game.snapshot.action is not None
        assert game.snapshot.action.id != first_id
        assert game.snapshot.action.status == "running"
    finally:
        await scheduler.close()


async def test_timeout_does_not_override_a_newer_task():
    game = HoldCancel()

    async def linger(context: SkillContext, _: NoParameters) -> SkillResult:
        await context.scheduler.start(
            "follow", {"player": "Steve"}, 30, context.generation, continuous=True
        )
        await asyncio.sleep(5)
        return SkillResult(status="succeeded", message="慢任务完成")

    registry = SkillRegistry()
    registry.register(Skill("linger", "慢动作", NoParameters, linger, 0.05, True, "scheduler"))
    agent, _, _, scheduler = build(
        decision("linger"),
        decision(reply="新任务已经开始。"),
        registry=registry,
        game=game,
    )
    try:
        pending = asyncio.create_task(agent.handle("Steve", "慢慢来", 0))
        await asyncio.wait_for(game.entered.wait(), 5)
        newer = asyncio.create_task(agent.handle("Steve", "改做新任务", scheduler.generation))
        await asyncio.sleep(0)
        game.release.set()
        await pending
        await newer
        assert "技能执行超时。" not in game.replies
        assert "慢任务完成" not in game.replies
        assert game.replies[-1] == "新任务已经开始。"
    finally:
        await scheduler.close()


async def test_visitor_stop_tool_is_rejected_and_follow_continues():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Alex", "停止", 0)
        assert "授权玩家" in game.replies[-1]
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
    finally:
        await scheduler.close()
