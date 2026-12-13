"""A data-only recipe compiler. No imports, expressions, external references or world access."""

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated, Literal, Self

from pydantic import Field, ValidationError, model_validator

from ..schemas import StrictModel
from ..world import Cell
from .blueprint import MAX_CELLS, PALETTE, Blueprint, check_size
from .curves import bezier, ogive, tracery
from .inspection import components as count_components
from .voxelizer import surface_cells

VIEWS = ("front", "back", "side", "top")

_Vector = Annotated[list[int], Field(min_length=3, max_length=3)]
_Name = Annotated[str, Field(pattern=r"^(?:[A-Za-z][A-Za-z0-9_-]{0,31})?$")]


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
        "group",
        "line",
        "bezier",
        "ogive",
        "tracery",
        "vault",
        "surface",
    ]
    at: _Vector
    size: _Vector
    material: str = Field(default="", max_length=48)
    id: _Name = ""
    parent: _Name = ""
    relative_to: _Name = ""
    socket: Literal["origin", "top", "bottom", "left", "right", "front", "back", "center"] = (
        "origin"
    )
    points: list[_Vector] = Field(default_factory=list, max_length=4)
    thickness: int = Field(default=1, ge=1, le=16)
    spokes: int = Field(default=12, ge=3, le=48)
    op: Literal["add", "subtract", "intersect"] = "add"
    repeat: int = Field(default=1, ge=1, le=64)
    offset: _Vector = [0, 0, 0]
    turns: int = Field(default=0, ge=0, le=3)
    mirror: bool = False
    hollow: bool = False
    when: Literal["always", "even", "odd"] = "always"

    @model_validator(mode="after")
    def check_geometry(self) -> Self:
        check_size(tuple(self.size))
        if any(abs(v) > 512 for v in self.at + self.offset):
            raise ValueError("构件变换越界")
        if self.socket != "origin" and not self.relative_to:
            raise ValueError("相对定位需要参照构件")
        if self.shape == "group":
            if not self.id or self.material:
                raise ValueError("组需要名称，材料由其子构件声明")
        elif self.material not in PALETTE:
            raise ValueError("构件材料不受支持")
        w, h, d = self.size
        if self.shape == "tracery" and (w != h or w < 5):
            raise ValueError("窗花的宽高须相等且至少为五格")
        if self.shape in ("ogive", "vault"):
            if w < 3 or h < 2 or self.thickness > h:
                raise ValueError("拱的跨度、高度或厚度无效")
            if self.shape == "ogive" and self.thickness > w // 2:
                raise ValueError("尖拱厚度超过半跨")
            if self.shape == "vault" and d < 3:
                raise ValueError("交叉拱顶的进深至少为三格")
        if self.shape in ("line", "bezier", "surface"):
            counts = (2,) if self.shape == "line" else (3, 4)
            if len(self.points) not in counts or any(
                not 0 <= n < bound
                for point in self.points
                for n, bound in zip(point, self.size, strict=True)
            ):
                raise ValueError("控制点数量或范围错误")
        elif self.points:
            raise ValueError("只在线、曲线和面片上指定控制点")
        if self.hollow and self.shape in (
            "group",
            "line",
            "bezier",
            "surface",
            "ogive",
            "tracery",
            "vault",
        ):
            raise ValueError("此构件不能使用空心选项")
        if self.shape != "tracery" and self.spokes != 12:
            raise ValueError("只有窗花有辐条")
        if self.shape not in ("ogive", "vault") and self.thickness != 1:
            raise ValueError("只有尖拱与拱顶可指定厚度")
        return self


class Recipe(StrictModel):
    parts: list[Part] = Field(min_length=1, max_length=256)


def _shape(part: Part) -> Iterator[Cell]:
    w, h, d = part.size

    if part.shape == "surface":
        yield from surface_cells(part.points)
        return
    if part.shape in ("line", "bezier"):
        yield from bezier(*(tuple(point) for point in part.points))
        return
    if part.shape == "ogive":
        yield from ogive(w, h - 1, d, thickness=part.thickness)
        return
    if part.shape == "tracery":
        for x, y, _ in tracery(w, part.spokes):
            for z in range(d):
                yield x, y, z
        return
    if part.shape == "vault":
        # Each crossing section intersects two perpendicular pointed barrel profiles.
        def profile(length: int) -> list[int]:
            cap = [0] * length
            for i, y, _ in ogive(length, h - 1):
                cap[i] = max(y, cap[i])
            cap[0] = cap[-1] = 0
            return cap

        across, along = profile(w), profile(d)
        for x in range(w):
            for z in range(d):
                y = max(across[x], along[z])
                # Close exposed steps along steep sides to keep the vault face-connected.
                floor_x = min(across[max(0, x - 1)], across[min(w - 1, x + 1)])
                floor_z = min(along[max(0, z - 1)], along[min(d - 1, z + 1)])
                edge = min(y, max(floor_x, along[z]), max(floor_z, across[x]))
                for level in range(max(0, edge + 1 - part.thickness), y + 1):
                    yield x, level, z
        return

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
                yield x, y, z


