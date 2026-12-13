"""A data-only recipe compiler. No imports, expressions, external references or world access."""

import json
import math
import re
from collections.abc import Iterator
from typing import Literal

from pydantic import Field, ValidationError

from ..schemas import StrictModel
from ..world import Cell
from .blueprint import MAX_CELLS, PALETTE, Blueprint, check_size


class Part(StrictModel):
    shape: Literal[
        "box",
        "wall",
        "cylinder",
        "sphere",
        "dome",
        "cone",
        "pyramid",
        "gable",
        "arch",
        "stair",
        "frustum",
        "lattice",
    ]
    at: list[int] = Field(min_length=3, max_length=3)
    size: list[int] = Field(min_length=3, max_length=3)
    material: str = Field(max_length=48)
    op: Literal["add", "subtract", "intersect"] = "add"
    repeat: int = Field(default=1, ge=1, le=64)
    offset: list[int] = Field(default=[0, 0, 0], min_length=3, max_length=3)
    turns: int = Field(default=0, ge=0, le=3)
    mirror: bool = False
    hollow: bool = False
    when: Literal["always", "even", "odd"] = "always"


class Recipe(StrictModel):
    parts: list[Part] = Field(min_length=1, max_length=256)


def _shape(part: Part) -> Iterator[Cell]:
    w, h, d = part.size

    def inside(x: int, y: int, z: int) -> bool:
        if not (0 <= x < w and 0 <= y < h and 0 <= z < d):
            return False
        u, v, t = (2 * x + 1) / w - 1, (2 * z + 1) / d - 1, (y + 0.5) / h
        match part.shape:
            case "box":
                return True
            case "wall":
                return x in (0, w - 1) or z in (0, d - 1)
            case "stair":
                return y < math.ceil((z + 1) * h / d)
            case "cylinder":
                return u * u + v * v <= 1
            case "sphere":
                return u * u + v * v + (2 * t - 1) ** 2 <= 1
            case "dome":
                return u * u + v * v + t * t <= 1
            case "cone":
                return u * u + v * v <= max((1 - t) ** 2, 2 / min(w, d) ** 2)
            case "pyramid":
                return max(abs(u), abs(v)) <= 1 - y / h
            case "gable":
                return abs(u) <= 1 - y / h
            case "frustum":
                return max(abs(u), abs(v)) <= 1 - 0.6 * t
            case "arch":
                return abs(u) > 0.76 or t > 0.5 and u * u + ((t - 0.5) * 2) ** 2 > 0.6
            case "lattice":
                return x in (0, w - 1) or (x + y) % 6 == 0 or (x - y) % 6 == 0
        return False

    for x in range(w):
        for y in range(h):
            for z in range(d):
                if not inside(x, y, z):
                    continue
                if part.hollow and all(
                    inside(x + i, y + j, z + k)
                    for i, j, k in (
                        (1, 0, 0),
                        (-1, 0, 0),
                        (0, 1, 0),
                        (0, -1, 0),
                        (0, 0, 1),
                        (0, 0, -1),
                    )
                ):
                    continue
                a, b, c, e = (w - 1 - x if part.mirror else x), z, w, d
                for _ in range(part.turns):
                    a, b, c, e = e - 1 - b, a, e, c
                yield a, y, b


