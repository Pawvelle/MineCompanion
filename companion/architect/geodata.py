"""Convert a licensed local WGS84 Polygon into an approximate, site-independent massing."""

import hashlib
import json
import math
import re
from collections import deque
from collections.abc import Iterator
from itertools import pairwise

from .blueprint import Blueprint, check_size
from .geometry import Field, box

MAX_BYTES = 1 << 20
_MAX_POINTS = 512
_LICENSES = {
    "user-owned",
    "own",
    "public domain",
    "cc0",
    "cc0-1.0",
    "cc by 4.0",
    "cc-by-4.0",
    "cc by-sa 4.0",
    "cc-by-sa-4.0",
    "odbl-1.0",
    "odbl 1.0",
}
_MATERIALS = {
    "brick": "bricks",
    "stone": "stone_bricks",
    "wood": "oak_planks",
    "concrete": "light_gray_concrete",
    "tiles": "terracotta",
    "slate": "gray_concrete",
    "marble": "smooth_quartz",
}
type Point = tuple[float, float]
type Ring = list[Point]
type Pixel = tuple[int, int]


def _object(items: list[tuple[str, object]]) -> dict:
    if len(items) > 256 or len(dict(items)) != len(items):
        raise ValueError("GeoJSON 有重复字段或对象过大。")
    return dict(items)


def _polygon(data: bytes) -> tuple[dict, list]:
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("GeoJSON 限 1 MiB。")
    try:
        record = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_object)
    except (RecursionError, ValueError):
        raise ValueError("GeoJSON 无效、嵌套过深或有重复字段。") from None
    if not isinstance(record, dict) or "crs" in record:
        raise ValueError("请使用 WGS84 经纬度坐标。")
    if record.get("type") == "FeatureCollection":
        features = record.get("features")
        if not isinstance(features, list) or len(features) != 1:
            raise ValueError("每次只导入一座建筑的轮廓。")
        record = features[0]
    if not isinstance(record, dict) or record.get("type") != "Feature" or "crs" in record:
        raise ValueError("需要带资料来源的 GeoJSON Feature。")
    props, shape = record.get("properties"), record.get("geometry")
    if (
        not isinstance(shape, dict)
        or shape.get("type") != "Polygon"
        or "crs" in shape
        or not isinstance(props, dict)
    ):
        raise ValueError("仅支持带 properties 的 Polygon。")
    rings = shape.get("coordinates")
    if (
        not isinstance(rings, list)
        or not 1 <= len(rings) <= 16
        or not all(isinstance(r, list) and len(r) >= 4 for r in rings)
        or sum(map(len, rings)) > _MAX_POINTS
    ):
        raise ValueError("轮廓需有外环，最多 16 个环、512 个坐标点。")
    return props, rings


def _provenance(props: dict) -> tuple[str, str]:
    source, rights = props.get("source"), props.get("license")
    if (
        not isinstance(source, str)
        or not source.strip()
        or len(source) > 240
        or not source.isprintable()
        or any(c in source for c in "<>")
    ):
        raise ValueError("请在 source 中注明公开来源或自有测绘的作者。")
    if not isinstance(rights, str) or rights.casefold() not in _LICENSES:
        raise ValueError("请提供已核实的 license，如 CC0-1.0、ODbL-1.0 或 user-owned。")
    if re.search(r"openstreetmap|\bosm\b", source, re.I):
        if not rights.lower().startswith("odbl"):
            raise ValueError("请核实 OpenStreetMap 数据授权并保留 ODbL 归属。")
        source += " · © OpenStreetMap contributors · https://www.openstreetmap.org/copyright"
    return source, rights