@dataclass
class _Node:
    part: Part
    origin: Cell
    copies: list[int]
    instances: int
    depth: int
    children: list[Self] = field(default_factory=list)

    def place(self, p: Cell, copy: int) -> Cell:
        x, y, z = p
        w, _, d = self.part.size
        if self.part.mirror:
            x = w - 1 - x
        for _ in range(self.part.turns):
            x, z, w, d = d - 1 - z, x, d, w
        ox, oy, oz = self.origin
        i, j, k = self.part.offset
        return x + ox + copy * i, y + oy + copy * j, z + oz + copy * k

    def enclosing(self, lo: Cell, hi: Cell, *, first: bool) -> tuple[Cell, Cell]:
        # Rotations are signed permutations. Opposite corners give exact axis extrema.
        points = [
            self.place(p, copy)
            for p in (lo, hi)
            for copy in (self.copies[0], self.copies[0] if first else self.copies[-1])
        ]
        axes = list(zip(*points, strict=True))
        return tuple(map(min, axes)), tuple(map(max, axes))

    def bounds(self) -> tuple[Cell, Cell]:
        return self.enclosing((0, 0, 0), tuple(n - 1 for n in self.part.size), first=False)


@dataclass(frozen=True)
class Assembly:
    blueprint: Blueprint
    components: dict[str, dict]
    work: int


def _anchor(part: Part, ref: _Node) -> Cell:
    lo, hi = ref.bounds()
    w, h, d = part.size
    size = (d, h, w) if part.turns % 2 else (w, h, d)
    # Anchor the repeated extent, including negative pitch and skipped even/odd copies.
    copies = _copies(part)
    if not copies:
        return lo
    low = [min(copies[0] * v, copies[-1] * v) for v in part.offset]
    high = [max(copies[0] * v, copies[-1] * v) for v in part.offset]
    base = list(lo)
    if part.socket == "center":
        for i in range(3):
            base[i] = (lo[i] + hi[i] - size[i] + 1 - high[i] - low[i]) // 2
    elif part.socket != "origin":
        axis, sign = {
            "left": (0, -1),
            "right": (0, 1),
            "bottom": (1, -1),
            "top": (1, 1),
            "front": (2, -1),
            "back": (2, 1),
        }[part.socket]
        base[axis] = hi[axis] + 1 - low[axis] if sign > 0 else lo[axis] - size[axis] - high[axis]
    return tuple(base)


def _copies(part: Part) -> list[int]:
    return [
        i for i in range(part.repeat) if part.when == "always" or i % 2 == int(part.when == "odd")
    ]


def _arrange(recipe: Recipe) -> tuple[list[_Node], dict[str, _Node], int]:
    roots = []
    names = {}
    work = 0
    mesh_work = 0
    for part in recipe.parts:
        if part.id and part.id in names:
            raise ValueError("构件名重复")
        parent = names.get(part.parent)
        if part.parent and (not parent or parent.part.shape != "group"):
            raise ValueError("父组必须在子构件之前声明")
        depth = parent.depth + 1 if parent else 1
        if depth > 6:
            raise ValueError("组装最多六层")
        origin = tuple(part.at)
        if part.relative_to:
            other = names.get(part.relative_to)
            if not other or other.part.parent != part.parent or not other.copies:
                raise ValueError("只能引用前面已放置的同级构件")
            anchor = _anchor(part, other)
            origin = tuple(n + offset for n, offset in zip(anchor, part.at, strict=True))
        copies = _copies(part)
        instances = (parent.instances if parent else 1) * len(copies)
        node = _Node(part, origin, copies, instances, depth)
        if part.id:
            names[part.id] = node
        if part.shape != "group":
            # Retain the previous conservative charge for skipped copies.
            work += math.prod(part.size) * part.repeat * (parent.instances if parent else 1)
        if part.shape == "surface":
            a, b, _ = sorted(part.size, reverse=True)
            mesh_work += max(64, a * b) * max(1, instances)
            if mesh_work > 250_000:
                raise ValueError("面片投影工作量越界")
        if work > 2_000_000 or instances > 2_000_000:
            raise ValueError("配方计算量越界")
        if parent:
            parent.children.append(node)
        else:
            roots.append(node)
        if copies:
            lo, hi = node.bounds()
            limits = parent.part.size if parent else (512, 512, 512)
            if min(lo) < 0 or any(n >= bound for n, bound in zip(hi, limits, strict=True)):
                raise ValueError("构件超出局部组或蓝图范围")
    if any(n.part.shape == "group" and not n.children for n in names.values()):
        raise ValueError("空组没有可构建的子构件")
    return roots, names, work


