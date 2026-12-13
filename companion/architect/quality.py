"""Compare occupied cells to documented dimensions and landmarks, separately from server receipt."""

import math
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from ..world import Cell
from .blueprint import MAX_CELLS, check_size
from .inspection import components
from .landmarks import Reference

type Layer = set[tuple[int, int]]
type Levels = dict[int, Layer]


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


def _clock(
    blocks: Mapping[Cell, str],
    layers: Levels,
    width: int,
    height: int,
    ref: Reference,
    values: dict,
) -> dict[str, bool]:
    dials = [set() for _ in range(4)]
    for (x, y, z), block in blocks.items():
        if block not in ("lapis_block", "sea_lantern"):
            continue
        for i, side in enumerate((x == 0, x == width - 1, z == 0, z == width - 1)):
            if side:
                dials[i].add((y, z if i < 2 else x))
    levels = []
    diameters = []
    for dial in dials:
        if dial:
            ys = {y for y, _ in dial}
            levels.append((max(ys) + min(ys)) / 2)
            diameters.append(len({v for _, v in dial}))
    values.update(dial_elevations=levels, dial_widths=diameters)
    return {
        "四面表盘": len(levels) == 4
        and all(abs(y - ref.levels[0] * height / ref.height_m) <= 1.5 for y in levels)
        and all(abs(d - 7 * height / ref.height_m) <= 1.5 for d in diameters),
        "尖顶": len(layers[height - 1]) <= 4
        and blocks.get((width // 2, height - 1, width // 2)) == "gold_block",
    }


def _mausoleum(
    blocks: Mapping[Cell, str],
    layers: Levels,
    width: int,
    height: int,
    ref: Reference,
    values: dict,
) -> dict[str, bool]:
    scale = height / ref.height_m
    base, roof, drum, finial = (round(y * scale) for y in ref.levels)
    zones = [set() for _ in range(4)]
    for x, y, z in blocks:
        if (
            y >= base
            and min(x, width - 1 - x) < width * 0.12
            and min(z, width - 1 - z) < width * 0.12
        ):
            zones[2 * int(x >= width // 2) + int(z >= width // 2)].add(y)
    tips = [max(tier) + 1 - base if tier else 0 for tier in zones]
    centre = width // 2
    interior = layers[(base + roof) // 2]
    through = not any(x == centre or z == centre for x, z in interior)
    spans = [len({x for x, z in layers[y] if z == centre}) for y in range(drum, finial)]
    widths = [
        max(points) - min(points) + 1 if points else 0
        for points in ({x for x, z in layers[y] if z == centre} for y in range(drum, finial))
    ]
    values.update(minaret_heights=tips, bulb_max_width=max(widths, default=0))
    return {
        "四角塔": all(abs(h - 41 * scale) <= 1.5 for h in tips)
        and all(len(tier) == tip for tier, tip in zip(zones, tips, strict=True)),
        "四面拱门": through and len(interior) > 0,
        "葱形穹顶": len(widths) > 2 and max(widths) > max(widths[0], widths[-1]) and min(spans) > 0,
        "鎏金尖顶": blocks.get((centre, height - 1, centre)) == "gold_block",
    }


def _arena(layers: Levels, width: int, height: int, depth: int, values: dict) -> dict[str, bool]:
    target = {
        (x, z)
        for x in range(width)
        for z in range(depth)
        if ((2 * x + 1 - width) / width) ** 2 + ((2 * z + 1 - depth) / depth) ** 2 <= 1
    }
    footprint = {p for layer in layers.values() for p in layer}
    score = _iou(target, footprint)
    wall = layers[height - 1]
    openings = []
    for story in range(4):
        level = round((story + 0.41) * height / 4)
        openings.append(1 - len(wall & layers[level]) / max(1, len(wall)))
    values.update(footprint_iou=round(score, 5), aperture_ratios=[round(x, 3) for x in openings])
    return {
        "椭圆轮廓": score >= 0.97,
        "三层拱廊": all(0.35 < ratio < 0.8 for ratio in openings[:3]),
        "顶层窗洞": 0.02 < openings[3] < 0.35,
        "露天场心": not any(
            (width // 2, depth // 2) in level for y, level in layers.items() if y > 0
        ),
    }


def _cathedral(
    blocks: Mapping[Cell, str],
    layers: Levels,
    width: int,
    height: int,
    ref: Reference,
    values: dict,
) -> dict[str, bool]:
    scale = height / ref.height_m
    entrance = {x for x, z in layers[1] if z == 0}
    west = {p: b for p, b in blocks.items() if p[2] == 0}
    rose = {x for (x, _, _), b in west.items() if b in ("lapis_block", "glass")}
    towers = [
        max((y + 1 for x, y, _ in west if (x < width // 2) == left), default=0)
        for left in (True, False)
    ]
    gaps = sum((x + 1 not in entrance) for x in entrance) - 1
    values.update(tower_heights=towers, rose_width=len(rose), portals=gaps)
    return {
        "西面双塔": all(abs(measured - 69 * scale) <= 1.5 for measured in towers)
        and (width // 2, 0) not in layers[max(towers) - 1],
        "中轴尖顶": any(x == width // 2 and z > 0 for x, z in layers[height - 1]),
        "西玫瑰窗": abs(len(rose) - 9.7 * scale) <= 1.5,
        "三座入口": gaps == 3,
    }


def _sails(
    blocks: Mapping[Cell, str], width: int, height: int, depth: int, values: dict
) -> dict[str, bool]:
    podium = round(height * 0.17)
    roof = {p for p, b in blocks.items() if p[1] > podium and b not in ("air", "structure_void")}
    profiles = [[0] * depth, [0] * depth]
    for x, y, z in roof:
        side = int(x >= width // 2)
        profiles[side][z] = max(y, profiles[side][z])
    peaks = []
    for line in profiles:
        # Ignore flat quantisation runs when counting distinct local peaks.
        contour = [h for i, h in enumerate(line) if i == 0 or h != line[i - 1]]
        peaks.append(
            sum(
                a < b > c and b > height * 0.4 for a, b, c in zip(contour, contour[1:], contour[2:])
            )
        )
    groups = components(roof)[0]
    values.update(roof_groups=groups, silhouette_peaks=peaks)
    return {
        "三组壳顶": groups == 3,
        "主厅帆形轮廓": min(peaks) >= 3,
        "玻璃幕墙": sum(b == "glass" for b in blocks.values()) >= height,
    }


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
    axes = []
    if ref.family not in ("cathedral", "sails"):
        axes.append(sum((x, y, depth - 1 - z) in cells for x, y, z in cells) / len(cells))
    if ref.family not in ("campanile", "sails"):
        axes.append(sum((width - 1 - x, y, z) in cells for x, y, z in cells) / len(cells))
    values = dict(
        size=(width, height, depth),
        count=len(cells),
        symmetry=round(min(axes), 5) if axes else None,
        dimension_error_blocks=[round(e, 4) for e in errors],
    )
    checks = {
        "尺寸比例": all(e <= max(1.5, 0.03 * t) for e, t in zip(errors, expected, strict=True)),
        "每层非空": len(layers) == height,
        "面连通": components(set(cells))[0] == 1,
    }
    if axes:
        checks["镜像对称"] = min(axes) >= 0.985
    if ref.family == "cathedral":
        checks.update(_cathedral(blocks, layers, width, height, ref, values))
    elif ref.family == "sails":
        checks.update(_sails(blocks, width, height, depth, values))
    elif ref.family == "clock":
        checks.update(_clock(blocks, layers, width, height, ref, values))
    elif ref.family == "mausoleum":
        checks.update(_mausoleum(blocks, layers, width, height, ref, values))
    elif ref.family == "arena":
        checks.update(_arena(layers, width, height, depth, values))
    elif ref.family == "pyramid":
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