def _project(rings: list) -> tuple[list[Ring], float, float]:
    """Local tangent scale on EPSG:7030, with east as X and geographic south as Z."""
    for ring in rings:
        if ring[0] != ring[-1]:
            raise ValueError("地理轮廓必须首尾闭合。")
        for p in ring:
            if (
                not isinstance(p, list)
                or len(p) not in (2, 3)
                or any(type(v) not in (int, float) or not -100000 <= v <= 100000 for v in p)
                or abs(p[0]) > 180
                or abs(p[1]) > 85
            ):
                raise ValueError("无效经纬度，暂不支持极区数据。")
    longitudes = [p[0] for ring in rings for p in ring]
    latitudes = [p[1] for ring in rings for p in ring]
    west, east = min(longitudes), max(longitudes)
    south, north = min(latitudes), max(latitudes)
    mid = math.radians((north + south) / 2)
    f = 1 / 298.257223563
    e2 = f * (2 - f)
    k = 1 - e2 * math.sin(mid) ** 2
    n = 6378137 / math.sqrt(k)
    dx = math.radians(n * math.cos(mid))
    dz = math.radians(n * (1 - e2) / k)
    width, depth = (east - west) * dx, (north - south) * dz
    if min(width, depth) < 1 or max(width, depth) > 2000:
        raise ValueError("仅支持单体建筑的局部轮廓，地面边长须在 1 至 2000 米内。")
    projected = [[((p[0] - west) * dx, (north - p[1]) * dz) for p in ring] for ring in rings]
    return projected, width, depth


def _cross(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _overlap(a: Point, b: Point, c: Point, d: Point) -> bool:
    if any(max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i]) for i in (0, 1)):
        return False
    return _cross(a, b, c) * _cross(a, b, d) <= 0 and _cross(c, d, a) * _cross(c, d, b) <= 0


def _hits(ring: Ring, z: float) -> list[float]:
    return sorted(
        x0 + (x1 - x0) * (z - z0) / (z1 - z0)
        for (x0, z0), (x1, z1) in pairwise(ring)
        if (z0 > z) != (z1 > z)
    )


def _topology(rings: list[Ring]) -> float:
    areas = []
    seen = []
    for idx, ring in enumerate(rings):
        edges = list(pairwise(ring))
        if len(set(ring[:-1])) != len(edges):
            raise ValueError("轮廓有重复顶点。")
        for i, (a, b) in enumerate(edges):
            if math.dist(a, b) < 0.001:
                raise ValueError("地理轮廓有过短边。")
            for j, (c, d) in enumerate(edges[:i]):
                if j == i - 1 or (j == 0 and i == len(edges) - 1):
                    continue
                if _overlap(a, b, c, d):
                    raise ValueError("地理轮廓自交。")
            if any(_overlap(a, b, c, d) for c, d in seen):
                raise ValueError("多个轮廓相交。")
        seen.extend(edges)
        areas.append(abs(sum(x * u - z * v for (x, z), (v, u) in edges)) / 2)
        for j, other in enumerate(rings):
            if not idx or j == idx:
                continue
            x, z = ring[0]
            inside = sum(hit > x for hit in _hits(other, z)) % 2 == 1
            if inside != (j == 0):
                raise ValueError("内庭须位于外环内且不能嵌套。")
    area = areas[0] - sum(areas[1:])
    if area <= 0 or min(areas) < 0.1:
        raise ValueError("轮廓面积过小。")
    return area


def _neighbors(p: Pixel) -> Iterator[Pixel]:
    x, z = p
    yield x - 1, z
    yield x + 1, z
    yield x, z - 1
    yield x, z + 1


def _raster(rings: list[Ring], width: int, depth: int, scale: float) -> set[Pixel]:
    # Pixel-centre scan conversion. Exclude holes explicitly even when winding is reversed.
    footprint: set[Pixel] = set()
    for i, ring in enumerate(rings):
        pixels = set()
        for z in range(depth):
            xs = _hits(ring, (z + 0.5) / scale)
            for lo, hi in zip(xs[::2], xs[1::2], strict=True):
                left = max(0, math.ceil(lo * scale - 0.5))
                right = min(width, math.ceil(hi * scale - 0.5))
                pixels.update((x, z) for x in range(left, right))
        if not pixels:
            raise ValueError("比例过小，轮廓或内庭消失。")
        if i == 0:
            footprint = pixels
        elif any(q not in footprint for p in pixels for q in _neighbors(p)):
            raise ValueError("比例过小，内庭与外墙相接。")
        else:
            footprint.difference_update(pixels)
    pending = footprint.copy()
    stack = [pending.pop()]
    while stack:
        for q in _neighbors(stack.pop()):
            if q in pending:
                pending.remove(q)
                stack.append(q)
    if pending:
        raise ValueError("轮廓缩放后不连通，请提升蓝图高度。")
    return footprint


