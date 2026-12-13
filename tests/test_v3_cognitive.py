"""End-to-end cognitive loop, task manager, and open-ended skill tests for MineCompanion v3."""

from __future__ import annotations

import asyncio

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.registry import SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, SkillResult, StrictModel
from companion.skills.catalog import create_registry
from companion.task_manager import TaskManager


class _ScanStubBridge(MockBridge):
    """MockBridge extended for explore_area, hunt_food, and collect_block drops."""

    def __init__(self, *, resources=None, entities=None, inventory=None, find_food=True):
        super().__init__()
        self.snapshot.resources = resources or []
        self.snapshot.entities = entities or []
        self.snapshot.inventory = inventory or []
        self.find_food = find_food
        self.explored_calls: list[dict] = []
        self.hunted_calls: list[dict] = []

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float):
        if action_id in self.actions:
            return self.actions[action_id]
        if name == "explore_area":
            self.explored_calls.append(dict(arguments))
            if self.find_food and arguments.get("category") == "food":
                data = {
                    "found_target": True,
                    "discovered": [
                        {
                            "kind": "block",
                            "name": "sweet_berry_bush",
                            "position": {"x": 9, "y": 64, "z": 5},
                        }
                    ],
                    "position": {"x": 8.0, "y": 64.0, "z": 5.0},
                }
                return self._record_action(action_id, name, "succeeded", data)
            data = {
                "found_target": False,
                "discovered": [],
                "position": {"x": 12.0, "y": 64.0, "z": 3.0},
            }
            return self._record_action(action_id, name, "succeeded", data)
        if name == "collect_block":
            block = arguments.get("block", "oak_log")
            count = int(arguments.get("count", 1))
            drop = "sweet_berries" if block == "sweet_berry_bush" else block
            self._add_item(drop, count)
            return self._record_action(
                action_id,
                name,
                "succeeded",
                {"block": block, "collected": count, "requested": count},
            )
        if name == "hunt_food":
            self.hunted_calls.append(dict(arguments))
            target = arguments.get("target") or "cow"
            drop = {"cow": "beef", "pig": "porkchop", "chicken": "chicken"}.get(target, "beef")
            count = int(arguments.get("count", 1))
            self._add_item(drop, count)
            return self._record_action(
                action_id, name, "succeeded", {"target": target, "hunted": 1, "collected": count}
            )
        return await super().submit(action_id, name, arguments, timeout)

    def _add_item(self, name: str, count: int) -> None:
        for item in self.snapshot.inventory:
            if item["name"] == name:
                item["count"] += count
                return
        self.snapshot.inventory.append({"name": name, "count": count})

    def _record_action(self, action_id: str, name: str, status: str, data: dict):
        from companion.schemas import Action

        action = Action(id=action_id, name=name, status=status, data=data)
        self.actions[action_id] = action
        self.snapshot.action = None
        if "position" in data:
            self.snapshot.position = dict(data["position"])
        self.emit("action", **action.model_dump())
        return action


async def test_open_ended_food_finding_chains_scan_explore_and_collect():
    bridge = _ScanStubBridge(find_food=True)
    registry = create_registry()
    scheduler = TaskScheduler(bridge)
    model = MockModel(
        [
            Decision(tool="scan_surroundings", arguments={}, reply=""),
            Decision(tool="explore_area", arguments={"category": "food", "distance": 12}, reply=""),
            Decision(
                tool="collect_block",
                arguments={"block": "sweet_berry_bush", "count": 2},
                reply="",
                continue_task=True,
            ),
            Decision(tool=None, arguments={}, reply="我在附近灌木丛里摘了 2 份甜浆果带回来啦。"),
        ]
    )
    agent = Agent(
        bridge,
        model,
        registry,
        scheduler,
        Memory(None),
        "Steve",
        cognitive_mode="advanced",
    )
    try:
        await agent.handle("Steve", "去附近找点吃的", scheduler.generation)
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "completed"
        assert [s.tool for s in agent.last_plan.steps] == [
            "scan_surroundings",
            "explore_area",
            "collect_block",
        ]
        inv = {item["name"]: item["count"] for item in bridge.snapshot.inventory}
        assert inv.get("sweet_berries", 0) >= 2
        assert "甜浆果" in bridge.replies[-1]
        assert "指个方向" not in bridge.replies[-1]
    finally:
        await scheduler.close()


