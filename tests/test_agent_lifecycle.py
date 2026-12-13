"""Deterministic concurrency, cancellation, timeout, and task-isolation tests for Phase 2B."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest

from companion.agent import Agent
from companion.client import GameError
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.models import ModelError
from companion.registry import Skill, SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Action, Decision, SkillResult
from companion.skills.basic import NoParameters, basic_registry
from companion.skills.catalog import create_registry
from companion.survival import SurvivalConfig, SurvivalMonitor
from tests.test_agent_planning import SimulatedWorld
from tests.test_agent_survival import SurvivalWorld, build_survival_registry


def decision(tool=None, reply="", **arguments):
    return Decision(tool=tool, reply=reply, arguments=arguments)


class ControlledModel:
    """Scripted model that can block on an Event until released or cancelled."""

    def __init__(self, decisions=(), *, block_index: int | None = None):
        self.decisions = list(decisions)
        self.block_index = block_index
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.calls = 0

    async def decide(self, messages, *, tools=()):
        idx = self.calls
        self.calls += 1
        if self.block_index == idx:
            self.entered.set()
            try:
                await asyncio.wait_for(self.release.wait(), 5)
            except asyncio.CancelledError:
                self.cancelled.set()
                raise
        if idx < len(self.decisions):
            return self.decisions[idx]
        return decision(reply="默认回复")


class HoldCancelBridge(MockBridge):
    """Pause the first cancel so concurrent tasks can overlap deterministically."""

    def __init__(self, *, navigation_delay: float = 0.02):
        super().__init__(navigation_delay=navigation_delay)
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.holds = 0

    async def cancel(self, action_id: str):
        self.holds += 1
        if self.holds == 1:
            self.entered.set()
            await asyncio.wait_for(self.release.wait(), 5)
        return await super().cancel(action_id)


class UnconfirmedCancelBridge(MockBridge):
    """Bridge that refuses to confirm cancel while keeping the action active."""

    async def cancel(self, action_id: str):
        return self.actions[action_id]


class HangingCancelBridge(MockBridge):
    """Bridge whose cancel call never resolves unless cancelled."""

    def __init__(self):
        super().__init__(navigation_delay=10.0)
        self.cancel_entered = asyncio.Event()

    async def cancel(self, action_id: str):
        self.cancel_entered.set()
        await asyncio.Future()


class ControlledChatBridge(MockBridge):
    """Pause the first non-stop chat call to open the post-react chat window deterministically."""

    def __init__(self, *, gate_text: str):
        super().__init__()
        self.gate_text = gate_text
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def chat(self, text: str) -> None:
        if text == self.gate_text:
            self.entered.set()
            await asyncio.wait_for(self.release.wait(), 5)
        await super().chat(text)


async def test_planning_phase_stop_cancels_inflight_model_and_reports_planning_cancel():
    game = MockBridge()
    model = ControlledModel([decision("follow", player="Steve")], block_index=0)
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    try:
        pending = asyncio.create_task(agent.handle("Steve", "跟着我", 0))
        await asyncio.wait_for(model.entered.wait(), 5)
        await agent.handle("Steve", "!stop", scheduler.generation)
        try:
            async with asyncio.timeout(0.5):
                await pending
        finally:
            model.release.set()

        assert model.cancelled.is_set()
        assert not game.actions
        assert game.replies == ["已取消当前任务规划。"]
        assert "当前没有正在执行的动作。" not in game.replies
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "cancelled"
    finally:
        await scheduler.close()


async def test_python_skill_cancellation_propagates_and_cleans_up():
    started = asyncio.Event()
    gate = asyncio.Event()
    side_effect_ran = False
    cleaned_up = False

    async def slow_python_skill(context: SkillContext, _: NoParameters) -> SkillResult:
        nonlocal side_effect_ran, cleaned_up
        started.set()
        try:
            await asyncio.wait_for(gate.wait(), 5)
            side_effect_ran = True
            return SkillResult(status="succeeded", message="不应到达这里")
        finally:
            cleaned_up = True

    registry = basic_registry()
    registry.register(
        Skill("slow_py", "可取消Python技能", NoParameters, slow_python_skill, 5, True, "scheduler")
    )
    game = MockBridge()
    model = MockModel([decision("slow_py")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        pending = asyncio.create_task(agent.handle("Steve", "执行慢技能", 0))
        await asyncio.wait_for(started.wait(), 5)
        await agent.handle("Steve", "停下", scheduler.generation)
        try:
            async with asyncio.timeout(0.5):
                await pending
        finally:
            gate.set()

        assert cleaned_up is True
        assert side_effect_ran is False
        assert game.replies == ["已取消当前任务。"]
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "cancelled"
    finally:
        await scheduler.close()


async def test_game_action_stop_cancels_action_and_blocks_followup_steps():
    game = MockBridge(navigation_delay=5.0)
    model = MockModel(
        [
            Decision(
                tool="navigate_to",
                reply="",
                arguments={"x": 7, "y": 64, "z": -4},
                continue_task=True,
            ),
            decision("follow", player="Steve"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        pending = asyncio.create_task(agent.handle("Steve", "走过去", 0))
        async with asyncio.timeout(5):
            while game.snapshot.action is None:
                await asyncio.sleep(0.005)
        await agent.handle("Steve", "!stop", scheduler.generation)
        await pending

        assert game.snapshot.action is None
        assert len(game.actions) == 1
        assert len(model.prompts) == 1
        assert game.replies == ["动作已停止。"]
    finally:
        await scheduler.close()


async def test_repeated_stop_then_new_task_and_visitor_rejected():
    game = MockBridge()
    model = MockModel(
        [
            decision("follow", player="Steve"),
            decision("stop"),
            decision("navigate_to", x=7, y=64, z=-4),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Alex", "!stop", scheduler.generation)
        assert game.snapshot.action is not None and game.snapshot.action.status == "running"

        await agent.handle("Steve", "!stop", scheduler.generation)
        await agent.handle("Steve", "!stop", scheduler.generation)
        await agent.handle("Steve", "走到 7 64 -4", scheduler.generation)
        assert game.replies == [
            "已开始跟随 Steve。",
            "只有授权玩家可以下达动作指令。",
            "动作已停止。",
            "当前没有正在执行的动作。",
            "已到达 X 7 Y 64 Z -4。",
        ]
        assert game.snapshot.position == {"x": 7.0, "y": 64.0, "z": -4.0}
    finally:
        await scheduler.close()


async def test_stale_timeout_does_not_cancel_new_task_action():
    game = HoldCancelBridge(navigation_delay=5.0)
    new_action_id: str | None = None

    async def linger(context: SkillContext, _: NoParameters) -> SkillResult:
        await context.scheduler.start(
            "follow", {"player": "Steve"}, 30, context.generation, continuous=True
        )
        await asyncio.sleep(5)
        return SkillResult(status="succeeded", message="不应成功")

    async def start_new(context: SkillContext, _: NoParameters) -> SkillResult:
        nonlocal new_action_id
        res = await context.scheduler.start(
            "follow", {"player": "Steve"}, 30, context.generation, continuous=True
        )
        new_action_id = res.data.get("action_id")
        return res

    registry = basic_registry()
    registry.register(Skill("linger", "慢动作", NoParameters, linger, 0.05, True, "scheduler"))
    registry.register(Skill("start_new", "新动作", NoParameters, start_new, 5, True, "scheduler"))

    model = MockModel([decision("linger"), decision("start_new")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        old_task = asyncio.create_task(agent.handle("Steve", "慢动作", 0))
        await asyncio.wait_for(game.entered.wait(), 5)
        # Preempt while old task is mid-cancel/timeout; hold release until new starts.
        new_task = asyncio.create_task(agent.handle("Steve", "改做新任务", scheduler.generation))
        await asyncio.sleep(0)
        game.release.set()
        await old_task
        await new_task

        assert new_action_id is not None
        assert game.snapshot.action is not None
        assert game.snapshot.action.id == new_action_id
        assert game.snapshot.action.status == "running"
        assert scheduler.active is not None and scheduler.active[0] == new_action_id
        assert scheduler.stop_epoch == 0
    finally:
        await scheduler.close()


async def test_old_plan_cannot_overwrite_newer_last_plan_or_active_plan():
    old_started = asyncio.Event()
    old_release = asyncio.Event()

    async def slow_old(context: SkillContext, _: NoParameters) -> SkillResult:
        old_started.set()
        try:
            await asyncio.wait_for(old_release.wait(), 5)
        except asyncio.CancelledError:
            pass
        return SkillResult(status="succeeded", message="旧任务返回")

    registry = basic_registry()
    registry.register(Skill("slow_old", "旧慢任务", NoParameters, slow_old, 5, True, "read-only"))
    game = MockBridge()
    model = MockModel([decision("slow_old"), decision(reply="新任务已完成。")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        old_task = asyncio.create_task(agent.handle("Steve", "旧任务", 0))
        await asyncio.wait_for(old_started.wait(), 5)
        await agent.handle("Steve", "新任务", scheduler.generation)
        assert agent.last_plan is not None and agent.last_plan.goal == "新任务"

        old_release.set()
        await old_task
        assert agent.last_plan is not None
        assert agent.last_plan.goal == "新任务"
        assert agent.last_plan.final_reply == "新任务已完成。"
        assert agent.active_plan is None
        assert {p.goal for p in agent.plan_history} == {"旧任务", "新任务"}
    finally:
        await scheduler.close()


async def test_timeout_unconfirmed_cancel_reports_truthful_status_and_preserves_stop_epoch():
    async def linger(context: SkillContext, _: NoParameters) -> SkillResult:
        await context.scheduler.start(
            "follow", {"player": "Steve"}, 30, context.generation, continuous=True
        )
        await asyncio.sleep(1)
        return SkillResult(status="succeeded", message="不应成功")

    registry = basic_registry()
    registry.register(Skill("linger", "慢动作", NoParameters, linger, 0.05, True, "scheduler"))
    game = UnconfirmedCancelBridge()
    model = MockModel([decision("linger")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "慢慢做", 0)
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
        assert scheduler.active is not None
        assert scheduler.stop_epoch == 0
        assert scheduler.last_stop_reason == "skill_timeout"
        assert game.replies == ["技能执行超时，但游戏端尚未确认动作停止。"]
    finally:
        await scheduler.close()


async def test_deterministic_timeout_unconfirmed_cancel_reports_truthful_status():
    class UnconfirmedWorld(SimulatedWorld):
        async def submit(self, action_id: str, name: str, arguments: dict, timeout: float):
            action = Action(id=action_id, name=name, status="running")
            self.actions[action_id] = action
            self.snapshot.action = action
            return action

        async def cancel(self, action_id: str):
            return self.actions[action_id]

    world = UnconfirmedWorld(inventory={"wooden_pickaxe": 1}, resources=["stone"])

    async def collect_block(context: SkillContext, params) -> SkillResult:
        await context.scheduler.start(
            "collect_block", {"block": params.block}, 30, context.generation
        )
        await asyncio.sleep(1)
        return SkillResult(status="succeeded", message="不应成功")

    async def craft_item(context: SkillContext, params) -> SkillResult:
        return SkillResult(status="succeeded", message="不应合成")

    from tests.test_agent_stop_feedback import CraftParams, SlowParams

    registry = basic_registry()
    registry.register(
        Skill("collect_block", "采集", SlowParams, collect_block, 0.05, True, "scheduler")
    )
    registry.register(Skill("craft_item", "合成", CraftParams, craft_item, 5, True, "scheduler"))
    model = MockModel([decision("collect_block", block="stone", count=3)])
    scheduler = TaskScheduler(world)
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "帮我挖3个圆石", 0)
        assert world.replies == ["技能执行超时，但游戏端尚未确认动作停止。"]
        assert scheduler.stop_epoch == 0
    finally:
        await scheduler.close()


async def test_timeout_cancel_hang_is_bounded_and_returns_unconfirmed():
    async def linger(context: SkillContext, _: NoParameters) -> SkillResult:
        await context.scheduler.start(
            "follow", {"player": "Steve"}, 30, context.generation, continuous=True
        )
        await asyncio.sleep(1)
        return SkillResult(status="succeeded", message="不应成功")

    registry = basic_registry()
    registry.register(Skill("linger", "慢动作", NoParameters, linger, 0.03, True, "scheduler"))
    game = HangingCancelBridge()
    scheduler = TaskScheduler(game, cancel_timeout=0.05)
    ctx = SkillContext(game, scheduler, "Steve", True, 0)
    try:
        # Patch timeout inside cancel_for_timeout via direct call or short deadline
        result = await registry.run("linger", {}, ctx)
        assert result.status == "timed_out"
        assert result.data.get("cancel_confirmed") is False
        assert "尚未确认" in result.message
    finally:
        await scheduler.close()


async def test_skill_exception_cleans_up_and_stale_model_error_is_suppressed(caplog):
    async def crash(context: SkillContext, _: NoParameters) -> SkillResult:
        await context.scheduler.start(
            "follow", {"player": "Steve"}, 30, context.generation, continuous=True
        )
        raise RuntimeError("boom")

    registry = basic_registry()
    registry.register(Skill("crash", "异常技能", NoParameters, crash, 5, True, "scheduler"))
    game = MockBridge()
    model = MockModel([decision("crash")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "崩溃测试", 0)
        assert "RuntimeError: boom" in caplog.text
        assert "boom" in agent.last_plan.last_failure
        assert "boom" not in game.replies[-1]
        assert "没能确认结果" in game.replies[-1]
        assert game.snapshot.action is None
        assert scheduler.active is None
    finally:
        await scheduler.close()

    class FailingModel:
        def __init__(self):
            self.entered = asyncio.Event()
            self.release = asyncio.Event()

        async def decide(self, messages, *, tools=()):
            self.entered.set()
            await asyncio.wait_for(self.release.wait(), 5)
            raise ModelError("模型服务连接失败")

    game2 = MockBridge()
    model2 = FailingModel()
    scheduler2 = TaskScheduler(game2)
    agent2 = Agent(game2, model2, basic_registry(), scheduler2, Memory(None), "Steve")
    try:
        pending = asyncio.create_task(agent2.handle("Steve", "你好", 0))
        await asyncio.wait_for(model2.entered.wait(), 5)
        await agent2.handle("Steve", "!stop", scheduler2.generation)
        model2.release.set()
        await pending
        assert game2.replies == ["已取消当前任务规划。"]
    finally:
        await scheduler2.close()


async def test_stale_reply_dropped_before_chat_send_on_stop(monkeypatch):
    game = MockBridge()
    model = MockModel([decision(reply="任务已经成功完成了！")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")

    entered = asyncio.Event()
    release = asyncio.Event()
    orig_send_reply = agent._send_reply

    async def gated_send_reply(player, text, reply, bot_username, *, expected_generation=None):
        if reply == "任务已经成功完成了！":
            entered.set()
            await asyncio.wait_for(release.wait(), 5)
        return await orig_send_reply(
            player, text, reply, bot_username, expected_generation=expected_generation
        )

    monkeypatch.setattr(agent, "_send_reply", gated_send_reply)
    try:
        pending = asyncio.create_task(agent.handle("Steve", "帮我完成任务", 0))
        await asyncio.wait_for(entered.wait(), 5)
        await agent.handle("Steve", "!stop", scheduler.generation)
        release.set()
        await pending

        assert game.replies == ["当前没有正在执行的动作。"]
        assert "任务已经成功完成了！" not in game.replies
        assert all(m["reply"] != "任务已经成功完成了！" for m in agent.memory.context("Steve"))
    finally:
        await scheduler.close()


async def test_skill_timeout_does_not_block_survival_follow_resume():
    world = SurvivalWorld(inventory={"bread": 1}, food=10.0)
    registry = build_survival_registry(world)
    scheduler = TaskScheduler(world)
    monitor = SurvivalMonitor(SurvivalConfig(eat_threshold=12.0, eat_cooldown=0.0))
    model = MockModel([decision("follow", player="Steve")])
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve", survival=monitor)
    try:
        # Simulate a prior skill timeout (should NOT advance stop_epoch like player stop).
        await scheduler.cancel_for_timeout(scheduler.generation)
        assert scheduler.stop_epoch == 0
        assert scheduler.last_stop_reason == "skill_timeout"

        await agent.handle("Steve", "跟着我", scheduler.generation)
        assert world.snapshot.action is not None and world.snapshot.action.name == "follow"
        acted = await monitor.tick(agent)
        assert acted is True
        assert world.snapshot.action is not None and world.snapshot.action.name == "follow"
    finally:
        await scheduler.close()


async def test_disconnect_invalidation_and_skill_context_check_cancelled():
    game = MockBridge()
    model = MockModel([decision("follow", player="Steve")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        ctx = SkillContext(game, scheduler, "Steve", True, scheduler.generation)
        assert ctx.is_cancelled() is False
        ctx.check_cancelled()

        await agent._invalidate()
        assert scheduler.last_stop_reason == "disconnect"
        assert scheduler.stop_epoch == 1
        assert ctx.is_cancelled() is True
        assert game.snapshot.action is None
    finally:
        await scheduler.close()


async def test_stop_during_submit_reserves_cancelled_id_without_waiting_for_submit():
    class DelayedSubmit(MockBridge):
        entered = asyncio.Event()
        release = asyncio.Event()

        async def submit(self, action_id, name, arguments, timeout):
            self.entered.set()
            await asyncio.wait_for(self.release.wait(), 5)
            return await super().submit(action_id, name, arguments, timeout)

    game = DelayedSubmit()
    scheduler = TaskScheduler(game)
    old = asyncio.create_task(
        scheduler.start("follow", {"player": "Steve"}, 30, 0, continuous=True)
    )
    await asyncio.wait_for(game.entered.wait(), 5)
    try:
        stopped = await asyncio.wait_for(scheduler.stop(), 0.3)
        assert stopped.data.get("cancel_confirmed") is True
        assert scheduler.active is None and scheduler.active_generation is None
    finally:
        game.release.set()
        result = await old
        await scheduler.close()
    assert result.status == "cancelled"
    assert game.snapshot.action is None
    assert scheduler.last_continuous is None


@pytest.mark.parametrize("method", ["stop", "preempt"])
async def test_stop_and_preempt_bound_unconfirmed_cancel_and_allow_retry(method):
    class FirstCancelHangs(MockBridge):
        requests = 0

        async def cancel(self, action_id):
            self.requests += 1
            if self.requests == 1:
                await asyncio.Future()
            return await super().cancel(action_id)

    game = FirstCancelHangs()
    scheduler = TaskScheduler(game, cancel_timeout=0.04)
    try:
        old = await scheduler.start("follow", {"player": "Steve"}, 30, 0, continuous=True)
        stopped = await asyncio.wait_for(getattr(scheduler, method)(), 0.3)
        assert stopped.status == "failed"
        assert stopped.data["cancel_confirmed"] is False
        assert game.snapshot.action.id == old.data["action_id"]
        new = await scheduler.start(
            "follow", {"player": "Steve"}, 30, scheduler.generation, continuous=True
        )
        assert new.status == "running"
        assert game.snapshot.action.id == new.data["action_id"] != old.data["action_id"]
    finally:
        await scheduler.close()


async def test_skill_timeout_does_not_wait_for_skill_that_delays_cancellation():
    entered = asyncio.Event()
    cancelled = asyncio.Event()
    release = asyncio.Event()
    finished = asyncio.Event()
    late_results = []

    async def linger(context, _):
        entered.set()
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            cancelled.set()
            await asyncio.wait_for(release.wait(), 5)
            late_results.append(
                await context.scheduler.start(
                    "follow", {"player": "Steve"}, 30, context.generation, continuous=True
                )
            )
            return SkillResult(status="succeeded", message="过期结果")
        finally:
            finished.set()

    game = MockBridge()
    scheduler = TaskScheduler(game, cancel_timeout=0.04)
    registry = basic_registry()
    registry.register(Skill("linger", "慢动作", NoParameters, linger, 0.04, True, "scheduler"))
    context = SkillContext(game, scheduler, "Steve", True, 0)
    pending = asyncio.create_task(registry.run("linger", {}, context))
    await asyncio.wait_for(entered.wait(), 5)
    try:
        await asyncio.wait_for(cancelled.wait(), 0.3)
        done, _ = await asyncio.wait({pending}, timeout=0.3)
        assert pending in done
        assert pending.result().status == "timed_out"
    finally:
        release.set()
        await pending
        await asyncio.wait_for(finished.wait(), 0.3)
        await scheduler.close()
    assert [result.status for result in late_results] == ["cancelled"]
    assert game.snapshot.action is None
    assert not scheduler._tasks


async def test_stale_success_waiting_inside_chat_cannot_delay_stop():
    game = ControlledChatBridge(gate_text="旧回复")
    scheduler = TaskScheduler(game)
    agent = Agent(
        game,
        MockModel([decision(reply="旧回复")]),
        basic_registry(),
        scheduler,
        Memory(None),
        "Steve",
    )
    pending = asyncio.create_task(agent.handle("Steve", "你好", 0))
    await asyncio.wait_for(game.entered.wait(), 5)
    try:
        stop = asyncio.create_task(agent.handle("Steve", "!stop", 0))
        done, _ = await asyncio.wait({stop}, timeout=0.3)
        assert stop in done
        assert game.replies == ["当前没有正在执行的动作。"]
        assert agent.memory.context("Steve") == [
            {"player": "Steve", "text": "!stop", "reply": "当前没有正在执行的动作。"}
        ]
    finally:
        game.release.set()
        await asyncio.gather(pending, stop)
        await scheduler.close()


async def test_visitor_history_does_not_replace_owner_plan():
    game = MockBridge()
    scheduler = TaskScheduler(game)
    agent = Agent(
        game,
        MockModel([decision(reply="房主回复"), decision(reply="访客回复")]),
        basic_registry(),
        scheduler,
        Memory(None),
        "Steve",
    )
    try:
        await agent.handle("Steve", "你好", 0)
        owner_plan = agent.last_plan
        await agent.handle("Alex", "你好", 0)
        assert agent.last_plan is owner_plan
        assert [plan.player for plan in agent.plan_history] == ["Steve", "Alex"]
        assert agent.active_plan is None
    finally:
        await scheduler.close()


async def test_survival_eat_timeout_releases_its_action_and_resumes_follow():
    world = SurvivalWorld(inventory={"bread": 1}, food=10.0)
    registry = build_survival_registry(world)

    async def timeout_eat(context, _):
        await asyncio.Future()

    registry.skills["eat_food"] = replace(
        registry.skills["eat_food"], execute=timeout_eat, timeout=0.04, cancellation="scheduler"
    )
    scheduler = TaskScheduler(world)
    agent = Agent(
        world,
        MockModel([decision("follow", player="Steve")]),
        registry,
        scheduler,
        Memory(None),
        "Steve",
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        original = world.snapshot.action.id
        await agent.survival.tick(agent)
        assert scheduler.stop_epoch == 0
        assert world.snapshot.action is not None
        assert world.snapshot.action.name == "follow"
        assert world.snapshot.action.id != original
    finally:
        await scheduler.close()


async def test_plan_history_keeps_the_reason_that_invalidated_its_generation():
    game = MockBridge()
    scheduler = TaskScheduler(game)
    model = ControlledModel([decision(reply="已经完成。")], block_index=0)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    pending = asyncio.create_task(agent.handle("Steve", "你好", 0))
    try:
        await asyncio.wait_for(model.entered.wait(), 5)
        await scheduler.stop()
        await scheduler.preempt()
        await pending
        assert scheduler.last_stop_reason == "preempted"
        assert agent.last_plan.stop_reason == "player_stop"
        assert not game.replies
    finally:
        await scheduler.close()


async def test_failed_bridge_chat_adds_no_memory_and_does_not_retry():
    class RejectChat(MockBridge):
        attempts = []

        async def chat(self, text):
            self.attempts.append(text)
            if text == "发送失败":
                raise GameError("Bridge 暂不可用")
            await super().chat(text)

    game = RejectChat()
    scheduler = TaskScheduler(game)
    model = MockModel([decision(reply="发送失败"), decision(reply="后来成功")])
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "你好", 0)
        assert agent.memory.context("Steve") == []
        await agent.handle("Steve", "在吗", 0)
        assert game.attempts == ["发送失败", "后来成功"]
        assert game.replies == ["后来成功"]
        assert agent.memory.context("Steve")[-1]["reply"] == "后来成功"
    finally:
        await scheduler.close()


async def test_stop_event_invalidates_queued_chat_before_first_state_lookup():
    class DelayedState(MockBridge):
        def __init__(self):
            super().__init__()
            self.reading = asyncio.Event()
            self.release = asyncio.Event()
            self.replied = asyncio.Event()

        async def state(self):
            if not self.reading.is_set():
                self.reading.set()
                await asyncio.wait_for(self.release.wait(), 5)
            return await super().state()

        async def chat(self, text):
            await super().chat(text)
            self.replied.set()

    game = DelayedState()
    game.emit("chat", player="Steve", text="跟着我")
    game.emit("chat", player="Steve", text="!stop")
    model = MockModel([decision("follow", player="Steve")])
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    running = asyncio.create_task(agent.run())
    try:
        await asyncio.wait_for(game.reading.wait(), 0.3)
        assert scheduler.generation == 1
        game.release.set()
        await asyncio.wait_for(game.replied.wait(), 0.3)
        assert not game.actions and not model.prompts
        assert game.replies == ["当前没有正在执行的动作。"]
    finally:
        game.release.set()
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)


@pytest.mark.parametrize("mode", ["timeout", "exception"])
async def test_failed_skill_without_a_submission_does_not_cancel_prior_follow(mode):
    release = asyncio.Event()
    tried_stop = asyncio.Event()
    late_results = []

    async def fail(context, _):
        if mode == "exception":
            raise RuntimeError("技能异常")
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            await asyncio.wait_for(release.wait(), 5)
            late_results.append(
                await context.scheduler.stop(expected_generation=context.generation)
            )
            tried_stop.set()
            raise

    game = MockBridge()
    scheduler = TaskScheduler(game)
    registry = basic_registry()
    registry.register(Skill("probe", "测试失败", NoParameters, fail, 0.04, True, "scheduler"))
    model = MockModel([decision("follow", player="Steve"), decision("probe")])
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        action_id = game.snapshot.action.id
        await agent.handle("Steve", "执行探测", 0)
        assert game.snapshot.action is not None and game.snapshot.action.id == action_id
        assert scheduler.generation == 0
        assert scheduler.active_generation == 0
        assert agent.last_plan.termination == "failed"
        if mode == "exception":
            assert "技能异常" in agent.last_plan.last_failure
            assert "技能异常" not in game.replies[-1]
            assert "没能确认结果" in game.replies[-1]
        else:
            assert "超时" in game.replies[-1]
            release.set()
            await asyncio.wait_for(tried_stop.wait(), 0.3)
            assert late_results[0].status == "cancelled"
            assert scheduler.generation == 0
            assert game.snapshot.action is not None and game.snapshot.action.id == action_id
    finally:
        release.set()
        await scheduler.close()


async def test_survival_timeout_can_resume_interrupted_unverified_navigation():
    class HoldFirstNavigation(MockBridge):
        first_started = asyncio.Event()

        async def submit(self, action_id, name, arguments, timeout):
            if not self.actions:
                action = Action(id=action_id, name=name, status="running")
                self.actions[action_id] = action
                self.snapshot.action = action
                self.first_started.set()
                return action
            return await super().submit(action_id, name, arguments, timeout)

    async def eat_timeout(context, _):
        await asyncio.Future()

    game = HoldFirstNavigation()
    game.snapshot.food = 10
    game.snapshot.inventory = [{"name": "bread", "count": 1}]
    scheduler = TaskScheduler(game)
    registry = create_registry()
    registry.skills["eat_food"] = Skill(
        "eat_food", "测试进食", NoParameters, eat_timeout, 0.04, True, "scheduler"
    )
    target = {"x": 7, "y": 64, "z": -4}
    model = MockModel([decision("navigate_to", **target), decision("navigate_to", **target)])
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    pending = asyncio.create_task(agent.handle("Steve", "走到 X 7 Y 64 Z -4", 0))
    try:
        await asyncio.wait_for(game.first_started.wait(), 0.3)
        assert await agent.survival.tick(agent)
        await pending
        assert [action.status for action in game.actions.values()] == ["cancelled", "succeeded"]
        assert game.snapshot.position == target
        assert [(p.plan_id, p.termination) for p in agent.plan_history] == [
            (1, "cancelled"),
            (2, "completed"),
        ]
        assert game.replies[-1] == "已到达 X 7 Y 64 Z -4。"
    finally:
        await scheduler.close()


async def test_continuous_monitor_cancels_when_bridge_never_returns_terminal_state():
    class LostUpdates(MockBridge):
        async def action(self, action_id):
            raise GameError("no updates")

    game = LostUpdates()
    scheduler = TaskScheduler(game)
    try:
        await scheduler.start("follow", {"player": "Steve"}, 0.02, 0, continuous=True)
        timer = game.pending.pop(scheduler.active[0])
        timer.cancel()
        await asyncio.wait_for(scheduler.monitor, 2)
        assert scheduler.active is None and game.snapshot.action is None
    finally:
        await scheduler.close()
