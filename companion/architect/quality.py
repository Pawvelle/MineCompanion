"""Compare occupied cells to documented dimensions and landmarks, separately from server receipt."""

import math
from collections import defaultdict
from collections.abc import Mapping, Set
from typing import Any

from ..world import Cell
from .blueprint import MAX_CELLS, check_size
from .landmarks import Reference

type Layer = set[tuple[int, int]]
type Levels = dict[int, Layer]


def _connected(points: Set[Cell]) -> bool:
    """Six-neighbour support is stricter than edge or corner contact."""
    remaining = set(points)
    stack = [remaining.pop()]
    while stack:
        x, y, z = stack.pop()
        for position in (
            (x - 1, y, z),
            (x + 1, y, z),
            (x, y - 1, z),
            (x, y + 1, z),
            (x, y, z - 1),
            (x, y, z + 1),
        ):
            if position in remaining:
                remaining.remove(position)
                stack.append(position)
    return not remaining


def _iou(expected: set, actual: set) -> float:
    overlap = len(expected.intersection(actual))
    return overlap / (len(expected) + len(actual) - overlap)


def _triangle(size: int, height: int, projected: set[tuple[int, int]]) -> float:
    # Sample the analytic triangle at voxel centres, independent of the course generator.
    target = {
        (x, y)
        for x in range(size)
        for y in range(height)
        if abs(2 * x + 1 - size) / size <= 1 - (y + 0.5) / height
    }
    return _iou(target, projected)


