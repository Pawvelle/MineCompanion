"""Integration tests for Phase 4 Python skills, catalog, survival, and closed-loop tasks.

All world interactions in this test file use an explicit GameClient double (`FakeBridge`)
rather than a live Minecraft server.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from companion.agent import Agent
from companion.mcdata import load_game_data
from companion.memory import Memory
from companion.mock import MockModel
from companion.planner import parse_goal_intent
from companion.registry import SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Action, Decision, Resource, State
from companion.skills.catalog import create_registry
from companion.survival import SurvivalConfig, SurvivalMonitor


class FakeBridge:
    """In-memory GameClient double simulating real Bridge actions for Phase 4 skills."""

    def __init__(
        self,
        *,
        inventory: Mapping[str, int] | None = None,
        resources: list[str] | None = None,
        food: float = 20.0,
        players: list[str] | None = None,
        action_delay: float = 0.01,
    ) -> None:
        self.data = load_game_data("26.1")
        self.inv: dict[str, int] = dict(inventory or {})
        self.world_blocks: list[str] = list(
            resources if resources is not None else ["oak_log", "stone"]
        )
        self.hidden_blocks: list[str] = []
        self.food = food
        self.players = list(players if players is not None else ["Steve"])
        self.action_delay = action_delay
        self.connected = True
        self.position = {"x": 0.0, "y": 64.0, "z": 0.0}
        self.active_action: Action | None = None
        self.actions: dict[str, Action] = {}
        self.replies: list[str] = []
        self.submissions: list[tuple[str, dict]] = []
        self.cancellations: list[str] = []
        self.break_wooden_pick_on_stone = False
        self.confirm_player_pickup = True
        self._placed_table = False
        self._placed_furnace = False

    def _sync_inventory(self) -> list[dict]:
        return [{"name": k, "count": v} for k, v in sorted(self.inv.items()) if v > 0]

    async def state(self) -> State:
        return State(
            connected=self.connected,
            username="MineCompanion",
            version="fake-bridge",
            position=dict(self.position) if self.connected else None,
            health=20.0,
            food=self.food,
            inventory=self._sync_inventory(),
            players=list(self.players),
            action=self.active_action,
            resources=[
                Resource(name=b, position={"x": float(i + 2), "y": 64.0, "z": 0.0})
                for i, b in enumerate(self.world_blocks)
            ],
        )

    async def events(self, after: int) -> list:
        return []

    async def chat(self, text: str) -> None:
        if not self.connected:
            raise RuntimeError("disconnected")
        self.replies.append(text)

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        self.submissions.append((name, dict(arguments)))
        running = Action(id=action_id, name=name, status="running")
        self.actions[action_id] = running
        self.active_action = running
        if self.action_delay > timeout:
            await asyncio.sleep(timeout)
            return await self._finish(action_id, "timed_out", "动作执行超时。", {})

        await asyncio.sleep(self.action_delay)
        if action_id in self.cancellations or self.actions[action_id].status == "cancelled":
            return self.actions[action_id]

        if name == "follow":
            return running

        status, reason, data = self._execute(name, arguments)
        return await self._finish(action_id, status, reason, data)

    async def action(self, action_id: str) -> Action:
        return self.actions[action_id]

    async def cancel(self, action_id: str) -> Action:
        self.cancellations.append(action_id)
        act = self.actions.get(action_id)
        if act is None:
            act = Action(id=action_id, name="", status="cancelled")
            self.actions[action_id] = act
        if act.status in {"accepted", "running"}:
            act.status = "cancelled"
            act.reason = "动作已停止。"
            if self.active_action and self.active_action.id == action_id:
                self.active_action = None
        return act

    async def _finish(self, action_id: str, status: str, reason: str | None, data: dict) -> Action:
        act = self.actions[action_id]
        if act.status not in {"accepted", "running"}:
            return act
        act.status = status  # type: ignore[assignment]
        act.reason = reason
        act.data = data
        if self.active_action and self.active_action.id == action_id:
            self.active_action = None
        return act

    def _execute(self, name: str, args: dict) -> tuple[str, str | None, dict]:
        if name == "navigate_to":
            self.position = {axis: float(args[axis]) for axis in "xyz"}
            return "succeeded", None, {"position": dict(self.position)}

        if name == "collect_block":
            block = args["block"]
            count = args["count"]
            if block not in self.world_blocks:
                return "failed", f"附近没有找到可采集的 {block}。", {"collected": 0}
            if not self.data.can_harvest(block, self.inv):
                return (
                    "failed",
                    f"采集 {block} 缺少合适工具。",
                    {"missing_tool": True, "collected": 0},
                )
            drops = self.data.block_drops(block)
            drop_item = drops[0] if drops else block
            if (
                block == "stone"
                and self.break_wooden_pick_on_stone
                and self.inv.get("wooden_pickaxe", 0) > 0
            ):
                self.break_wooden_pick_on_stone = False
                self.inv["wooden_pickaxe"] -= 1
                if self.inv["wooden_pickaxe"] <= 0:
                    del self.inv["wooden_pickaxe"]
                self.inv[drop_item] = self.inv.get(drop_item, 0) + 1
                return "succeeded", None, {"block": block, "collected": 1, "tool_broken": True}
            self.inv[drop_item] = self.inv.get(drop_item, 0) + count
            return "succeeded", None, {"block": block, "collected": count}

        if name == "craft_item":
            item = args["item"]
            count = args["count"]
            recipes = self.data.recipes_for(item)
            if not recipes:
                return "failed", f"物品 {item} 不存在配方。", {"crafted": 0}
            chosen = next(
                (
                    r
                    for r in recipes
                    if all(self.inv.get(k, 0) >= v for k, v in r.ingredients.items())
                ),
                None,
            )
            if chosen is None:
                return (
                    "failed",
                    f"合成 {item} 材料不足。",
                    {"missing_ingredients": True, "crafted": 0},
                )
            if (
                chosen.requires_table
                and not self._placed_table
                and "crafting_table" not in self.world_blocks
            ):
                if self.inv.get("crafting_table", 0) <= 0:
                    return "failed", "合成需要工作台。", {"requires_table": True, "crafted": 0}
                self.inv["crafting_table"] -= 1
                if self.inv["crafting_table"] <= 0:
                    del self.inv["crafting_table"]
                self._placed_table = True
                self.world_blocks.append("crafting_table")
            batches = 0
            gained = 0
            while gained < count and all(
                self.inv.get(k, 0) >= v for k, v in chosen.ingredients.items()
            ):
                for k, v in chosen.ingredients.items():
                    self.inv[k] -= v
                    if self.inv[k] <= 0:
                        del self.inv[k]
                self.inv[item] = self.inv.get(item, 0) + chosen.output_count
                gained += chosen.output_count
                batches += 1
            return "succeeded", None, {"item": item, "crafted": gained}

        if name == "smelt_item":
            inp, out, count = args["input"], args["output"], args["count"]
            if self.inv.get(inp, 0) <= 0:
                return (
                    "failed",
                    f"缺少待烧炼物品 {inp}。",
                    {"missing_ingredients": True, "smelted": 0},
                )
            if not self._placed_furnace and "furnace" not in self.world_blocks:
                if self.inv.get("furnace", 0) <= 0:
                    return "failed", "缺少熔炉 furnace。", {"requires_furnace": True, "smelted": 0}
                self.inv["furnace"] -= 1
                if self.inv["furnace"] <= 0:
                    del self.inv["furnace"]
                self._placed_furnace = True
                self.world_blocks.append("furnace")
            fuel = args.get("fuel") or next(
                (
                    f
                    for f in ("coal", "charcoal", "oak_planks", "oak_log")
                    if self.inv.get(f, 0) > 0
                ),
                None,
            )
            if not fuel:
                return "failed", "缺少熔炉燃料。", {"missing_fuel": True, "smelted": 0}
            smelted = min(count, self.inv[inp])
            self.inv[inp] -= smelted
            if self.inv[inp] <= 0:
                del self.inv[inp]
            self.inv[fuel] -= 1
            if self.inv[fuel] <= 0:
                del self.inv[fuel]
            self.inv[out] = self.inv.get(out, 0) + smelted
            return "succeeded", None, {"input": inp, "output": out, "smelted": smelted}

        if name == "give_item":
            item, player, count = args["item"], args["player"], args["count"]
            if player not in self.players:
                return (
                    "failed",
                    f"找不到指定玩家 {player}。",
                    {"dropped_count": 0, "confirmed_received": False},
                )
            if self.inv.get(item, 0) < count:
                return (
                    "failed",
                    "物品数量不足。",
                    {"dropped_count": 0, "confirmed_received": False},
                )
            self.inv[item] -= count
            if self.inv[item] <= 0:
                del self.inv[item]
            delivery_status = (
                "confirmed_picked_up" if self.confirm_player_pickup else "dropped_unconfirmed"
            )
            return (
                "succeeded",
                None,
                {
                    "item": item,
                    "player": player,
                    "dropped_count": count,
                    "confirmed_received": self.confirm_player_pickup,
                    "delivery_status": delivery_status,
                },
            )

        if name == "eat_food":
            food = args.get("food") or "bread"
            if self.inv.get(food, 0) <= 0:
                return "failed", f"背包中没有 {food}。", {"consumed": 0}
            self.inv[food] -= 1
            if self.inv[food] <= 0:
                del self.inv[food]
            before = self.food
            self.food = min(20.0, self.food + 5.0)
            return (
                "succeeded",
                None,
                {
                    "food": food,
                    "food_before": before,
                    "food_after": self.food,
                    "consumed": 1,
                },
            )

        if name == "explore_area":
            self.position["x"] += float(args.get("distance", 16))
            for hidden in list(self.hidden_blocks):
                if hidden not in self.world_blocks:
                    self.world_blocks.append(hidden)
            self.hidden_blocks.clear()
            return (
                "succeeded",
                None,
                {
                    "position": dict(self.position),
                    "found_target": args.get("target") in self.world_blocks,
                },
            )

        return "failed", f"未知动作 {name}", {}


def test_catalog_registers_all_phase4_skills_with_strict_schemas_and_permissions():
    registry = create_registry()
    expected = {
        "follow",
        "stop",
        "get_state",
        "navigate_to",
        "collect_block",
        "craft_item",
        "smelt_item",
        "give_item",
        "eat_food",
        "explore_area",
    }
    assert expected <= set(registry.skills)
    assert {"hunt_food", "scan_surroundings"} <= set(registry.skills)
    for name in (expected - {"get_state"}) | {"hunt_food"}:
        assert registry.skills[name].owner_only is True
        assert registry.skills[name].cancellation == "scheduler"


async def test_phase4_skills_permission_validation_and_execution():
    game = FakeBridge(
        inventory={"raw_iron": 2, "coal": 1, "furnace": 1, "bread": 2},
        resources=["oak_log"],
        food=10.0,
    )
    scheduler = TaskScheduler(game)
    registry = create_registry()
    owner = SkillContext(game, scheduler, "Steve", True, 0)
    guest = SkillContext(game, scheduler, "Alex", False, 0)

    try:
        # Guest rejected for every mutating skill.
        for skill_name, args in (
            ("collect_block", {"block": "oak_log", "count": 1}),
            ("craft_item", {"item": "stick", "count": 4}),
            ("smelt_item", {"item": "iron_ingot", "count": 1}),
            ("give_item", {"item": "bread", "player": "Steve", "count": 1}),
            ("eat_food", {}),
            ("explore_area", {"target": "stone"}),
        ):
            res = await registry.run(skill_name, args, guest)
            assert res.status == "failed" and "授权玩家" in res.message

        # Invalid arguments rejected at boundary.
        bad_collect = await registry.run("collect_block", {"block": "oak_log", "count": 0}, owner)
        assert bad_collect.status == "failed"
        bad_craft = await registry.run("craft_item", {"item": "not_an_item", "count": 1}, owner)
        assert bad_craft.status == "failed"
        bad_give = await registry.run(
            "give_item", {"item": "bread", "player": "Bad Player", "count": 1}, owner
        )
        assert bad_give.status == "failed"

        # Execute each skill through scheduler.
        r1 = await registry.run("collect_block", {"block": "oak_log", "count": 2}, owner)
        assert r1.status == "succeeded" and game.inv["oak_log"] == 2

        r2 = await registry.run("craft_item", {"item": "oak_planks", "count": 4}, owner)
        assert r2.status == "succeeded" and game.inv["oak_planks"] == 4

        r3 = await registry.run("smelt_item", {"item": "raw_iron", "count": 2}, owner)
        assert r3.status == "succeeded" and game.inv["iron_ingot"] == 2

        game.confirm_player_pickup = False
        r4 = await registry.run(
            "give_item", {"item": "iron_ingot", "player": "Steve", "count": 1}, owner
        )
        assert r4.status == "succeeded"
        assert r4.data["dropped_count"] == 1
        assert r4.data["confirmed_received"] is False
        assert "暂未确认" in r4.message

        r5 = await registry.run("eat_food", {}, owner)
        assert r5.status == "succeeded" and game.food == 15.0

        r6 = await registry.run("explore_area", {"target": "stone", "distance": 12}, owner)
        assert r6.status == "succeeded" and game.position["x"] == 12.0
    finally:
        await scheduler.close()


async def test_skill_cancellation_timeout_and_generation_isolation():
    game = FakeBridge(inventory={"oak_log": 1}, resources=["oak_log"], action_delay=5.0)
    scheduler = TaskScheduler(game)
    registry = create_registry()
    ctx_gen0 = SkillContext(game, scheduler, "Steve", True, 0)

    try:
        task = asyncio.create_task(
            registry.run("collect_block", {"block": "oak_log", "count": 1}, ctx_gen0)
        )
        async with asyncio.timeout(5):
            while game.active_action is None:
                await asyncio.sleep(0.01)
        stop_res = await scheduler.stop()
        assert stop_res.status == "cancelled"
        assert (await task).status == "cancelled"
        # Stale generation cannot execute new skill.
        stale_res = await registry.run("collect_block", {"block": "oak_log", "count": 1}, ctx_gen0)
        assert stale_res.status == "cancelled"

        # Timeout check with fresh generation.
        ctx_gen1 = SkillContext(game, scheduler, "Steve", True, scheduler.generation)
        timeout_res = await scheduler.start(
            "collect_block", {"block": "oak_log", "count": 1}, 0.02, ctx_gen1.generation
        )
        assert timeout_res.status == "timed_out"
    finally:
        await scheduler.close()


def test_parse_goal_intent_handles_smelting_and_eating():
    data = load_game_data("26.1")
    assert parse_goal_intent(data, "帮我烧炼铁矿石", "Steve") == ("iron_ingot", 1, None)
    assert parse_goal_intent(data, "饿了吃个面包", "Steve") == (None, 1, None)


async def test_level4_stone_pickaxe_closed_loop_with_production_skills():
    game = FakeBridge(inventory={}, resources=["oak_log", "stone"])
    model = MockModel(
        [
            Decision(
                reply="",
                tool="collect_block",
                arguments={"block": "oak_log", "count": 3},
                continue_task=True,
            )
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve", max_steps=15)

    try:
        await agent.handle("Steve", "帮我从零开始制作一把石镐，然后拿过来交给我。", 0)
        plan = agent.last_plan
        assert plan is not None
        assert plan.termination == "completed"
        assert plan.delivered is True
        assert game.inv.get("stone_pickaxe", 0) == 0
        assert any(s.tool == "give_item" and s.status == "succeeded" for s in plan.steps)
        assert game.replies[-1] == "石镐已经交到你手上了。"
    finally:
        await scheduler.close()


async def test_level5_explore_tool_break_recovery_and_survival_resume():
    # Missing stone triggers explore_area -> hidden stone found; broken pick -> recrafted.
    game = FakeBridge(inventory={}, resources=["oak_log"])
    game.hidden_blocks = ["stone"]
    game.break_wooden_pick_on_stone = True
    model = MockModel(
        [
            Decision(
                reply="",
                tool="collect_block",
                arguments={"block": "oak_log", "count": 3},
                continue_task=True,
            )
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve", max_steps=15)

    try:
        await agent.handle("Steve", "帮我做一把石镐。", 0)
        plan = agent.last_plan
        assert plan is not None
        assert plan.termination == "completed"
        assert game.inv.get("stone_pickaxe", 0) >= 1
        assert any(s.tool == "explore_area" for s in plan.steps)
    finally:
        await scheduler.close()

    # 2. SurvivalMonitor preempts follow, runs production eat_food, and resumes follow!
    game2 = FakeBridge(inventory={"bread": 2, "rotten_flesh": 3}, food=10.0, action_delay=0.01)
    scheduler2 = TaskScheduler(game2)
    registry2 = create_registry()
    agent2 = Agent(
        game2,
        MockModel([]),
        registry2,
        scheduler2,
        Memory(None),
        "Steve",
        survival=SurvivalMonitor(SurvivalConfig(eat_threshold=12.0)),
    )
    try:
        follow_res = await registry2.run(
            "follow",
            {"player": "Steve"},
            SkillContext(game2, scheduler2, "Steve", True, 0),
        )
        assert follow_res.status == "running"
        acted = await agent2.survival.tick(agent2)
        assert acted is True
        assert game2.food == 15.0
        assert game2.inv["bread"] == 1
        assert game2.active_action is not None and game2.active_action.name == "follow"
    finally:
        await scheduler2.close()


def test_filter_tools_excludes_navigate_on_pure_item_goal_but_keeps_compound():
    game = FakeBridge()
    scheduler = TaskScheduler(game)
    agent = Agent(game, MockModel([]), create_registry(), scheduler, Memory(None), "Steve")
    all_tools = list(agent.registry.skills)

    pure_item_plan = agent.runner.create_plan(
        goal="帮我从零开始制作一把石镐，然后拿过来交给我。",
        player="Steve",
        owner=True,
        generation=0,
        max_steps=15,
    )
    filtered_pure = agent.runner._filter_tools_for_plan(pure_item_plan, all_tools)
    assert "navigate_to" not in filtered_pure
    assert "follow" not in filtered_pure
    assert "get_state" not in filtered_pure
    assert "collect_block" in filtered_pure

    compound_plan = agent.runner.create_plan(
        goal="走到 X 7 Y 64 Z -4，然后采集2个橡木原木。",
        player="Steve",
        owner=True,
        generation=0,
        max_steps=15,
    )
    filtered_compound = agent.runner._filter_tools_for_plan(compound_plan, all_tools)
    assert "navigate_to" in filtered_compound
    assert "collect_block" in filtered_compound


async def test_planner_crafts_portable_crafting_table_when_nearby_table_unreachable():
    class UnreachableTableBridge(FakeBridge):
        def __init__(self) -> None:
            super().__init__(
                inventory={"oak_planks": 4, "cobblestone": 8},
                resources=["crafting_table"],
            )
            self.craft_calls: list[str] = []

        def _execute(self, name: str, args: dict) -> tuple[str, str | None, dict]:
            if name == "craft_item":
                self.craft_calls.append(args["item"])
                if (
                    args["item"] == "furnace"
                    and not self._placed_table
                    and self.inv.get("crafting_table", 0) <= 0
                ):
                    return (
                        "failed",
                        "合成 furnace 需要工作台，附近和背包均无 crafting_table。",
                        {"crafted": 0, "requires_table": True},
                    )
                if args["item"] == "furnace" and self.inv.get("crafting_table", 0) > 0:
                    self.inv["crafting_table"] -= 1
                    if self.inv["crafting_table"] <= 0:
                        del self.inv["crafting_table"]
                    self._placed_table = True
            return super()._execute(name, args)

    game = UnreachableTableBridge()
    scheduler = TaskScheduler(game)
    model = MockModel(
        [
            Decision(
                reply="",
                tool="craft_item",
                arguments={"item": "furnace", "count": 1},
                continue_task=True,
            )
        ]
    )
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "制作一个熔炉", 0)
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "completed"
        assert game.inv.get("furnace", 0) >= 1
        assert "crafting_table" in game.craft_calls
    finally:
        await scheduler.close()


async def test_fast_stop_phrase_cancels_active_task_without_llm():
    game = FakeBridge(inventory={}, resources=["oak_log"], action_delay=2.0)
    scheduler = TaskScheduler(game)
    model = MockModel(
        [
            Decision(
                reply="",
                tool="collect_block",
                arguments={"block": "oak_log", "count": 4},
                continue_task=True,
            )
        ]
    )
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    task = asyncio.create_task(agent.handle("Steve", "帮我采集 4 个原木。", 0))
    try:
        async with asyncio.timeout(5):
            while game.active_action is None:
                await asyncio.sleep(0.01)
        await agent.handle("Steve", "停止当前动作。", scheduler.generation)
        await task
        assert any(a.status == "cancelled" for a in game.actions.values())
        assert any(kw in game.replies[-1] for kw in ("已停止", "已取消"))
        assert "当前没有正在执行的动作" not in game.replies[-1]
    finally:
        await scheduler.close()


def test_item_goal_prefers_cobblestone_over_nether_blackstone_when_nearby_empty():
    from companion.item_goal import plan_item_goal

    data = load_game_data("26.1")
    plan = plan_item_goal(data, "furnace", 1, inventory={}, nearby_blocks=[])
    collect_blocks = [b for s in plan.steps if s.action == "collect" for b in s.source_blocks]
    assert "cobblestone" in collect_blocks or "stone" in collect_blocks
    assert "blackstone" not in collect_blocks
