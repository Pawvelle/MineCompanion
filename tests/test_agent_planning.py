"""Simulated multi-step planning, verification, and failure-replanning tests.

All world states and integration skills (collect_block, craft_item, smelt_item,
give_item, explore_area) in this file are explicit test doubles implementing
contracts/skill-protocol.md until feature/integration merges.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from uuid import uuid4

from pydantic import Field

from companion.agent import Agent
from companion.mcdata import load_game_data
from companion.memory import Memory
from companion.mock import MockModel
from companion.registry import Skill, SkillContext, SkillRegistry
from companion.scheduler import TaskScheduler
from companion.schemas import Action, Decision, Event, Resource, SkillResult, State, StrictModel
from companion.skills.basic import basic_registry


class CollectParams(StrictModel):
    block: str
    count: int = Field(default=1, ge=1, le=64)


class CraftParams(StrictModel):
    item: str
    count: int = Field(default=1, ge=1, le=64)


class SmeltParams(StrictModel):
    item: str
    count: int = Field(default=1, ge=1, le=64)


class GiveParams(StrictModel):
    item: str
    player: str
    count: int = Field(default=1, ge=1, le=64)


class ExploreParams(StrictModel):
    target: str


class SimulatedWorld:
    """Simulated GameClient with real 26.1 recipe/drop/tool physics for Agent Core tests."""

    def __init__(
        self,
        *,
        inventory: Mapping[str, int] | None = None,
        resources: list[str] | None = None,
        food: float = 20.0,
        health: float = 20.0,
        confirmed_delivery: bool = False,
    ) -> None:
        self.data = load_game_data("26.1")
        self.inv: dict[str, int] = dict(inventory or {})
        self.world_blocks: list[str] = list(resources or ["oak_log", "stone", "coal_ore"])
        self.confirmed_delivery = confirmed_delivery
        self.snapshot = State(
            connected=True,
            username="MineCompanion",
            version="simulated-26.1",
            position={"x": 0.0, "y": 64.0, "z": 0.0},
            health=health,
            food=food,
            players=["Steve"],
        )
        self._sync_state()
        self.history: list[Event] = []
        self.session = uuid4().hex
        self.replies: list[str] = []
        self.actions: dict[str, Action] = {}
        self.explore_unlocks: list[str] = ["oak_log", "stone", "iron_ore"]

    def _sync_state(self) -> None:
        self.snapshot.inventory = [
            {"name": k, "count": v} for k, v in sorted(self.inv.items()) if v > 0
        ]
        self.snapshot.resources = [
            Resource(name=name, position={"x": float(idx + 2), "y": 64.0, "z": 0.0})
            for idx, name in enumerate(self.world_blocks)
        ]

    async def state(self) -> State:
        self._sync_state()
        return self.snapshot.model_copy(deep=True)

    async def events(self, after: int) -> list[Event]:
        return self.history[after:]

    async def chat(self, text: str) -> None:
        self.replies.append(text)

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        action = Action(id=action_id, name=name, status="succeeded", data={})
        self.actions[action_id] = action
        return action

    async def action(self, action_id: str) -> Action:
        return self.actions[action_id]

    async def cancel(self, action_id: str) -> Action:
        action = self.actions.get(action_id) or Action(id=action_id, name="", status="cancelled")
        action.status = "cancelled"
        self.actions[action_id] = action
        return action


def build_simulated_registry(world: SimulatedWorld) -> SkillRegistry:
    registry = basic_registry()

    async def collect_block(context: SkillContext, params: CollectParams) -> SkillResult:
        if params.block not in world.world_blocks:
            return SkillResult(status="failed", message=f"附近没有 {params.block}。")
        if not world.data.can_harvest(params.block, world.inv):
            needed = world.data.required_tools_for_block(params.block)
            return SkillResult(
                status="failed",
                message=f"挖掘 {params.block} 需要工具：{needed[0]}。",
                data={"missing_tool": needed[0]},
            )
        drops = world.data.block_drops(params.block) or [params.block]
        drop_item = drops[0]
        world.inv[drop_item] = world.inv.get(drop_item, 0) + params.count
        return SkillResult(
            status="succeeded",
            message=f"已采集 {params.block}×{params.count}，获得 {drop_item}×{params.count}。",
            data={"collected": params.count, "drop": drop_item},
        )

    async def craft_item(context: SkillContext, params: CraftParams) -> SkillResult:
        recipes = world.data.recipes_for(params.item)
        if not recipes:
            return SkillResult(status="failed", message=f"不存在配方：{params.item}。")
        chosen = None
        times = 1
        for recipe in recipes:
            need_times = max(1, (params.count + recipe.output_count - 1) // recipe.output_count)
            if all(
                world.inv.get(ing, 0) >= qty * need_times for ing, qty in recipe.ingredients.items()
            ):
                chosen = recipe
                times = need_times
                break
        if chosen is None:
            return SkillResult(
                status="failed",
                message=f"材料不足，无法合成 {params.item}。",
                data={"missing_ingredients": True},
            )
        has_table = world.inv.get("crafting_table", 0) > 0 or "crafting_table" in world.world_blocks
        if chosen.requires_table and not has_table:
            return SkillResult(
                status="failed",
                message=f"合成 {params.item} 需要工作台 crafting_table。",
                data={"requires_table": True},
            )
        for ing, qty in chosen.ingredients.items():
            world.inv[ing] -= qty * times
            if world.inv[ing] <= 0:
                world.inv.pop(ing, None)
        produced = chosen.output_count * times
        world.inv[params.item] = world.inv.get(params.item, 0) + produced
        return SkillResult(
            status="succeeded",
            message=f"已合成 {params.item}×{produced}。",
            data={"crafted": produced},
        )

    async def smelt_item(context: SkillContext, params: SmeltParams) -> SkillResult:
        smelt = world.data.smelting_source(params.item)
        if not smelt:
            return SkillResult(status="failed", message=f"无法烧炼：{params.item}。")
        has_furnace = world.inv.get("furnace", 0) > 0 or "furnace" in world.world_blocks
        if not has_furnace:
            return SkillResult(status="failed", message="缺少熔炉 furnace。")
        raw_item, qty = smelt
        need_raw = qty * params.count
        if world.inv.get(raw_item, 0) < need_raw:
            return SkillResult(status="failed", message=f"缺少烧炼原料 {raw_item}。")
        if world.inv.get("coal", 0) < 1 and world.inv.get("charcoal", 0) < 1:
            return SkillResult(status="failed", message="缺少燃料 coal。")
        world.inv[raw_item] -= need_raw
        if world.inv.get("coal", 0) > 0:
            world.inv["coal"] -= 1
        else:
            world.inv["charcoal"] -= 1
        world.inv[params.item] = world.inv.get(params.item, 0) + params.count
        return SkillResult(status="succeeded", message=f"已烧炼 {params.item}×{params.count}。")

    async def give_item(context: SkillContext, params: GiveParams) -> SkillResult:
        if params.player not in world.snapshot.players:
            return SkillResult(status="failed", message=f"找不到指定玩家 {params.player}。")
        have = world.inv.get(params.item, 0)
        if have < params.count:
            return SkillResult(status="failed", message=f"背包中 {params.item} 不足。")
        world.inv[params.item] -= params.count
        if world.inv[params.item] <= 0:
            world.inv.pop(params.item, None)
        return SkillResult(
            status="succeeded",
            message=f"已向 {params.player} 丢出 {params.item}×{params.count}。",
            data={
                "dropped_count": params.count,
                "confirmed_received": world.confirmed_delivery,
            },
        )

    async def explore_area(context: SkillContext, params: ExploreParams) -> SkillResult:
        if params.target not in world.world_blocks:
            world.world_blocks.append(params.target)
        pos = world.snapshot.position or {"x": 0.0, "y": 64.0, "z": 0.0}
        world.snapshot.position = {"x": pos["x"] + 8.0, "y": pos["y"], "z": pos["z"]}
        return SkillResult(status="succeeded", message=f"探索后在附近发现了 {params.target}。")

    registry.register(
        Skill("collect_block", "采集方块", CollectParams, collect_block, 30, True, "scheduler")
    )
    registry.register(
        Skill("craft_item", "合成物品", CraftParams, craft_item, 20, True, "scheduler")
    )
    registry.register(
        Skill("smelt_item", "烧炼物品", SmeltParams, smelt_item, 20, True, "scheduler")
    )
    registry.register(Skill("give_item", "交付物品", GiveParams, give_item, 20, True, "scheduler"))
    registry.register(
        Skill("explore_area", "探索区域", ExploreParams, explore_area, 20, True, "scheduler")
    )
    return registry


def _d(tool: str | None = None, reply: str = "", cont: bool = False, **args) -> Decision:
    return Decision(tool=tool, reply=reply, arguments=args, continue_task=cont)


async def test_invalid_item_decision_cannot_start_deterministic_workflow():
    world = SimulatedWorld(inventory={}, resources=["oak_log"])
    registry = build_simulated_registry(world)
    model = MockModel([_d("collect_block")])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")

    await agent.handle("Steve", "采集2个橡木原木", 0)

    assert not world.inv
    assert agent.last_plan.deterministic_steps == 0
    assert agent.last_plan.termination == "failed"
    assert "参数无效" in world.replies[-1]


async def test_stone_pickaxe_full_loop_from_empty_inventory():
    world = SimulatedWorld(inventory={}, resources=["oak_log", "stone"])
    registry = build_simulated_registry(world)
    model = MockModel(
        [
            _d("collect_block", cont=True, block="oak_log", count=3),
            _d("craft_item", cont=True, item="oak_planks", count=12),
            _d("craft_item", cont=True, item="crafting_table", count=1),
            _d("craft_item", cont=True, item="stick", count=4),
            _d("craft_item", cont=True, item="wooden_pickaxe", count=1),
            _d("collect_block", cont=True, block="stone", count=3),
            _d("craft_item", cont=True, item="stone_pickaxe", count=1),
            _d("give_item", cont=False, item="stone_pickaxe", player="Steve", count=1),
        ]
    )
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve", max_steps=10)
    await agent.handle("Steve", "帮我做一把石镐拿给我", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert len(agent.last_plan.steps) == 8
    assert agent.last_plan.delivered is True
    assert world.inv.get("stone_pickaxe", 0) == 0
    assert world.replies[-1] == "石镐已经交到你手上了。"
    assert "goal_plan" in model.prompts[0][1]["content"]
    assert all(sum(len(m["content"]) for m in p) <= 5200 for p in model.prompts)


async def test_partial_inventory_skips_unneeded_steps():
    world = SimulatedWorld(
        inventory={"wooden_pickaxe": 1, "stick": 2, "cobblestone": 3},
        resources=["crafting_table"],
    )
    registry = build_simulated_registry(world)
    model = MockModel(
        [
            _d("craft_item", cont=True, item="stone_pickaxe", count=1),
            _d("give_item", cont=False, item="stone_pickaxe", player="Steve", count=1),
        ]
    )
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "做一把石镐给我", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert len(agent.last_plan.steps) == 2


async def test_open_ended_iron_pickaxe_with_smelting():
    world = SimulatedWorld(
        inventory={"stone_pickaxe": 1, "crafting_table": 1, "furnace": 1, "coal": 3, "stick": 2},
        resources=["iron_ore"],
    )
    registry = build_simulated_registry(world)
    model = MockModel(
        [
            _d("collect_block", cont=True, block="iron_ore", count=3),
            _d("smelt_item", cont=True, item="iron_ingot", count=3),
            _d("craft_item", cont=False, item="iron_pickaxe", count=1),
        ]
    )
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "帮我打造一把铁镐", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert world.inv.get("iron_pickaxe") == 1


async def test_failure_recovery_and_replanning_after_missing_pickaxe():
    world = SimulatedWorld(
        inventory={"oak_planks": 4, "stick": 4, "crafting_table": 1},
        resources=["stone", "crafting_table"],
    )
    registry = build_simulated_registry(world)
    # Step 1 foolishly tries to mine stone barehanded -> fails -> Step 2 crafts wooden_pickaxe ->
    # Step 3 retries collect_block("stone", 3) with changed inventory fingerprint -> succeeds!
    model = MockModel(
        [
            _d("collect_block", cont=True, block="stone", count=3),
            _d("craft_item", cont=True, item="wooden_pickaxe", count=1),
            _d("collect_block", cont=True, block="stone", count=3),
            _d("craft_item", cont=False, item="stone_pickaxe", count=1),
        ]
    )
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    agent.runner.enable_deterministic = False
    await agent.handle("Steve", "帮我做一把石镐", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert agent.last_plan.steps[0].verification is not None
    assert agent.last_plan.steps[0].verification.failure_kind == "prerequisite_missing"
    assert world.inv.get("stone_pickaxe") == 1
    assert "critique" in model.prompts[1][1]["content"]


async def test_resource_missing_triggers_explore_and_completes():
    world = SimulatedWorld(inventory={"wooden_pickaxe": 1}, resources=["oak_log"])
    registry = build_simulated_registry(world)
    model = MockModel(
        [
            _d("collect_block", cont=True, block="stone", count=3),
            _d("explore_area", cont=True, target="stone"),
            _d("collect_block", cont=False, block="stone", count=3),
        ]
    )
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Steve", "帮我挖3个圆石", 0)

    assert agent.last_plan is not None
    assert agent.last_plan.termination == "completed"
    assert world.inv.get("cobblestone") == 3


async def test_mid_task_stop_invalidates_remaining_steps():
    world = SimulatedWorld(inventory={}, resources=["oak_log", "stone"])
    registry = build_simulated_registry(world)
    scheduler = TaskScheduler(world)
    model = MockModel(
        [
            _d("collect_block", cont=True, block="oak_log", count=3),
            _d("craft_item", cont=True, item="oak_planks", count=12),
        ],
        delay=0.03,
    )
    agent = Agent(world, model, registry, scheduler, Memory(None), "Steve")
    pending = asyncio.create_task(agent.handle("Steve", "帮我做一把石镐", 0))
    await asyncio.sleep(0.01)
    await agent.handle("Steve", "!stop", 0)
    await pending

    assert scheduler.generation == 1
    assert agent.last_plan is not None
    assert agent.last_plan.termination == "cancelled"
    assert len(agent.last_plan.steps) == 0


async def test_stall_and_budget_limits_prevent_infinite_loops():
    world = SimulatedWorld(inventory={}, resources=["oak_log"])
    registry = build_simulated_registry(world)
    # Repeating the exact same failing call without state change triggers `stalled`.
    model_stall = MockModel(
        [
            _d("collect_block", cont=True, block="stone", count=1),
            _d("collect_block", cont=True, block="stone", count=1),
        ]
    )
    agent_stall = Agent(world, model_stall, registry, TaskScheduler(world), Memory(None), "Steve")
    agent_stall.runner.enable_deterministic = False
    await agent_stall.handle("Steve", "挖石头", 0)
    assert agent_stall.last_plan is not None
    assert agent_stall.last_plan.termination == "stalled"

    # Hitting max_steps triggers `budget_exhausted`.
    model_budget = MockModel(
        [
            _d("collect_block", cont=True, block="oak_log", count=1),
            _d("collect_block", cont=True, block="oak_log", count=2),
            _d("collect_block", cont=True, block="oak_log", count=3),
        ]
    )
    agent_budget = Agent(
        world, model_budget, registry, TaskScheduler(world), Memory(None), "Steve", max_steps=2
    )
    agent_budget.runner.enable_deterministic = False
    await agent_budget.handle("Steve", "多采点木头", 0)
    assert agent_budget.last_plan is not None
    assert agent_budget.last_plan.termination == "budget_exhausted"


async def test_non_owner_blocked_from_crafting_plan():
    world = SimulatedWorld(inventory={"oak_log": 2})
    registry = build_simulated_registry(world)
    model = MockModel([_d("craft_item", cont=False, item="oak_planks", count=4)])
    agent = Agent(world, model, registry, TaskScheduler(world), Memory(None), "Steve")
    await agent.handle("Visitor", "做点木板", 0)
    assert "授权玩家" in world.replies[-1]
    assert world.inv.get("oak_planks", 0) == 0


async def test_recognized_item_goal_recovers_from_invalid_model_exploration():
    world = SimulatedWorld(inventory={"oak_log": 2}, resources=["oak_log"])
    model = MockModel(
        [
            _d("explore_area", target="oak_log", distance="nearby"),
            _d("craft_item", item="oak_planks", count=4),
        ]
    )
    scheduler = TaskScheduler(world)
    agent = Agent(world, model, build_simulated_registry(world), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "请帮我做 4 个木板。", 0)
        assert world.inv.get("oak_planks", 0) == 4
        assert agent.last_plan is not None
        assert agent.last_plan.termination == "completed"
        assert agent.last_plan.model_calls == 2
        assert [step.tool for step in agent.last_plan.steps] == ["craft_item"]
    finally:
        await scheduler.close()
