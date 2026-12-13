"""Sparse local coordinates. Omitted cells mean preserve, never air."""

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache, cached_property, lru_cache
from types import MappingProxyType

from ..mcdata import MCDATA_PC_DIR
from ..world import Cell

DATA_VERSION = 4786
MAX_CELLS = 250_000
MAX_VOLUME = 12_000_000
COLORS = {
    "white": "eeeae0",
    "light_gray": "a6a29a",
    "gray": "535760",
    "black": "262631",
    "red": "b83221",
    "orange": "e78220",
    "yellow": "f4c335",
    "lime": "74b920",
    "green": "516631",
    "blue": "334fa4",
    "light_blue": "40a6ce",
    "cyan": "13888f",
    "purple": "7841ad",
    "magenta": "be48a9",
    "pink": "eb8ba4",
    "brown": "74513b",
}
PALETTE = {
    **{k + "_concrete": v for k, v in COLORS.items()},
    "stone": "838688",
    "stone_bricks": "898a88",
    "bricks": "a45943",
    "glowstone": "f7ca72",
    "sea_lantern": "d0ffff",
    "glass": "99cee0",
    "smooth_quartz": "fff5ea",
    "quartz_block": "eadfd5",
    "terracotta": "a56950",
    "gold_block": "ffcf31",
    "lapis_block": "223987",
    "iron_block": "c8c8c9",
    "oak_planks": "c2965b",
    "dark_oak_planks": "52351f",
    "spruce_planks": "87603b",
    "smooth_sandstone": "e6d196",
    "sandstone": "d6b47d",
    "cut_sandstone": "cda76a",
}


@cache
def registry() -> dict[str, dict]:
    path = MCDATA_PC_DIR / "26.1" / "blocks.json"
    if not path.is_file():
        return {name: {} for name in (*PALETTE, "air", "structure_void")}
    return {
        b["name"]: {p["name"]: p.get("values", ["true", "false"]) for p in b["states"]}
        for b in json.loads(path.read_bytes())
    }


@lru_cache(maxsize=4096)
def state(raw: str) -> str:
    """Validate provided properties, preserving omission of default properties in imports."""
    if not isinstance(raw, str) or len(raw) > 384:
        raise ValueError("非法方块状态")
    name, start, tail = raw.removeprefix("minecraft:").partition("[")
    if name not in registry():
        raise ValueError(f"26.1 注册表中找不到方块 {name}")
    if not start:
        return name
    props = {}
    for part in tail.removesuffix("]").split(","):
        key, _, value = part.partition("=")
        if not tail.endswith("]") or key in props or value not in registry()[name].get(key, []):
            raise ValueError("方块属性不符合 26.1 注册表")
        props[key] = value
    return name + "[" + ",".join(f"{k}={v}" for k, v in sorted(props.items())) + "]"


def check_size(size: Cell) -> None:
    if (
        len(size) != 3
        or any(type(v) is not int or not 1 <= v <= 512 for v in size)
        or math.prod(size) > MAX_VOLUME
    ):
        raise ValueError("尺寸越界，单边限 512，包围盒最多 1200 万格")


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Blueprint:
    name: str
    method: str
    blocks: Mapping[Cell, str]
    size: Cell | None = None

    def __post_init__(self) -> None:
        if not self.name or len(self.name) > 512 or not 0 < len(self.blocks) <= MAX_CELLS:
            raise ValueError("蓝图需包含 1 至 250000 格和有效名称")
        if self.size is None:
            object.__setattr__(
                self, "size", tuple(max(p[i] for p in self.blocks) + 1 for i in range(3))
            )
        check_size(self.size)
        result = {}
        for p, b in self.blocks.items():
            if len(p) != 3 or any(
                type(v) is not int or not 0 <= v < self.size[i] for i, v in enumerate(p)
            ):
                raise ValueError("蓝图坐标越界")
            result[p] = state(b)
        if not any(b != "air" for b in result.values()):
            raise ValueError("蓝图没有实体方块")
        object.__setattr__(self, "blocks", MappingProxyType(result))

    @cached_property
    def materials(self) -> dict[str, int]:
        return dict(Counter(self.blocks.values()).most_common())

    def pack(self) -> dict:
        palette = {b: i for i, b in enumerate(sorted(self.materials))}
        chunks = {}
        for (x, y, z), b in sorted(self.blocks.items()):
            key = str((x >> 4) * 32 + (z >> 4))
            chunks.setdefault(key, []).extend([256 * y + 16 * (z % 16) + x % 16, palette[b]])
        return dict(
            name=self.name,
            method=self.method,
            size=self.size,
            palette=list(palette),
            chunks=chunks,
            version=DATA_VERSION,
        )

    @cached_property
    def version(self) -> str:
        return digest(self.pack())

    @classmethod
    def unpack(cls, obj: dict) -> "Blueprint":
        if obj["version"] != DATA_VERSION:
            raise ValueError("蓝图数据版本不符")
        blocks = {}
        for chunk, rows in obj["chunks"].items():
            x, z = divmod(int(chunk), 32)
            for off, idx in zip(rows[::2], rows[1::2], strict=True):
                p = (16 * x + off % 16, off // 256, 16 * z + off // 16 % 16)
                if p in blocks or not 0 <= idx < len(obj["palette"]):
                    raise ValueError("蓝图分块损坏")
                blocks[p] = obj["palette"][idx]
        return cls(obj["name"], obj["method"], blocks, tuple(obj["size"]))

    def transform(
        self, turns: int = 0, mirror: bool = False, replace: Mapping[str, str] | None = None
    ) -> "Blueprint":
        result = {}
        w, h, d = self.size
        directions = ("north", "east", "south", "west")
        for (x, y, z), block in self.blocks.items():
            b = (replace or {}).get(block, block)
            if mirror:
                x = w - 1 - x
            a, c = w, d
            for _ in range(turns % 4):
                x, z = c - 1 - z, x
                a, c = c, a
            if "[" in b and (turns or mirror):
                if any(k in b for k in ("rotation=", "orientation=", "rail[")):
                    raise ValueError("此方块朝向需要额外转换")

                def rotate(match: re.Match) -> str:
                    i = directions.index(match.group())
                    return directions[((-i if mirror else i) + turns) % 4]

                b = re.sub(r"\b(north|east|south|west)\b", rotate, b)
                if turns % 2:
                    b = re.sub("axis=([xz])", lambda m: "axis=" + ("z" if m[1] == "x" else "x"), b)
                if mirror:
                    b = re.sub("left|right", lambda m: "left" if m[0] == "right" else "right", b)
            result[x, y, z] = b
        return Blueprint(self.name, self.method, result, (d, h, w) if turns % 2 else self.size)

    def diff(self, other: "Blueprint") -> dict[Cell, tuple[str | None, str | None]]:
        return {
            p: (self.blocks.get(p), other.blocks.get(p))
            for p in self.blocks.keys() | other.blocks.keys()
            if self.blocks.get(p) != other.blocks.get(p)
        }
