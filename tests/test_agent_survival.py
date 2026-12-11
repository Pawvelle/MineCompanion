"""Simulated proactive survival, preemption, and resume tests.

All world states and eat_food / collect_block / craft_item skills in this
module are explicit test doubles pending feature/integration merge.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

from pydantic import Field

from companion.agent import Agent
from companion.mcdata import load_game_data
from companion.memory import Memory
from companion.mock import MockModel
from companion.registry import Skill, SkillContext, SkillRegistry
from companion.scheduler import TaskScheduler
from companion.schemas import (
    ACTIVE,
    Action,
    Decision,
    Event,
    NearbyEntity,
    SkillResult,
    State,
    StrictModel,
)
from companion.skills.basic import basic_registry
from companion.skills.catalog import create_registry
from companion.survival import SurvivalConfig, SurvivalMonitor


class EatParams(StrictModel):
    item: str


class CollectParams(StrictModel):
    block: str
    count: int = Field(default=1, ge=1, le=64)


class SurvivalWorld:
    """Simulated GameClient supporting continuous follow, eat_food delay, and threats."""

    def __init__(self, *, inventory=None, food=20.0, health=20.0, eat_delay=0.0):
        self.data = load_game_data("26.1")
        self.inv: dict[str, int] = dict(inventory or {})
        self.eat_delay = eat_delay
        self.snapshot = State(
            connected=True,
            username="MineCompanion",
            version="simulated-26.1",
            position={"x": 1.0, "y": 64.0, "z": 1.0},
            health=health,
            food=food,
            players=["Steve"],
        )
        self._sync()
        self.history: list[Event] = []
        self.session = uuid4().hex
        self.replies: list[str] = []
        self.actions: dict[str, Action] = {}

    def _sync(self) -> None:
        self.snapshot.inventory = [
            {"name": k, "count": v} for k, v in sorted(self.inv.items()) if v > 0
        ]

    def emit(self, kind, **data) -> None:
        self.history.append(
            Event(seq=len(self.history) + 1, session=self.session, type=kind, data=data)
        )

    async def state(self) -> State:
        self._sync()
        return self.snapshot.model_copy(deep=True)

    async def events(self, after: int) -> list[Event]:
        return self.history[after:]

    async def chat(self, text: str) -> None:
        self.replies.append(text)

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        if self.snapshot.action:
            return Action(id=action_id, name=name, status="failed", reason="动作冲突。")
        if name == "follow":
            action = Action(id=action_id, name=name, status="running")
            self.snapshot.action = action
            self.actions[action_id] = action
            return action
        action = Action(id=action_id, name=name, status="succeeded")
        self.actions[action_id] = action
        return action

    async def action(self, action_id: str) -> Action:
        return self.actions[action_id]

    async def cancel(self, action_id: str) -> Action:
        action = self.actions.get(action_id) or Action(id=action_id, name="", status="cancelled")
        if action.status in ACTIVE:
            action.status = "cancelled"
        if self.snapshot.action and self.snapshot.action.id == action_id:
            self.snapshot.action = None
        self.actions[action_id] = action
        return action


def build_survival_registry(world: SurvivalWorld, *, include_eat: bool = True) -> SkillRegistry:
    registry = basic_registry()

    async def collect_block(context: SkillContext, params: CollectParams) -> SkillResult:
        await asyncio.sleep(0.02)
        if context.generation != context.scheduler.generation:
            return SkillResult(status="cancelled", message="已中断")
        world.inv[params.block] = world.inv.get(params.block, 0) + params.count
        return SkillResult(
            status="succeeded",
            message=f"采集 {params.block}×{params.count}",
            data={"collected": params.count},
        )

    registry.register(
        Skill("collect_block", "采集方块", CollectParams, collect_block, 30, True, "scheduler")
    )

    if include_eat:

        async def eat_food(context: SkillContext, params: EatParams) -> SkillResult:
            if world.eat_delay:
                await asyncio.sleep(world.eat_delay)
            if context.generation != context.scheduler.generation:
                return SkillResult(status="cancelled", message="进食已取消")
            if world.inv.get(params.item, 0) <= 0:
                return SkillResult(status="failed", message=f"背包没有 {params.item}")
            spec = world.data.food_info(params.item)
            gain = spec.food_points if spec else 4.0
            world.inv[params.item] -= 1
            if world.inv[params.item] <= 0:
                world.inv.pop(params.item, None)
            world.snapshot.food = min(20.0, (world.snapshot.food or 0.0) + gain)
            return SkillResult(
                status="succeeded",
                message=f"吃下了 {params.item}",
                data={"item": params.item, "food": world.snapshot.food},
            )

        registry.register(
            Skill("eat_food", "进食恢复饥饿", EatParams, eat_food, 10, True, "scheduler")
        )

    return registry


async def test_auto_eat_preempts_follow_and_resumes():
    world = SurvivalWorld(inventory={"rotten_flesh": 5, "cooked_beef": 1}, food=10.0)
    registry = build_survival_registry(world)
    scheduler = TaskScheduler(world)
    monitor = SurvivalMonitor(SurvivalConfig(eat_threshold=12.0, eat_cooldown=0.0))
    model = MockModel([Decision(tool="follow", reply="", arguments={"player": "Steve"})])
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve", survival=monitor)

    try:
        await agent.handle("Steve", "跟着我", 0)
        first_action = world.snapshot.action
        assert first_action is not None and first_action.name == "follow"

        acted = await monitor.tick(agent)
        assert acted is True
        # Ate cooked_beef (8 foodPoints) rather than rotten_flesh, then resumed follow!
        assert world.inv.get("cooked_beef", 0) == 0
        assert world.inv.get("rotten_flesh") == 5
        assert world.snapshot.food == 18.0
        assert world.snapshot.action is not None
        assert world.snapshot.action.name == "follow"
        assert world.snapshot.action.id != first_action.id
    finally:
        await scheduler.close()


async def test_auto_eat_preempts_plan_and_resumes_remaining_steps():
    world = SurvivalWorld(inventory={"bread": 1}, food=10.0)
    registry = build_survival_registry(world)
    scheduler = TaskScheduler(world)
    monitor = SurvivalMonitor(SurvivalConfig(eat_threshold=12.0, eat_cooldown=0.0))
    model = MockModel(
        [
            Decision(
                tool="collect_block",
                reply="",
                arguments={"block": "oak_log", "count": 2},
                continue_task=True,
            ),
            Decision(
                tool="collect_block",
                reply="",
                arguments={"block": "oak_log", "count": 2},
                continue_task=False,
            ),
        ]
    )
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve", survival=monitor)

    task = asyncio.create_task(agent.handle("Steve", "帮我采木头", 0))
    # Let step 1 enter collect_block (0.02s) so active_plan is live, then trigger survival tick.
    await asyncio.sleep(0.005)
    acted = await monitor.tick(agent)
    await task

    assert acted is True
    assert world.inv.get("bread", 0) == 0
    assert world.snapshot.food == 15.0
    assert world.inv.get("oak_log", 0) >= 2
    assert agent.last_plan is not None and agent.last_plan.termination == "completed"


async def test_player_stop_during_auto_eat_never_resumes():
    world = SurvivalWorld(inventory={"bread": 1}, food=8.0, eat_delay=0.04)
    registry = build_survival_registry(world)
    scheduler = TaskScheduler(world)
    monitor = SurvivalMonitor(SurvivalConfig(eat_threshold=12.0, eat_cooldown=0.0))
    model = MockModel([Decision(tool="follow", reply="", arguments={"player": "Steve"})])
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve", survival=monitor)

    try:
        await agent.handle("Steve", "跟着我", 0)
        first_action = world.snapshot.action
        assert first_action is not None

        eat_task = asyncio.create_task(monitor.tick(agent))
        await asyncio.sleep(0.01)
        await agent.handle("Steve", "!stop", 0)
        await eat_task

        assert scheduler.stop_epoch == 1
        assert world.snapshot.action is None
        assert monitor.suspended is None
    finally:
        await scheduler.close()


async def test_skips_cleanly_without_eat_skill_and_alerts_on_nearby_threat():
    world = SurvivalWorld(inventory={}, food=8.0, health=18.0)
    world.snapshot.entities = [
        NearbyEntity(
            name="creeper", position={"x": 3.0, "y": 64.0, "z": 1.0}, distance=2.5, threat=True
        )
    ]
    registry = build_survival_registry(world, include_eat=False)
    scheduler = TaskScheduler(world)
    monitor = SurvivalMonitor(SurvivalConfig(eat_threshold=12.0, danger_cooldown=30.0))
    agent = Agent(world, MockModel(), registry, scheduler, Memory(None), "Steve", survival=monitor)

    acted = await monitor.tick(agent)
    assert acted is False
    assert any("苦力怕" in msg for msg in world.replies)
    assert any("没有可吃的食物" in msg for msg in world.replies)


class EatFoodAliasParams(StrictModel):
    food: str


async def test_eat_food_adapts_param_name_and_respects_generation_change():
    world = SurvivalWorld(inventory={"bread": 1}, food=8.0, eat_delay=0.04)
    registry = build_survival_registry(world, include_eat=False)

    async def eat_food_alias(context: SkillContext, params: EatFoodAliasParams) -> SkillResult:
        if world.eat_delay:
            await asyncio.sleep(world.eat_delay)
        world.inv[params.food] -= 1
        world.snapshot.food = 13.0
        return SkillResult(status="succeeded", data={"item": params.food})

    registry.register(
        Skill("eat_food", "进食", EatFoodAliasParams, eat_food_alias, 10, True, "scheduler")
    )
    scheduler = TaskScheduler(world)
    monitor = SurvivalMonitor(SurvivalConfig(eat_threshold=12.0, eat_cooldown=0.0))
    model = MockModel([Decision(tool="follow", reply="", arguments={"player": "Steve"})])
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve", survival=monitor)

    try:
        await agent.handle("Steve", "跟着我", 0)
        first_action = world.snapshot.action
        assert first_action is not None

        eat_task = asyncio.create_task(monitor.tick(agent))
        await asyncio.sleep(0.01)
        # Another preemption increments generation during eat_food -> must NOT resume old follow.
        await scheduler.preempt()
        await eat_task
        assert world.snapshot.action is None
    finally:
        await scheduler.close()


async def test_retreat_defers_follow_until_both_positions_are_safe():
    world = SurvivalWorld()
    scheduler = TaskScheduler(world)
    model = MockModel([Decision(tool="follow", reply="", arguments={"player": "Steve"})])
    agent = Agent(world, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        original = world.snapshot.action.id
        world.snapshot.player_positions["Steve"] = {"x": 3, "y": 64, "z": 2}
        threat = NearbyEntity(
            name="zombie", position={"x": 3, "y": 64, "z": 1}, distance=2, threat=True
        )
        world.snapshot.entities = [threat]
        assert await agent.survival.tick(agent)
        assert world.actions[original].status == "cancelled"
        assert agent.paused_task.resume_when_safe
        world.snapshot.position["x"] = -8
        threat.distance = 11
        await agent._background_tick()
        assert world.snapshot.action is None
        world.snapshot.entities.clear()
        await agent._background_tick()
        assert world.snapshot.action.name == "follow"
        assert world.snapshot.action.id != original
        assert agent.paused_task is None
    finally:
        await scheduler.close()


async def test_explicit_stop_blocks_retreat_resume_and_death_discards_old_task():
    world = SurvivalWorld()
    scheduler = TaskScheduler(world)
    model = MockModel([Decision(tool="follow", reply="", arguments={"player": "Steve"})])
    agent = Agent(world, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        world.snapshot.entities = [
            NearbyEntity(name="zombie", position={"x": 3, "y": 64, "z": 1}, distance=2, threat=True)
        ]
        assert await agent.survival.tick(agent)
        await agent.pause_task()
        world.snapshot.entities.clear()
        await agent._background_tick()
        assert world.snapshot.action is None
        assert not agent.paused_task.resume_when_safe
        await agent._invalidate(death=True)
        assert agent.paused_task is None
        assert not await agent.resume_paused(scheduler.generation)
    finally:
        await scheduler.close()