def compile_recipe(name: str, spec: dict) -> Blueprint:
    try:
        recipe = Recipe.model_validate(spec)
    except ValidationError:
        raise ValueError("建筑配方不符合声明式规范") from None
    cells = {}
    work = 0
    for part in recipe.parts:
        check_size(tuple(part.size))
        work += math.prod(part.size) * part.repeat
        if part.material not in PALETTE or work > 2_000_000:
            raise ValueError("材料不受支持或配方计算量越界")
        if any(abs(v) > 512 for v in part.at + part.offset):
            raise ValueError("构件变换越界")
        mask = set()
        for i in range(part.repeat):
            if part.when != "always" and i % 2 != int(part.when == "odd"):
                continue
            ox, oy, oz = (p + i * s for p, s in zip(part.at, part.offset, strict=True))
            for x, y, z in _shape(part):
                p = (x + ox, y + oy, z + oz)
                if not 0 <= min(p) <= max(p) < 512:
                    raise ValueError("构件坐标越界")
                if part.op == "subtract":
                    cells.pop(p, None)
                elif part.op == "intersect":
                    if p in cells:
                        mask.add(p)
                else:
                    cells[p] = part.material
                    if len(cells) > MAX_CELLS:
                        raise ValueError("方块数量超限")
        if part.op == "intersect":
            cells = {p: cells[p] for p in mask}
    return Blueprint(name, "自由设计 · 声明式配方", cells)


def brief(text: str) -> dict:
    """Offline program for a hall with an entrance, glazed bays, piers and concealed lights."""
    if text.strip().startswith("{"):
        return json.loads(text)
    modern = any(k in text.lower() for k in ("现代", "博物馆", "modern"))
    gothic = any(k in text.lower() for k in ("哥特", "城堡", "教堂", "gothic"))
    japanese = any(k in text.lower() for k in ("日式", "和风", "japanese"))
    if not (modern or gothic or japanese or re.search("房|屋|别墅|大厅|house", text, re.I)):
        raise ValueError("离线设计可指定日式别墅、现代博物馆或哥特教堂，也可输入 JSON 配方")
    w, h, d = (19, 12, 31) if gothic else (25, 8, 19) if modern else (17, 6, 13)
    if m := re.search(r"(\d+)\s*[x×]\s*(\d+)\s*[x×]\s*(\d+)", text):
        w, h, d = map(int, m.groups())
        if not (13 <= w <= 96 and 5 <= h <= 32 and 11 <= d <= 96):
            raise ValueError("建议大厅尺寸为宽 13–96、高 5–32、深 11–96")
    base = "stone_bricks" if gothic else "smooth_quartz" if modern else "oak_planks"
    trim = "gray_concrete" if modern or gothic else "dark_oak_planks"
    parts = []

    def add(at, size, material, shape="box", **kwargs):
        parts.append(dict(at=at, size=size, material=material, shape=shape, **kwargs))

    add([1, 0, 1], [w + 2, 1, d + 2], trim)
    add([2, 0, 2], [w, 1, d], base)
    add([2, 1, 2], [w, h, d], "white_concrete" if japanese else base, "wall")
    for x in (2, w + 1):
        add([x, 2, 4], [1, h - 2, 2], "glass", repeat=(d - 3) // 4, offset=[0, 0, 4])
        add([x, 1, 2], [1, h, 1], trim, repeat=(d + 3) // 4, offset=[0, 0, 4])
    for z in (2, d + 1):
        add([4, 2, z], [2, h - 2, 1], "glass", repeat=(w - 3) // 4, offset=[4, 0, 0])
    add([w // 2 + 1, 1, 2], [3, 3, 1], base, op="subtract")
    add([w // 2, 1, 1], [5, 4, 1], trim, "arch")
    add([1, h + 1, 1], [w + 2, 1, d + 2], trim)
    for x in range(5, w, 6):
        add([x, h + 1, 5], [1, 1, 1], "sea_lantern", repeat=max(1, (d - 3) // 6), offset=[0, 0, 6])
    if modern:
        add([3, h + 2, 3], [w - 2, 1, d - 2], "glass")
    else:
        add([0, h + 2, 0], [w + 4, w // 2 if gothic else 4, d + 4], trim, "gable", hollow=True)
    if gothic:
        for x in (1, w - 2):
            add([x, 1, 1], [5, h + 6, 5], base, "wall")
            add([x - 1, h + 7, 0], [7, 10, 7], trim, "pyramid")
    return {"parts": parts}