async def test_open_ended_wandering_and_strategy_pivot_on_repeat():
    bridge = _ScanStubBridge(find_food=False)
    registry = create_registry()
    scheduler = TaskScheduler(bridge)
    model = MockModel(
        [
            Decision(tool="explore_area", arguments={"category": "any", "distance": 12}, reply=""),
            Decision(tool="explore_area", arguments={"category": "any", "distance": 12}, reply=""),
            Decision(tool="explore_area", arguments={"category": "any", "distance": 12}, reply=""),
            Decision(tool="scan_surroundings", arguments={}, reply=""),
            Decision(tool=None, arguments={}, reply="我在周围逛了一圈，这片空地暂时比较安静。"),
        ]
    )
    agent = Agent(
        bridge,
        model,
        registry,
        scheduler,
        Memory(None),
        "Steve",
        cognitive_mode="advanced",
    )
    try:
        await agent.handle("Steve", "随便在周围转一转", scheduler.generation)
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "completed"
        assert agent.last_plan.repeat_pivots >= 1
        assert [s.tool for s in agent.last_plan.steps] == [
            "explore_area",
            "explore_area",
            "scan_surroundings",
        ]
        assert "指个方向" not in bridge.replies[-1]
    finally:
        await scheduler.close()


async def test_seamless_task_switch_chat_during_follow_and_resume_progress():
    bridge = _ScanStubBridge()
    gate = asyncio.Event()
    step_calls = 0

    class SlowCollectParams(StrictModel):
        block: str
        count: int = 1

    async def slow_collect(context: SkillContext, params: SlowCollectParams) -> SkillResult:
        nonlocal step_calls
        step_calls += 1
        if step_calls == 1:
            gate.set()
            await asyncio.sleep(5)
            return SkillResult(status="cancelled", message="已取消")
        bridge._add_item(params.block, params.count)
        return SkillResult(status="succeeded", message=f"采集了 {params.count} 个 {params.block}")

    registry = create_registry()
    from dataclasses import replace

    registry.skills["collect_block"] = replace(
        registry.skills["collect_block"], parameters=SlowCollectParams, execute=slow_collect
    )
    scheduler = TaskScheduler(bridge)
    model = MockModel(
        [
            # Turn 1: chopping wood (preempted while slow_collect blocks)
            Decision(tool="collect_block", arguments={"block": "oak_log", "count": 4}, reply=""),
            # Turn 2: switch to follow without manual stop
            Decision(tool="follow", arguments={"player": "Steve"}, reply=""),
            # Turn 3: chat while following
            Decision(tool=None, arguments={}, reply="我正在跟着你散步呢。"),
            # Turn 4: resumed woodcutting executes collect_block step 2
            Decision(tool="collect_block", arguments={"block": "oak_log", "count": 4}, reply=""),
        ]
    )
    agent = Agent(bridge, model, registry, scheduler, Memory(None), "Steve")
    agent.runner.enable_deterministic = False
    try:
        task = asyncio.create_task(agent.handle("Steve", "帮我收集4个橡木原木", 0))
        await asyncio.wait_for(gate.wait(), timeout=2.0)

        # Switch directly to follow without asking player to manually stop.
        await agent.handle("Steve", "过来跟着我", scheduler.generation)
        await task

        assert bridge.snapshot.action is not None and bridge.snapshot.action.name == "follow"
        assert agent.task_manager.peek_paused() is not None
        assert all("先停止" not in reply for reply in bridge.replies)

        # Chatting during follow keeps follow running.
        await agent.handle("Steve", "你在做什么", scheduler.generation)
        assert bridge.snapshot.action is not None and bridge.snapshot.action.name == "follow"
        assert "跟着你散步" in bridge.replies[-1]

        # Resume the suspended woodcutting task seamlessly.
        await agent.handle("Steve", "继续刚才没完成的事情", scheduler.generation)
        inv = {item["name"]: item["count"] for item in bridge.snapshot.inventory}
        assert inv.get("oak_log", 0) >= 4
        assert agent.task_manager.peek_paused() is None
    finally:
        await scheduler.close()


