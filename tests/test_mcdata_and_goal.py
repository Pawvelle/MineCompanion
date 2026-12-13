"""Tests for Minecraft 26.1 game data loader and batched ItemGoal planner."""

from companion.item_goal import next_executable_step, plan_item_goal
from companion.mcdata import load_game_data, parse_chinese_number


def test_loads_real_26_1_minecraft_data():
    data = load_game_data("26.1")
    assert data.version == "26.1"
    assert len(data.items_by_name) > 1000
    assert len(data.blocks_by_name) > 1000
    assert len(data.recipes_for("stone_pickaxe")) >= 1
    assert "stone" in data.source_blocks_for("cobblestone")
    assert "wooden_pickaxe" in data.required_tools_for_block("stone")
    assert "stone_pickaxe" in data.required_tools_for_block("iron_ore")
    assert "wooden_pickaxe" not in data.required_tools_for_block("iron_ore")


def test_stone_pickaxe_plan_is_batched_from_empty_inventory():
    data = load_game_data("26.1")
    plan = plan_item_goal(data, "stone_pickaxe", 1, {}, nearby_blocks=["oak_log", "stone"])
    assert not plan.satisfied
    assert plan.needs_crafting_table
    # Batched consolidation means oak_log and oak_planks each appear only ONCE!
    collect_logs = [s for s in plan.steps if s.action == "collect" and s.item == "oak_log"]
    craft_planks = [s for s in plan.steps if s.action == "craft" and s.item == "oak_planks"]
    assert len(collect_logs) == 1 and collect_logs[0].count == 3
    assert len(craft_planks) == 1 and craft_planks[0].count == 12
    items = [(s.action, s.item) for s in plan.steps]
    assert items.index(("craft", "wooden_pickaxe")) < items.index(("collect", "cobblestone"))
    assert items[-1] == ("craft", "stone_pickaxe")


def test_next_executable_step_progresses_cleanly():
    data = load_game_data("26.1")
    s0 = next_executable_step(data, "stone_pickaxe", 1, {}, ["oak_log", "stone"])
    assert s0 is not None and s0.action == "collect" and s0.item == "oak_log" and s0.count == 3

    s1 = next_executable_step(data, "stone_pickaxe", 1, {"oak_log": 3}, ["oak_log", "stone"])
    assert s1 is not None and s1.action == "craft" and s1.item == "oak_planks" and s1.count == 12

    s_done = next_executable_step(data, "stone_pickaxe", 1, {"stone_pickaxe": 1}, [])
    assert s_done is None


def test_generalization_plans_for_multiple_items():
    data = load_game_data("26.1")
    swords = plan_item_goal(data, "wooden_sword", 2, {}, ["oak_log"])
    assert swords.steps[-1].item == "wooden_sword" and swords.steps[-1].count == 2

    planks16 = plan_item_goal(data, "oak_planks", 16, {}, ["oak_log"])
    assert planks16.steps[0].item == "oak_log" and planks16.steps[0].count == 4
    assert planks16.steps[-1].item == "oak_planks" and planks16.steps[-1].count == 16

    table = plan_item_goal(data, "crafting_table", 1, {}, ["oak_log"])
    assert [s.item for s in table.steps] == ["oak_log", "oak_planks", "crafting_table"]

    cobble8 = plan_item_goal(data, "cobblestone", 8, {"wooden_pickaxe": 1}, ["stone"])
    assert len(cobble8.steps) == 1 and cobble8.steps[0].count == 8

    furnace = plan_item_goal(data, "furnace", 1, {"wooden_pickaxe": 1}, ["stone", "crafting_table"])
    assert [s.item for s in furnace.steps] == ["cobblestone", "furnace"]
    assert furnace.steps[0].count == 8


def test_stone_pickaxe_adapts_to_partial_inventory_and_table():
    data = load_game_data("26.1")
    plan = plan_item_goal(
        data,
        "stone_pickaxe",
        1,
        {"wooden_pickaxe": 1, "stick": 2, "cobblestone": 3},
        nearby_blocks=["crafting_table"],
    )
    assert [s.item for s in plan.steps] == ["stone_pickaxe"]


def test_open_ended_iron_pickaxe_includes_smelting_and_stone_pickaxe():
    data = load_game_data("26.1")
    plan = plan_item_goal(
        data,
        "iron_pickaxe",
        1,
        {"wooden_pickaxe": 1, "crafting_table": 1, "stick": 4, "cobblestone": 16},
        nearby_blocks=["iron_ore", "coal_ore", "stone"],
    )
    items = [(s.action, s.item) for s in plan.steps]
    assert ("craft", "stone_pickaxe") in items
    assert ("collect", "raw_iron") in items
    assert ("craft", "furnace") in items
    assert ("smelt", "iron_ingot") in items
    assert items[-1] == ("craft", "iron_pickaxe")


def test_birch_preference_and_best_food_selection():
    data = load_game_data("26.1")
    plan = plan_item_goal(data, "stick", 4, {"birch_log": 2}, nearby_blocks=["birch_log"])
    assert any(s.item == "birch_planks" for s in plan.steps)
    food = data.best_food_in_inventory({"rotten_flesh": 10, "bread": 2, "cooked_beef": 1})
    assert food is not None and food[0] == "cooked_beef"
    fallback_food = data.best_food_in_inventory({"rotten_flesh": 3})
    assert fallback_food is not None and fallback_food[0] == "rotten_flesh"


def test_chinese_item_alias_and_numeral_resolution():
    data = load_game_data("26.1")
    assert data.resolve_item_alias("帮我做一把石镐") == ["stone_pickaxe"]
    assert "furnace" in data.resolve_item_alias("先合成一个熔炉")
    assert "chest" in data.resolve_item_alias("做一个箱子")
    assert parse_chinese_number("制作两把木剑") == 2
    assert parse_chinese_number("获取16个木板") == 16
    assert parse_chinese_number("合成十六个木板") == 16
    assert parse_chinese_number("挖八个圆石") == 8


def test_smelt_dependencies_use_wood_when_coal_is_unseen():
    data = load_game_data("26.1")
    result = plan_item_goal(
        data,
        "iron_ingot",
        1,
        {"raw_iron": 1, "furnace": 1},
        nearby_blocks=["birch_log"],
    )
    assert [step.item for step in result.steps] == ["birch_log", "birch_planks", "iron_ingot"]
    assert "birch_planks" in result.steps[-1].needs


def test_unobserved_recipe_wood_defaults_to_oak():
    data = load_game_data("26.1")
    result = plan_item_goal(data, "stick", 2)
    assert result.steps[0].item == "oak_log"