def _pyramid(layers: Levels, width: int, height: int, depth: int, values: dict) -> dict[str, bool]:
    front = _triangle(width, height, {(x, y) for y, level in layers.items() for x, _ in level})
    side = _triangle(depth, height, {(z, y) for y, level in layers.items() for _, z in level})
    values.update(front_iou=round(front, 5), side_iou=round(side, 5))
    perimeter = all((x, z) in layers[0] for x in range(width) for z in (0, depth - 1)) and all(
        (x, z) in layers[0] for z in range(depth) for x in (0, width - 1)
    )
    return {
        "闭合底边": perimeter,
        "中央尖顶": layers[height - 1]
        == {(x, z) for x in ((width - 1) // 2, width // 2) for z in ((depth - 1) // 2, depth // 2)},
        "正侧面三角轮廓": min(front, side) >= 0.925,
    }


def _lattice(
    layers: Levels, width: int, height: int, ref: Reference, values: dict
) -> dict[str, bool]:
    centre = (width - 1) // 2
    base = layers[0]
    foot = sum((x, 0) in base for x in range(centre + 1))
    supports = {
        (x, z)
        for x in range(width)
        for z in range(width)
        if min(x, width - 1 - x) < foot and min(z, width - 1 - z) < foot
    }
    low, mid, high = (round(level * height / ref.height_m) for level in ref.levels)
    widths = [
        sum((x, centre) in layers.get(y, set()) for x in range(width)) for y in (low, mid, high)
    ]
    values.update(foot_width=foot, deck_widths=widths, deck_levels=(low, mid, high))
    return {
        "格构分辨率": height >= 48,
        "四方基脚": base == supports
        and 0 < foot < centre
        and abs(foot - height * 25 / ref.height_m) <= 1.5,
        "贯通拱洞": all(
            all(x != centre and z != centre for x, z in layers[y]) for y in range(round(low * 0.60))
        ),
        "拱顶横梁": any(
            any(x == centre for x, _ in layers[y]) for y in range(round(low * 0.60), low)
        ),
        "三层平台": all((centre, centre) in layers.get(y, set()) for y in (low, mid, high))
        and widths[0] > widths[1] > widths[2] >= 2,
        "塔颈收分": len(layers[height - 1]) <= 4
        and len(layers[(mid + high) // 2]) < len(layers[mid]),
    }


def _hall(blocks: Mapping[Cell, str], height: int, ref: Reference, values: dict) -> dict[str, bool]:
    roofs: dict[int, set[int]] = defaultdict(set)
    posts: set[tuple[int, int]] = set()
    podium, *eaves = [round(level * height / ref.height_m) for level in ref.levels]
    finial = False
    for (x, y, z), material in blocks.items():
        if material in ("blue_concrete", "lapis_block"):
            roofs[y].add(x)
        if y == podium and material == "red_concrete":
            posts.add((x, z))
        if y == height - 1 and material == "gold_block":
            finial = True
    starts = sorted(y for y in roofs if y - 1 not in roofs)
    spans = [max(roofs[y]) - min(roofs[y]) + 1 for y in starts]
    values.update(eave_levels=starts, eave_widths=spans)
    return {
        "白石圆坛": any(y == 0 and b == "quartz_block" for (_, y, _), b in blocks.items()),
        "朱红柱廊": len(posts) >= 28,
        "三重蓝檐": starts == eaves and len(spans) == 3 and spans[0] > spans[1] > spans[2],
        "金色宝顶": finial,
    }


def _campanile(
    blocks: Mapping[Cell, str], layers: Levels, height: int, ref: Reference, values: dict
) -> dict[str, bool]:
    decks = sorted(
        {
            y
            for (_, y, _), block in blocks.items()
            if block == "light_gray_concrete" and y < height - 1
        }
    )

    def centre(layer: Layer) -> float:
        return sum(x for x, _ in layer) / len(layer)

    shift = centre(layers[height - 1]) - centre(layers[0])
    expected = math.tan(math.radians(ref.tilt_deg)) * (height - 1)
    values.update(deck_levels=decks, drift=round(shift, 3), expected_drift=round(expected, 3))
    return {"八层分隔": len(decks) == 8, "塔轴倾斜": shift > 0 and abs(shift - expected) <= 1.5}


def review(ref: Reference, blocks: Mapping[Cell, str]) -> dict[str, Any]:
    """Evaluate canonical local orientation. A passed check is not visual or world acceptance."""
    if not blocks or len(blocks) > MAX_CELLS:
        raise ValueError("缺少可检查的蓝图或方块超出上限。")
    cells = {p for p, b in blocks.items() if b not in ("air", "structure_void")}
    if not cells or any(min(p[i] for p in cells) != 0 for i in range(3)):
        raise ValueError("比较前需把实心方块对齐至局部坐标原点。")
    width, height, depth = (max(p[i] for p in cells) + 1 for i in range(3))
    check_size((width, height, depth))
    layers: Levels = defaultdict(set)
    for x, y, z in cells:
        layers[y].add((x, z))
    measured = width if ref.family != "campanile" else max(x for x, _ in layers[0]) + 1
    scale = height / ref.height_m
    expected = (ref.width_m * scale, ref.depth_m * scale)
    errors = [abs(dx - target) for dx, target in zip((measured, depth), expected, strict=True)]
    symmetry = sum((x, y, depth - 1 - z) in cells for x, y, z in cells) / len(cells)
    if ref.family != "campanile":
        symmetry = min(
            symmetry, sum((width - 1 - x, y, z) in cells for x, y, z in cells) / len(cells)
        )
    values = dict(
        size=(width, height, depth),
        count=len(cells),
        symmetry=round(symmetry, 5),
        dimension_error_blocks=[round(e, 4) for e in errors],
    )
    checks = {
        "尺寸比例": all(e <= max(1.5, 0.03 * t) for e, t in zip(errors, expected, strict=True)),
        "每层非空": len(layers) == height,
        "面连通": _connected(cells),
        "镜像对称": symmetry >= 0.985,
    }
    if ref.family == "pyramid":
        checks.update(_pyramid(layers, width, height, depth, values))
    elif ref.family == "lattice":
        checks.update(_lattice(layers, width, height, ref, values))
    elif ref.family == "hall":
        checks.update(_hall(blocks, height, ref, values))
    elif ref.family == "campanile":
        checks.update(_campanile(blocks, layers, height, ref, values))
    failed = [name for name, ok in checks.items() if not ok]
    return {
        "passed": not failed,
        "checks": checks,
        "metrics": values,
        "summary": (
            "未通过：" + "、".join(failed) if failed else f"通过 {len(checks)} 项几何检查。"
        )
        + (" 需人工对照参考图。" if ref.sources else " 手工尺寸，缺少独立来源。"),
    }