def _number(value: object, label: str, upper: float) -> float:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,4}(?:[.][0-9]{1,4})? ?m?", value):
        value = float(value.removesuffix("m"))
    if type(value) not in (int, float) or not 0 < value <= upper:
        raise ValueError(f"{label} 数值越界，长度仅支持米。")
    return float(value)


def _heights(props: dict, height: int) -> tuple[float, int, int, str, list[str]]:
    shape = props.get("roof:shape", "flat")
    if shape not in ("flat", "gabled", "hipped"):
        raise ValueError("屋顶形状仅支持 flat、gabled 和 hipped。")
    if props.get("min_height", 0) not in (0, "0", "0 m"):
        raise ValueError("暂不支持离地建筑。")
    estimates = []
    levels = 0
    if "building:levels" in props:
        count = props["building:levels"]
        if isinstance(count, str) and count.endswith("m"):
            raise ValueError("层数不能包含单位。")
        n = _number(count, "地上层数", 128)
        if not n.is_integer():
            raise ValueError("地上层数必须为整数。")
        levels = int(n)
    pitched = shape != "flat"
    roof = 0.0
    if "roof:height" in props:
        roof = _number(props["roof:height"], "屋顶高度", 500)
        if not pitched:
            raise ValueError("平顶不采用额外屋顶高度。")
    if "height" in props:
        metres = _number(props["height"], "建筑总高", 2000)
    elif levels:
        metres = levels * 3 + (roof or (1.5 if pitched else 0))
        estimates.append("层高按 3 米估计")
    else:
        raise ValueError("缺少 height 或 building:levels。")
    if pitched and not roof:
        roof = metres * 0.2 if "height" in props else 1.5
        estimates.append(f"屋顶估高 {roof:g} 米")
    if metres < 1 or roof >= metres:
        raise ValueError("建筑或屋顶标高无效。")
    rise = max(1, round(height * roof / metres)) if pitched else 0
    # One floor slab and two clear blocks per storey, with a separate roof.
    capacity = (height - 1 - rise) // 3
    if not levels:
        levels = max(1, min(capacity, round((metres - roof) / 3)))
        estimates.append(f"按约 3 米层高及当前分辨率推演 {levels} 层")
    if levels > capacity:
        raise ValueError("比例过小，无法容纳楼层和屋顶，请增加高度。")
    return metres, levels, rise, shape, estimates


def _roof(
    plan: set[Pixel],
    boundary: set[Pixel],
    width: int,
    depth: int,
    shape: str,
    orientation: str,
    rise: int,
) -> dict[Pixel, int]:
    if shape == "flat":
        return {p: 0 for p in plan}
    if shape == "hipped":
        distances = {p: 0 for p in boundary}
        queue = deque(boundary)
        while queue:
            p = queue.popleft()
            for q in _neighbors(p):
                if q in plan and q not in distances:
                    distances[q] = distances[p] + 1
                    queue.append(q)
    else:
        axis = 1 if (width >= depth) == (orientation == "along") else 0
        size = (width, depth)[axis]
        distances = {p: min(p[axis], size - 1 - p[axis]) for p in plan}
    maximum = max(distances.values())
    if maximum == 0:
        raise ValueError("当前比例下无法表示斜屋面。")
    return {p: round(d * rise / maximum) for p, d in distances.items()}


