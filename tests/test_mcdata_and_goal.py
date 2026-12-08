"""Tests for Minecraft 26.1 game data loader and general ItemGoal planner."""

from companion.item_goal import plan_item_goal
from companion.mcdata import load_game_data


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


def test_stone_pickaxe_plan_from_empty_inventory():
    data = load_game_data("26.1")
    plan = plan_item_goal(data, "stone_pickaxe", 1, {}, nearby_blocks=["oak_log", "stone"])
    assert not plan.satisfied
    assert plan.needs_crafting_table
    items = [(s.action, s.item) for s in plan.steps]
    assert ("collect", "oak_log") in items
    assert ("craft", "crafting_table") in items
    assert ("craft", "wooden_pickaxe") in items
    assert ("collect", "cobblestone") in items
    assert items[-1] == ("craft", "stone_pickaxe")
    # Ensure wooden_pickaxe is planned BEFORE mining stone for cobblestone.
    assert items.index(("craft", "wooden_pickaxe")) < items.index(("collect", "cobblestone"))


def test_stone_pickaxe_adapts_to_partial_inventory_and_table():
    data = load_game_data("26.1")
    plan = plan_item_goal(
        data,
        "stone_pickaxe",
        1,
        {"wooden_pickaxe": 1, "stick": 2, "cobblestone": 3},
        nearby_blocks=["crafting_table"],
    )
    items = [s.item for s in plan.steps]
    assert items == ["stone_pickaxe"]
    assert "crafting_table" not in items
    assert "wooden_pickaxe" not in items


def test_stone_pickaxe_already_owned():
    data = load_game_data("26.1")
    plan = plan_item_goal(data, "stone_pickaxe", 1, {"stone_pickaxe": 1})
    assert plan.satisfied
    assert plan.steps == []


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


def test_chinese_item_alias_resolution():
    data = load_game_data("26.1")
    assert data.resolve_item_alias("帮我做一把石镐") == ["stone_pickaxe"]
    assert "furnace" in data.resolve_item_alias("先合成一个熔炉")
    assert "bread" in data.resolve_item_alias("吃点面包")
