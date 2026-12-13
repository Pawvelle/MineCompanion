"""Face-connected architectural profiles in integer local coordinates."""

import math
from collections.abc import Iterator

from ..world import Cell
from .geometry import beam


def bezier(*points: Cell) -> Iterator[Cell]:
    """Sample a line, quadratic or cubic, bridging every diagonal via shared faces."""
    if not 2 <= len(points) <= 4 or any(
        len(p) != 3 or any(type(v) is not int or abs(v) > 1024 for v in p) for p in points
    ):
        raise ValueError("曲线需要 2 至 4 个整数 XYZ 控制点")
    if len(points) == 2:
        yield from beam(*points)
        return
    n = len(points) - 1
    # The largest derivative component is bounded by n times a control-polygon step.
    steps = n * max(
        abs(a - b) for p, q in zip(points, points[1:]) for a, b in zip(p, q, strict=True)
    )
    previous = points[0]
    yield previous
    for i in range(1, steps + 1):
        weights = [math.comb(n, j) * (steps - i) ** (n - j) * i**j for j in range(n + 1)]
        current = tuple(
            round(sum(v * w for v, w in zip(row, weights, strict=True)) / steps**n)
            for row in zip(*points, strict=True)
        )
        if previous != current:
            segment = beam(previous, current)
            next(segment)
            yield from segment
            previous = current


def ogive(width: int, rise: int, depth: int = 1, *, thickness: int = 1) -> Iterator[Cell]:
    """Pointed arch in XY, y=0 at the spring line, y=rise at the crown, extruded in Z."""
    if (
        any(type(n) is not int or not 1 <= n <= 512 for n in (width, rise, depth, thickness))
        or width < 3
        or thickness > min(rise + 1, width // 2)
    ):
        raise ValueError("尖拱跨度、矢高、进深或厚度不合法")
    half = (width - 1) / 2
    radius = (half * half + rise * rise) / (2 * half)

    def inset(y: int) -> int:
        if rise < half:
            # A depressed profile cannot be a pointed pair of circles with vertical tangents.
            return round(half * (1 - math.sqrt(max(0, 1 - (y / rise) ** 2))))
        return round(radius - math.sqrt(max(0, radius * radius - y * y)))

    for y in range(rise + 1):
        lo = min(int(half), inset(y))
        end = int(half) if y + thickness >= rise else inset(y + thickness)
        hi = min(int(half), max(end, lo + thickness - 1))
        for i in range(lo, hi + 1):
            for z in range(depth):
                yield i, y, z
                if i < half:
                    yield width - 1 - i, y, z


def tracery(diameter: int, spokes: int = 12) -> Iterator[Cell]:
    """Rose window stonework. Fit radial petals only when they survive voxelization."""
    if (
        type(diameter) is not int
        or not 5 <= diameter <= 512
        or type(spokes) is not int
        or not 3 <= spokes <= 48
    ):
        raise ValueError("玫瑰窗直径或辐条数不合法")
    r = (diameter - 1) / 2
    hub = max(1, r * 0.2)
    sector = math.tau / spokes
    petal = min(r * 0.175, r * 0.825 * math.sin(sector / 2))

    def rim(x: float, y: float, radius: float) -> bool:
        # Project half the voxel onto the circle normal. Ties include both sides.
        distance = math.hypot(x, y)
        return distance > 0 and abs(distance - radius) * distance <= 0.51 * (abs(x) + abs(y))

    for x in range(diameter):
        for y in range(diameter):
            u, v = x - r, y - r
            distance = math.hypot(u, v)
            if rim(u, v, r) or rim(u, v, hub) or (r >= 10 and rim(u, v, r * 0.65)):
                yield x, y, 0
                continue
            if not hub <= distance < r:
                continue
            a = math.atan2(v, u)
            ray = round(a / sector) * sector
            half = 0.51 * (abs(math.cos(ray)) + abs(math.sin(ray)))
            if distance * abs(math.sin(a - ray)) < half:
                yield x, y, 0
            elif petal >= 2.0:
                angle = (math.floor(a / sector) + 0.5) * sector
                cx = r * 0.825 * math.cos(angle)
                cy = r * 0.825 * math.sin(angle)
                if rim(u - cx, v - cy, petal):
                    yield x, y, 0