def extrude(data: bytes, name: str, height: int) -> tuple[Blueprint, dict]:
    """Map a single geographic footprint to local XYZ. Server Y always comes from Survey."""
    if type(height) is not int or not 4 <= height <= 384:
        raise ValueError("GeoJSON 拉伸高度限 4 至 384 格。")
    props, raw = _polygon(data)
    source, rights = _provenance(props)
    metres, levels, rise, shape, estimates = _heights(props, height)
    scale = height / metres
    rings, w, d = _project(raw)
    width, depth = round(w * scale), round(d * scale)
    check_size((width, height, depth))
    if min(width, depth) < 4:
        raise ValueError("比例过小，建筑宽度和深度各需四格。")
    area = _topology(rings)
    plan = _raster(rings, width, depth, scale)
    error = abs(len(plan) / (scale * scale * area) - 1)
    if error > 0.20:
        raise ValueError("离散占地与资料面积偏差超过 20%，请调整尺寸。")
    rotation = props.get("rotation", 0)
    orientation = props.get("roof:orientation", "along")
    if (
        type(rotation) is not int
        or rotation not in (0, 90, 180, 270)
        or orientation not in ("along", "across")
    ):
        raise ValueError("旋转限 0、90、180、270 度，屋脊方向限 along、across。")
    wall = props.get("building:material", "concrete")
    roofing = props.get("roof:material", "slate")
    if any(not isinstance(v, str) or v not in _MATERIALS for v in (wall, roofing)):
        raise ValueError("暂不支持指定的建筑材料。")
    boundary = {p for p in plan if any(q not in plan for q in _neighbors(p))}
    # Pick a north-facing exterior doorway with adjacent piers and a clear landing.
    first: dict[int, int] = {}
    for x, z in boundary:
        first[x] = min(first.get(x, depth), z)
    options = [
        (x, z)
        for x, z in first.items()
        if (x - 1, z) in boundary
        and (x + 1, z) in boundary
        and (x, z + 1) in plan
        and (x, z + 1) not in boundary
    ]
    door = min(options, key=lambda p: (abs(2 * p[0] + 1 - width), p[1], p[0]), default=None)
    if door is None:
        estimates.append("未找到平直入口，门洞需另行设计")
    profile = _roof(plan, boundary, width, depth, shape, orientation, rise)
    field = Field()
    eaves = height - 1 - rise
    decks = {round(i * eaves / levels) for i in range(levels)}
    for (x, z), offset in profile.items():
        p = (x, z)
        if p in boundary:
            edges = sum(q not in plan for q in _neighbors(p))
            for y in range(eaves + offset):
                if p == door and y in (1, 2):
                    continue
                window = (
                    edges == 1 and (x + z) % 4 in (1, 2) and y not in decks and y - 1 not in decks
                )
                block = "glass" if window and y < eaves - 1 else _MATERIALS[wall]
                field.add([(x, y, z)], "stone_bricks" if y in decks else block)
        else:
            field.add(((x, y, z) for y in decks), "stone_bricks")
        lowest = min(profile.get(q, offset) for q in _neighbors(p))
        field.add(
            box((x, eaves + min(lowest, offset), z), (x, eaves + offset, z)), _MATERIALS[roofing]
        )
    bp = Blueprint(name, "GeoJSON 轮廓拉伸", field.blocks, (width, height, depth))
    if rotation:
        bp = bp.transform(rotation // 90)
    return bp, dict(
        source=source,
        license=rights,
        sha256=hashlib.sha256(data).hexdigest(),
        description="地理轮廓粗体量。门窗、楼板与屋顶为推演，落地标高以游戏勘测为准。",
        width_m=w,
        depth_m=d,
        height_m=metres,
        scale=scale,
        area_m2=area,
        footprint_error=error,
        levels=levels,
        roof=shape,
        rotation=rotation,
        estimates=estimates,
        interior_rings=len(rings) - 1,
        entrance=("北", "东", "南", "西")[rotation // 90] if door else None,
    )