def _paint(nodes: list[_Node]) -> dict[Cell, str]:
    cells = {}
    for node in nodes:
        part = node.part
        if not node.instances:
            if part.op == "intersect":
                cells.clear()
            continue
        group = _paint(node.children) if node.children else None
        mask = {}
        for copy in node.copies:
            for local in group if group is not None else _shape(part):
                p = node.place(local, copy)
                if part.op == "subtract":
                    cells.pop(p, None)
                elif part.op == "intersect":
                    if p in cells:
                        mask[p] = cells[p]
                else:
                    cells[p] = group[local] if group is not None else part.material
                    if len(cells) > MAX_CELLS:
                        raise ValueError("方块数量超限")
        if part.op == "intersect":
            cells = mask
    return cells


def _validated(spec: dict) -> Recipe:
    try:
        return Recipe.model_validate(spec)
    except ValidationError as exc:
        # Locate the first error without echoing an unknown key or untrusted value.
        issue = exc.errors(include_url=False, include_input=False, include_context=False)[0]
        path = issue["loc"]
        message = "建筑配方不符合声明式规范"
        if len(path) >= 2 and path[0] == "parts" and type(path[1]) is int:
            message += f" (parts[{path[1]}]"
            if len(path) > 2 and path[2] in Part.model_fields:
                message += "." + path[2]
            message += ")"
        raise ValueError(message) from None


def compile_assembly(name: str, spec: dict) -> Assembly:
    """Compile a bounded component hierarchy. No expressions or dynamic imports."""
    roots, names, work = _arrange(_validated(spec))
    bp = Blueprint(name, "自由设计 · 声明式配方", _paint(roots))
    components = {}
    for key, node in names.items():
        if not node.instances:
            continue
        lo, hi = (0, 0, 0), tuple(n - 1 for n in node.part.size)
        first = all_bounds = (lo, hi)
        current = node
        while current:
            first = current.enclosing(*first, first=True)
            all_bounds = current.enclosing(*all_bounds, first=False)
            current = names.get(current.part.parent)
        components[key] = dict(
            parent=node.part.parent,
            shape=node.part.shape,
            copies=node.instances,
            bounds=all_bounds,
            first=first,
        )
    return Assembly(bp, components, work)


def compile_recipe(name: str, spec: dict) -> Blueprint:
    return compile_assembly(name, spec).blueprint


