"""Generic Minecraft resource categories and commonsense environment helpers."""

from __future__ import annotations

from typing import Any

from .mcdata import GameData
from .schemas import State

FOOD_BLOCKS: tuple[str, ...] = (
    "sweet_berry_bush",
    "wheat",
    "carrots",
    "potatoes",
    "beetroots",
    "melon",
    "pumpkin",
    "hay_block",
    "red_mushroom",
    "brown_mushroom",
)

FOOD_ANIMALS: frozenset[str] = frozenset({"cow", "pig", "sheep", "chicken", "rabbit"})

FUEL_ITEMS: tuple[str, ...] = (
    "coal",
    "charcoal",
    "coal_block",
    "blaze_rod",
    "oak_planks",
    "birch_planks",
    "spruce_planks",
    "oak_log",
    "birch_log",
    "spruce_log",
    "stick",
)

RESOURCE_CATEGORIES: dict[str, tuple[str, ...]] = {
    "food": (*FOOD_BLOCKS, *sorted(FOOD_ANIMALS)),
    "fuel": FUEL_ITEMS,
    "wood": (
        "oak_log",
        "birch_log",
        "spruce_log",
        "dark_oak_log",
        "jungle_log",
        "acacia_log",
        "mangrove_log",
        "cherry_log",
        "pale_oak_log",
    ),
    "ore": (
        "coal_ore",
        "deepslate_coal_ore",
        "iron_ore",
        "deepslate_iron_ore",
        "copper_ore",
        "deepslate_copper_ore",
        "gold_ore",
        "deepslate_gold_ore",
        "diamond_ore",
        "deepslate_diamond_ore",
    ),
}


def inventory_food_summary(state: State, data: GameData) -> dict[str, int]:
    """Return edible safe items currently in the companion's inventory."""
    counts = data.normalize_inventory(state.inventory)
    foods: dict[str, int] = {}
    for name, count in counts.items():
        if (
            count > 0
            and data.is_edible(name)
            and name
            not in {
                "rotten_flesh",
                "spider_eye",
                "pufferfish",
                "poisonous_potato",
                "suspicious_stew",
            }
        ):
            foods[name] = count
    return foods


def summarize_surroundings(state: State, data: GameData) -> dict[str, Any]:
    """Aggregate visible food, wood, ores, stations, animals, and threats."""
    food_blocks: list[str] = []
    wood_blocks: list[str] = []
    ore_blocks: list[str] = []
    stations: list[str] = []
    other_blocks: list[str] = []

    for res in state.resources:
        name = res.name
        if name in FOOD_BLOCKS:
            food_blocks.append(name)
        elif name.endswith("_log"):
            wood_blocks.append(name)
        elif name.endswith("_ore") or name == "ancient_debris":
            ore_blocks.append(name)
        elif name in {"crafting_table", "furnace", "chest"}:
            stations.append(name)
        else:
            other_blocks.append(name)

    food_animals: list[dict[str, Any]] = []
    threats: list[dict[str, Any]] = []
    for ent in state.entities:
        entry = {"name": ent.name, "distance": round(ent.distance, 1)}
        if ent.threat:
            threats.append(entry)
        elif ent.name in FOOD_ANIMALS:
            food_animals.append(entry)

    return {
        "inventory_food": inventory_food_summary(state, data),
        "visible_food_blocks": sorted(set(food_blocks)),
        "visible_food_animals": food_animals,
        "visible_wood": sorted(set(wood_blocks)),
        "visible_ores": sorted(set(ore_blocks)),
        "visible_stations": sorted(set(stations)),
        "other_blocks": sorted(set(other_blocks)),
        "threats": threats,
        "players": list(state.players),
    }


def is_open_ended_request(text: str) -> bool:
    """Detect open-ended food, exploration, or inspection requests without fixed item IDs."""
    lowered = text.strip().lower()
    open_markers = (
        "吃的",
        "食物",
        "填饱肚子",
        "饿",
        "转一转",
        "转转",
        "逛一逛",
        "逛逛",
        "随便",
        "四处",
        "周围有什么",
        "附近有什么",
        "看看附近",
        "探索",
        "找点东西",
        "准备一下",
        "有用的东西",
        "find food",
        "look around",
        "explore",
        "hungry",
    )
    return any(marker in lowered for marker in open_markers)
