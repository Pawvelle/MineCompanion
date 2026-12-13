"""Minecraft 26.1 game data loader and helper queries.

Ported and adapted from Mindcraft `src/utils/mcdata.js`
(commit e1c1fc3ffa481506c2445fc639e16dba504b5920, MIT License) and
MineDojo flat inventory / lifestats observation structures
(commit 2731bc27394269643b43828d9db8ab3a364601f0, MIT License).
Reads the locked `minecraft-data` 26.1 JSON datasets from the user cache or development install.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from .bridge_resources import DATA, installed_dir
from .config import ROOT
from .localization import installed_names
from .paths import frozen

MCDATA_PC_DIR = (
    installed_dir() / DATA if frozen() else ROOT / "bridge" / "node_modules" / "minecraft-data"
) / "minecraft-data" / "data" / "pc"

TOOL_TIERS: tuple[str, ...] = (
    "wooden",
    "stone",
    "copper",
    "iron",
    "golden",
    "diamond",
    "netherite",
)

BAD_FOODS: frozenset[str] = frozenset(
    {
        "rotten_flesh",
        "spider_eye",
        "pufferfish",
        "poisonous_potato",
        "suspicious_stew",
        "chorus_fruit",
    }
)

# Common Minecraft smelting mappings (26.1 survival essentials).
SMELTING_RECIPES: dict[str, tuple[str, int]] = {
    "iron_ingot": ("raw_iron", 1),
    "gold_ingot": ("raw_gold", 1),
    "copper_ingot": ("raw_copper", 1),
    "glass": ("sand", 1),
    "stone": ("cobblestone", 1),
    "smooth_stone": ("stone", 1),
    "charcoal": ("oak_log", 1),
    "brick": ("clay_ball", 1),
    "cooked_beef": ("beef", 1),
    "cooked_porkchop": ("porkchop", 1),
    "cooked_chicken": ("chicken", 1),
    "cooked_mutton": ("mutton", 1),
    "cooked_rabbit": ("rabbit", 1),
    "cooked_cod": ("cod", 1),
    "cooked_salmon": ("salmon", 1),
    "baked_potato": ("potato", 1),
    "dried_kelp": ("kelp", 1),
}

SMELTING_INPUT_VARIANTS: dict[str, tuple[str, ...]] = {
    "iron_ingot": ("raw_iron", "iron_ore", "deepslate_iron_ore"),
    "gold_ingot": ("raw_gold", "gold_ore", "deepslate_gold_ore"),
    "copper_ingot": ("raw_copper", "copper_ore", "deepslate_copper_ore"),
    "charcoal": (
        "oak_log",
        "birch_log",
        "spruce_log",
        "dark_oak_log",
        "jungle_log",
        "acacia_log",
        "mangrove_log",
        "cherry_log",
    ),
}

# Bilingual Chinese <-> Minecraft item IDs for open-ended goal recognition.
ITEM_ALIASES_ZH: dict[str, tuple[str, ...]] = {
    "石镐": ("stone_pickaxe",),
    "木镐": ("wooden_pickaxe",),
    "铁镐": ("iron_pickaxe",),
    "金镐": ("golden_pickaxe",),
    "钻石镐": ("diamond_pickaxe",),
    "石斧": ("stone_axe",),
    "木斧": ("wooden_axe",),
    "铁斧": ("iron_axe",),
    "石剑": ("stone_sword",),
    "木剑": ("wooden_sword",),
    "铁剑": ("iron_sword",),
    "钻石剑": ("diamond_sword",),
    "石锹": ("stone_shovel",),
    "木锹": ("wooden_shovel",),
    "铁锹": ("iron_shovel",),
    "石铲": ("stone_shovel",),
    "木铲": ("wooden_shovel",),
    "铁铲": ("iron_shovel",),
    "工作台": ("crafting_table",),
    "熔炉": ("furnace",),
    "箱子": ("chest",),
    "木棍": ("stick",),
    "火把": ("torch",),
    "橡木原木": ("oak_log",),
    "白桦原木": ("birch_log",),
    "云杉原木": ("spruce_log",),
    "深色橡木原木": ("dark_oak_log",),
    "原木": ("oak_log", "birch_log", "spruce_log"),
    "木头": ("oak_log", "birch_log", "spruce_log"),
    "木板": ("oak_planks", "birch_planks", "spruce_planks"),
    "橡木木板": ("oak_planks",),
    "圆石": ("cobblestone",),
    "石头": ("cobblestone", "stone"),
    "煤炭": ("coal",),
    "煤": ("coal",),
    "铁矿石": ("raw_iron", "iron_ore"),
    "铁矿": ("raw_iron", "iron_ore"),
    "粗铁": ("raw_iron",),
    "铁锭": ("iron_ingot",),
    "金矿石": ("raw_gold", "gold_ore"),
    "金锭": ("gold_ingot",),
    "铜矿石": ("raw_copper", "copper_ore"),
    "铜锭": ("copper_ingot",),
    "木炭": ("charcoal",),
    "钻石": ("diamond",),
    "面包": ("bread",),
    "苹果": ("apple",),
    "熟牛排": ("cooked_beef",),
    "牛排": ("cooked_beef",),
    "熟猪肉": ("cooked_porkchop",),
    "熟鸡肉": ("cooked_chicken",),
    "烤马铃薯": ("baked_potato",),
    "烤土豆": ("baked_potato",),
    "盾牌": ("shield",),
    "水桶": ("water_bucket",),
    "铁桶": ("bucket",),
    "桶": ("bucket",),
    "床": ("white_bed",),
    "船": ("oak_boat",),
    "梯子": ("ladder",),
    "木门": ("oak_door",),
    "门": ("oak_door",),
    "栅栏": ("oak_fence",),
    "碗": ("bowl",),
    "木碗": ("bowl",),
    "活板门": ("oak_trapdoor",),
    "按钮": ("oak_button",),
    "压力板": ("oak_pressure_plate",),
    "钓鱼竿": ("fishing_rod",),
    "打火石": ("flint_and_steel",),
    "剪刀": ("shears",),
    "玻璃": ("glass",),
    "沙子": ("sand",),
    "泥土": ("dirt",),
    "弓": ("bow",),
    "箭": ("arrow",),
    "白桦木板": ("birch_planks",),
    "云杉木板": ("spruce_planks",),
    "铁头盔": ("iron_helmet",),
    "铁胸甲": ("iron_chestplate",),
    "铁护腿": ("iron_leggings",),
    "铁靴子": ("iron_boots",),
}

_ZH_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def parse_chinese_number(text: str) -> int | None:
    """Parse Arabic or Chinese item quantity (1..64) from a natural language request."""
    digit_match = re.search(r"(\d{1,2})\s*(?:个|把|块|根|份|组|张|支)?", text)
    if digit_match:
        return max(1, min(64, int(digit_match.group(1))))
    zh_match = re.search(
        r"([一二两三四五六七八九十]{1,3})\s*(?:个|把|块|根|份|张|支|条|面)",
        text,
    )
    if not zh_match:
        return None
    token = zh_match.group(1)
    if token == "十":
        return 10
    if "十" in token:
        left, _, right = token.partition("十")
        tens = _ZH_DIGITS.get(left, 1) if left else 1
        ones = _ZH_DIGITS.get(right, 0) if right else 0
        return max(1, min(64, tens * 10 + ones))
    if len(token) == 1 and token in _ZH_DIGITS:
        return max(1, _ZH_DIGITS[token])
    return None


@dataclass(frozen=True)
class ItemSpec:
    id: int
    name: str
    display_name: str
    stack_size: int


@dataclass(frozen=True)
class BlockSpec:
    id: int
    name: str
    display_name: str
    diggable: bool
    hardness: float | None
    drops: tuple[int, ...]
    harvest_tools: tuple[int, ...]


@dataclass(frozen=True)
class RecipeSpec:
    output: str
    output_count: int
    ingredients: dict[str, int]
    requires_table: bool


@dataclass(frozen=True)
class FoodSpec:
    id: int
    name: str
    display_name: str
    food_points: float
    saturation: float
    effective_quality: float


def _extract_id(entry: Any) -> int | None:
    if isinstance(entry, int):
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("id"), int):
        return entry["id"]
    return None


def _tool_tier_rank(name: str) -> int:
    for idx, prefix in enumerate(TOOL_TIERS):
        if name.startswith(prefix + "_"):
            return idx
    return len(TOOL_TIERS) + 1


class GameData:
    """In-memory index over Minecraft `items`, `blocks`, `recipes`, and `foods`."""

    def __init__(
        self,
        items: list[dict[str, Any]],
        blocks: list[dict[str, Any]],
        recipes: dict[str, list[dict[str, Any]]],
        foods: list[dict[str, Any]],
        version: str = "26.1",
    ) -> None:
        self.version = version
        self.items_by_id: dict[int, ItemSpec] = {}
        self.items_by_name: dict[str, ItemSpec] = {}
        for raw in items:
            spec = ItemSpec(
                id=int(raw["id"]),
                name=str(raw["name"]),
                display_name=str(raw.get("displayName", raw["name"])),
                stack_size=int(raw.get("stackSize", 64)),
            )
            self.items_by_id[spec.id] = spec
            self.items_by_name[spec.name] = spec

        self.blocks_by_id: dict[int, BlockSpec] = {}
        self.blocks_by_name: dict[str, BlockSpec] = {}
        self._drop_to_blocks: dict[str, list[str]] = {}
        for raw in blocks:
            raw_drops = tuple(
                drop_id for d in (raw.get("drops") or ()) if (drop_id := _extract_id(d)) is not None
            )
            harvest_map = raw.get("harvestTools") or {}
            harvest_ids = tuple(int(k) for k, v in harvest_map.items() if v)
            spec = BlockSpec(
                id=int(raw["id"]),
                name=str(raw["name"]),
                display_name=str(raw.get("displayName", raw["name"])),
                diggable=bool(raw.get("diggable", True)),
                hardness=float(raw["hardness"]) if raw.get("hardness") is not None else None,
                drops=raw_drops,
                harvest_tools=harvest_ids,
            )
            self.blocks_by_id[spec.id] = spec
            self.blocks_by_name[spec.name] = spec
            for drop_id in raw_drops:
                drop_item = self.items_by_id.get(drop_id)
                if drop_item:
                    self._drop_to_blocks.setdefault(drop_item.name, []).append(spec.name)

        self._recipes_by_name: dict[str, list[RecipeSpec]] = {}
        for out_id_str, recipe_list in recipes.items():
            try:
                out_id = int(out_id_str)
            except ValueError:
                continue
            out_item = self.items_by_id.get(out_id)
            if not out_item:
                continue
            parsed: list[RecipeSpec] = []
            for entry in recipe_list:
                counts: dict[str, int] = {}
                requires_table = False
                in_shape = entry.get("inShape")
                if isinstance(in_shape, list):
                    height = len(in_shape)
                    width = max((len(row) for row in in_shape if isinstance(row, list)), default=0)
                    requires_table = height > 2 or width > 2
                    for row in in_shape:
                        if not isinstance(row, list):
                            continue
                        for cell in row:
                            item_id = _extract_id(cell)
                            if item_id is not None and item_id in self.items_by_id:
                                name = self.items_by_id[item_id].name
                                counts[name] = counts.get(name, 0) + 1
                elif isinstance(entry.get("ingredients"), list):
                    ing_list = entry["ingredients"]
                    requires_table = len(ing_list) > 4
                    for cell in ing_list:
                        item_id = _extract_id(cell)
                        if item_id is not None and item_id in self.items_by_id:
                            name = self.items_by_id[item_id].name
                            counts[name] = counts.get(name, 0) + 1
                if not counts:
                    continue
                result_obj = entry.get("result") or {}
                out_count = int(result_obj.get("count", 1))
                parsed.append(
                    RecipeSpec(
                        output=out_item.name,
                        output_count=max(1, out_count),
                        ingredients=counts,
                        requires_table=requires_table,
                    )
                )
            if parsed:
                self._recipes_by_name[out_item.name] = parsed

        self.labels = {
            key: label for key, label in installed_names().items()
            if key in self.items_by_name or key in self.blocks_by_name
        }
        aliases: dict[str, tuple[str, ...]] = {}
        for key, label in self.labels.items():
            if key in self.items_by_name and len(label) > 1:
                aliases[label] = (*aliases.get(label, ()), key)
        aliases.update(ITEM_ALIASES_ZH)
        self.aliases = dict(sorted(aliases.items(), key=lambda pair: -len(pair[0])))
        self.foods_by_name: dict[str, FoodSpec] = {}
        for raw in foods:
            spec = FoodSpec(
                id=int(raw["id"]),
                name=str(raw["name"]),
                display_name=str(raw.get("displayName", raw["name"])),
                food_points=float(raw.get("foodPoints", 0.0)),
                saturation=float(raw.get("saturation", 0.0)),
                effective_quality=float(raw.get("effectiveQuality", raw.get("foodPoints", 0.0))),
            )
            self.foods_by_name[spec.name] = spec

    def item_by_name(self, name: str) -> ItemSpec | None:
        return self.items_by_name.get(name)

    def item_by_id(self, item_id: int) -> ItemSpec | None:
        return self.items_by_id.get(item_id)

    def block_by_name(self, name: str) -> BlockSpec | None:
        return self.blocks_by_name.get(name)

    def recipes_for(self, item_name: str) -> list[RecipeSpec]:
        return list(self._recipes_by_name.get(item_name, ()))

    def block_drops(self, block_name: str) -> list[str]:
        block = self.blocks_by_name.get(block_name)
        if not block:
            return []
        result: list[str] = []
        for drop_id in block.drops:
            item = self.items_by_id.get(drop_id)
            if item and item.name not in result:
                result.append(item.name)
        return result

    def source_blocks_for(self, item_name: str) -> list[str]:
        blocks = list(self._drop_to_blocks.get(item_name, ()))
        if item_name in self.blocks_by_name and item_name not in blocks:
            blocks.insert(0, item_name)

        # Prefer standard overworld blocks before infested/deepslate variants when ordering.
        def _rank(name: str) -> tuple[int, int, str]:
            penalized = (
                name.startswith("infested_")
                or name.startswith("waxed_")
                or name.endswith("_slab")
                or name.endswith("_stairs")
            )
            deepslate = name.startswith("deepslate_")
            return (int(penalized), int(deepslate), name)

        return sorted(dict.fromkeys(blocks), key=_rank)

    def required_tools_for_block(self, block_name: str) -> list[str]:
        block = self.blocks_by_name.get(block_name)
        if not block or not block.harvest_tools:
            return []
        tools = [
            self.items_by_id[tid].name for tid in block.harvest_tools if tid in self.items_by_id
        ]
        return sorted(tools, key=lambda n: (_tool_tier_rank(n), n))

    def best_tool_in_inventory(self, block_name: str, inventory: Mapping[str, int]) -> str | None:
        required = self.required_tools_for_block(block_name)
        if not required:
            return None
        owned = [name for name in required if inventory.get(name, 0) > 0]
        if not owned:
            return None
        return owned[-1]

    def can_harvest(self, block_name: str, inventory: Mapping[str, int]) -> bool:
        required = self.required_tools_for_block(block_name)
        if not required:
            return True
        return any(inventory.get(name, 0) > 0 for name in required)

    def smelting_source(self, item_name: str) -> tuple[str, int] | None:
        return SMELTING_RECIPES.get(item_name)

    def smelting_inputs_for(self, output_item: str) -> list[str]:
        if output_item in SMELTING_INPUT_VARIANTS:
            return list(SMELTING_INPUT_VARIANTS[output_item])
        spec = SMELTING_RECIPES.get(output_item)
        return [spec[0]] if spec else []

    def smelting_output_for(self, input_item: str) -> str | None:
        for output_item, inputs in SMELTING_INPUT_VARIANTS.items():
            if input_item in inputs:
                return output_item
        for output_item, (src, _) in SMELTING_RECIPES.items():
            if src == input_item:
                return output_item
        return None

    def food_info(self, item_name: str) -> FoodSpec | None:
        return self.foods_by_name.get(item_name)

    def is_edible(self, item_name: str) -> bool:
        return item_name in self.foods_by_name

    def best_food_in_inventory(self, inventory: Mapping[str, int]) -> tuple[str, FoodSpec] | None:
        candidates: list[tuple[str, FoodSpec]] = []
        for name, count in inventory.items():
            if count <= 0:
                continue
            spec = self.foods_by_name.get(name)
            if spec and spec.food_points > 0:
                candidates.append((name, spec))
        if not candidates:
            return None
        safe = [(n, s) for n, s in candidates if n not in BAD_FOODS]
        pool = safe if safe else candidates
        return max(pool, key=lambda pair: (pair[1].effective_quality, pair[1].food_points))

    @staticmethod
    def normalize_inventory(raw_inventory: Iterable[Mapping[str, Any]]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for slot in raw_inventory:
            name = slot.get("name")
            count = slot.get("count")
            if isinstance(name, str) and isinstance(count, int) and not isinstance(count, bool):
                if count > 0:
                    counts[name] = counts.get(name, 0) + count
        return counts

    def resolve_item_alias(self, text: str) -> list[str]:
        """Extract candidate canonical Minecraft item names mentioned in Chinese/English text."""
        matches: list[str] = []
        lowered = text.lower()
        # Consume longest mentions first so an embedded noun cannot change the target.
        unclaimed = text
        for alias, targets in self.aliases.items():
            if alias in unclaimed:
                unclaimed = unclaimed.replace(alias, " ")
                for target in targets:
                    if target in self.items_by_name and target not in matches:
                        matches.append(target)
        words = re.findall(r"[a-z][a-z0-9_]{0,40}", lowered)
        for i in range(len(words)):
            for end in range(min(i + 5, len(words)), i, -1):
                phrase = "_".join(words[i:end])
                for name in (phrase, phrase.removesuffix("s")):
                    if name in self.items_by_name and name not in matches:
                        matches.append(name)
                if phrase in matches or phrase.removesuffix("s") in matches:
                    break
        return matches


def _minimal_fallback_data() -> GameData:
    """Minimal safe fallback if node_modules/minecraft-data is unavailable."""
    items = [
        {"id": 1, "name": "stone", "displayName": "Stone", "stackSize": 64},
        {"id": 9, "name": "cobblestone", "displayName": "Cobblestone", "stackSize": 64},
        {"id": 36, "name": "oak_planks", "displayName": "Oak Planks", "stackSize": 64},
        {"id": 134, "name": "oak_log", "displayName": "Oak Log", "stackSize": 64},
        {"id": 333, "name": "crafting_table", "displayName": "Crafting Table", "stackSize": 64},
        {"id": 914, "name": "wooden_pickaxe", "displayName": "Wooden Pickaxe", "stackSize": 1},
        {"id": 924, "name": "stone_pickaxe", "displayName": "Stone Pickaxe", "stackSize": 1},
        {"id": 947, "name": "stick", "displayName": "Stick", "stackSize": 64},
        {"id": 894, "name": "apple", "displayName": "Apple", "stackSize": 64},
        {"id": 955, "name": "bread", "displayName": "Bread", "stackSize": 64},
    ]
    blocks = [
        {
            "id": 1,
            "name": "stone",
            "displayName": "Stone",
            "drops": [9],
            "harvestTools": {"914": True, "924": True},
        },
        {"id": 17, "name": "oak_log", "displayName": "Oak Log", "drops": [134]},
    ]
    recipes = {
        "36": [{"ingredients": [134], "result": {"id": 36, "count": 4}}],
        "947": [{"inShape": [[36], [36]], "result": {"id": 947, "count": 4}}],
        "333": [{"inShape": [[36, 36], [36, 36]], "result": {"id": 333, "count": 1}}],
        "914": [
            {
                "inShape": [[36, 36, 36], [None, 947, None], [None, 947, None]],
                "result": {"id": 914, "count": 1},
            }
        ],
        "924": [
            {
                "inShape": [[9, 9, 9], [None, 947, None], [None, 947, None]],
                "result": {"id": 924, "count": 1},
            }
        ],
    }
    foods = [
        {
            "id": 894,
            "name": "apple",
            "displayName": "Apple",
            "foodPoints": 4,
            "saturation": 2.4,
            "effectiveQuality": 6.4,
        },
        {
            "id": 955,
            "name": "bread",
            "displayName": "Bread",
            "foodPoints": 5,
            "saturation": 6.0,
            "effectiveQuality": 11.0,
        },
    ]
    return GameData(items, blocks, recipes, foods, version="fallback")


@lru_cache(maxsize=4)
def load_game_data(version: str = "26.1") -> GameData:
    """Load and cache Minecraft game data from installed `minecraft-data` JSON files."""
    candidates = [MCDATA_PC_DIR / version]
    if MCDATA_PC_DIR.is_dir():
        for entry in sorted(MCDATA_PC_DIR.iterdir(), reverse=True):
            if entry.is_dir() and (entry / "items.json").is_file():
                candidates.append(entry)
    for directory in candidates:
        items_path = directory / "items.json"
        blocks_path = directory / "blocks.json"
        recipes_path = directory / "recipes.json"
        foods_path = directory / "foods.json"
        if all(p.is_file() for p in (items_path, blocks_path, recipes_path, foods_path)):
            return GameData(
                json.loads(items_path.read_text(encoding="utf-8")),
                json.loads(blocks_path.read_text(encoding="utf-8")),
                json.loads(recipes_path.read_text(encoding="utf-8")),
                json.loads(foods_path.read_text(encoding="utf-8")),
                version=directory.name,
            )
    return _minimal_fallback_data()