def patch_recipe(
    spec: dict,
    patch: list[dict],
    *,
    drop: list[str] | None = None,
    append: list[dict] | None = None,
) -> dict:
    """Return the new validated recipe. Recompile before review and reapproval."""
    before = _validated(spec).model_dump(exclude_unset=True)
    patches = patch
    drop = [] if drop is None else drop
    extra = [] if append is None else append
    if (
        not all(isinstance(group, list) for group in (patches, drop, extra))
        or len(patches) > 32
        or len(drop) > 32
        or any(not isinstance(p, dict) for p in patches)
    ):
        raise ValueError("修订参数无效")
    keys = [p.get("id") for p in patches] + drop
    existing = {p["id"] for p in before["parts"] if p.get("id")}
    if any(type(k) is not str or k not in existing for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("修订需要唯一的已有构件 ID")
    changes = {p["id"]: p for p in patches}
    result = [p | changes.get(p.get("id"), {}) for p in before["parts"] if p.get("id") not in drop]
    candidate = _validated({"parts": result + extra})
    _arrange(candidate)
    return candidate.model_dump(exclude_unset=True)


def projection(plan: Assembly, view: str, focus: str = "") -> dict:
    """Orthographic, first visible material per pixel. A crop may include adjacent components."""
    if view not in VIEWS or (focus and focus not in plan.components):
        raise ValueError("构件或视角无效")
    bp = plan.blueprint
    if focus:
        lo, hi = plan.components[focus]["first"]
    else:
        lo, hi = (0, 0, 0), tuple(n - 1 for n in bp.size)
    u, v, depth = {"side": (2, 1, 0), "top": (0, 2, 1)}.get(view, (0, 1, 2))
    w, h = hi[u] + 1 - lo[u], hi[v] + 1 - lo[v]
    stride = max(1, math.ceil(w / 32), math.ceil(h / 20))
    cols, rows = math.ceil(w / stride), math.ceil(h / stride)
    pixels = [[" "] * cols for _ in range(rows)]
    nearest = [[513] * cols for _ in range(rows)]
    n = 0
    for p, material in bp.blocks.items():
        if focus and any(p[i] < lo[i] or p[i] > hi[i] for i in range(3)):
            continue
        n += 1
        x, y = p[u] - lo[u], hi[v] - p[v]
        if view == "back":
            x = w - x - 1
        x, y = x // stride, y // stride
        z = -p[depth] if view in ("back", "top", "side") else p[depth]
        if z < nearest[y][x]:
            nearest[y][x] = z
            if material == "glass":
                mark = "G"
            elif material in ("sea_lantern", "glowstone"):
                mark = "*"
            else:
                mark = "#"
            pixels[y][x] = mark
    return dict(
        view=view,
        crop=[lo, hi],
        crop_blocks=n,
        stride=stride,
        rows=["".join(row) for row in pixels],
    )


def compile_overview(name: str, spec: dict) -> tuple[Blueprint, dict]:
    """Generate the local blueprint, global component directory and compact review views."""
    result = compile_assembly(name, spec)
    bp = result.blueprint
    connected, floating = count_components(set(bp.blocks))
    return bp, {
        "components": result.components,
        "work": result.work,
        "size": bp.size,
        "blocks": len(bp.blocks),
        "connected_parts": connected,
        "disconnected_cells": floating,
        "projections": {view: projection(result, view) for view in ("front", "side", "top")},
    }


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

    def add(key, at, size, material, shape="box", **kwargs):
        parts.append(dict(id=key, at=at, size=size, material=material, shape=shape, **kwargs))

    add("plinth", [1, 0, 1], [w + 2, 1, d + 2], trim)
    add("floor", [2, 0, 2], [w, 1, d], base)
    add("walls", [2, 1, 2], [w, h, d], "white_concrete" if japanese else base, "wall")
    for side, x in (("left", 2), ("right", w + 1)):
        add(
            side + "_glass",
            [x, 2, 4],
            [1, h - 2, 2],
            "glass",
            repeat=(d - 3) // 4,
            offset=[0, 0, 4],
        )
        add(side + "_piers", [x, 1, 2], [1, h, 1], trim, repeat=(d + 3) // 4, offset=[0, 0, 4])
    for side, z in (("front", 2), ("back", d + 1)):
        add(
            side + "_glass",
            [4, 2, z],
            [2, h - 2, 1],
            "glass",
            repeat=(w - 3) // 4,
            offset=[4, 0, 0],
        )
    add("entry_void", [w // 2 + 1, 1, 2], [3, 3, 1], base, op="subtract")
    add("entry_arch", [w // 2, 1, 1], [5, 4, 1], trim, "arch")
    add("ceiling", [1, h + 1, 1], [w + 2, 1, d + 2], trim)
    for x in range(5, w, 6):
        add(
            f"lights_{x}",
            [x, h + 1, 5],
            [1, 1, 1],
            "sea_lantern",
            repeat=max(1, (d - 3) // 6),
            offset=[0, 0, 6],
        )
    if modern:
        add("roof", [3, h + 2, 3], [w - 2, 1, d - 2], "glass")
    else:
        add(
            "roof",
            [0, h + 2, 0],
            [w + 4, w // 2 if gothic else 4, d + 4],
            trim,
            "gable",
            hollow=True,
        )
    if gothic:
        for side, x in (("left", 1), ("right", w - 2)):
            add(side + "_tower", [x, 1, 1], [5, h + 6, 5], base, "wall")
            add(side + "_spire", [x - 1, h + 7, 0], [7, 10, 7], trim, "pyramid")
    return {"parts": parts}