async def test_queue_followup_task_executes_after_active_plan():
    bridge = _ScanStubBridge()
    started = asyncio.Event()
    release = asyncio.Event()

    class SlowMineParams(StrictModel):
        block: str
        count: int = 1

    async def gated_collect(context: SkillContext, params: SlowMineParams) -> SkillResult:
        if params.block == "stone":
            started.set()
            await asyncio.wait_for(release.wait(), timeout=2.0)
        bridge._add_item(params.block, params.count)
        return SkillResult(status="succeeded", message=f"获得了 {params.block}")

    registry = create_registry()
    from dataclasses import replace

    registry.skills["collect_block"] = replace(
        registry.skills["collect_block"], parameters=SlowMineParams, execute=gated_collect
    )
    scheduler = TaskScheduler(bridge)
    model = MockModel(
        [
            Decision(tool="collect_block", arguments={"block": "stone", "count": 1}, reply=""),
            Decision(tool="hunt_food", arguments={"target": "cow", "count": 1}, reply=""),
        ]
    )
    agent = Agent(bridge, model, registry, scheduler, Memory(None), "Steve")
    agent.runner.enable_deterministic = False
    try:
        t1 = asyncio.create_task(agent.handle("Steve", "挖1个石头", 0))
        await asyncio.wait_for(started.wait(), timeout=2.0)

        await agent.handle("Steve", "顺便帮我找点吃的", scheduler.generation)
        assert "紧接着就去办" in bridge.replies[-1]
        assert len(agent.task_manager.task_queue) == 1

        release.set()
        await t1

        inv = {item["name"]: item["count"] for item in bridge.snapshot.inventory}
        assert inv.get("stone", 0) >= 1
        assert inv.get("beef", 0) >= 1
        assert len(agent.task_manager.task_queue) == 0
    finally:
        await scheduler.close()


def test_registry_resolve_and_task_manager_classification():
    registry = create_registry()
    assert registry.resolve("FOLLOW") is registry.skills["follow"]
    assert registry.resolve("hunt_food") is registry.skills["hunt_food"]

    # Open-ended switch during help_needed is classified as command, while cooperation ack is chat.
    assert (
        TaskManager.classify_turn(
            "那你去附近找点吃的",
            has_active_plan=False,
            has_paused=True,
            has_help=True,
            has_active_action=False,
            asks_position=False,
            is_hypothetical_msg=False,
        )
        == "command"
    )
    assert (
        TaskManager.classify_turn(
            "我去找一下，等我一会儿。",
            has_active_plan=False,
            has_paused=True,
            has_help=True,
            has_active_action=False,
            asks_position=False,
            is_hypothetical_msg=False,
        )
        == "chat"
    )


async def test_food_category_feedback_and_new_phrasings_in_lightweight_mode():
    game = _ScanStubBridge()
    scheduler = TaskScheduler(game)
    model = MockModel(
        [
            Decision(tool="explore_area", arguments={"category": "food"}, reply=""),
            Decision(tool="collect_block", arguments={"block": "sweet_berry_bush"}, reply=""),
            Decision(tool="follow", arguments={"player": "Steve"}, reply=""),
            Decision(tool=None, arguments={}, reply="山顶的晚霞很美。"),
        ]
    )
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "给咱俩弄点路上能垫肚子的吧", 0)
        assert game.snapshot.inventory == [{"name": "sweet_berries", "count": 1}]
        await agent.handle("Steve", "贴着我的脚步走", scheduler.generation)
        action = game.snapshot.action
        assert action and action.name == "follow"
        await agent.handle("Steve", "山顶的晚霞好看吗？", scheduler.generation)
        assert game.snapshot.action.id == action.id
        await agent.pause_task()
        await agent.pause_task()
        assert await agent.resume_paused(scheduler.generation)
        assert agent.task_manager.peek_paused() is None
    finally:
        await scheduler.close()


async def test_food_search_switches_after_empty_direction_without_requiring_coordinates():
    game = _ScanStubBridge(find_food=False)
    scheduler = TaskScheduler(game)
    model = MockModel(
        [
            Decision(tool="explore_area", arguments={"category": "food", "heading": 0}, reply=""),
            Decision(tool="explore_area", arguments={"category": "food", "heading": 2}, reply=""),
            Decision(tool=None, arguments={}, reply="这两边暂时没找到补给。"),
        ]
    )
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "能替大家搜罗点口粮吗？", 0)
        assert [a["heading"] for a in game.explored_calls] == [0, 2]
        assert "换个方向" in model.prompts[1][-1]["content"]
        assert not game.snapshot.inventory
    finally:
        await scheduler.close()
