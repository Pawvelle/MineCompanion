"""Bounded, local-coordinate voxel construction. Vertical axis is Y."""

import math
from collections.abc import Iterable, Iterator
from math import cos, pi, radians, sin, sqrt, tan

from ..world import Cell
from .blueprint import MAX_CELLS

type Blocks = dict[Cell, str]


class Field:
    """A sparse composition target with a hard limit even for thin but oversized shells."""

    def __init__(self) -> None:
        self.blocks: Blocks = {}

    def add(self, cells: Iterable[Cell], material: str) -> None:
        for position in cells:
            if len(self.blocks) >= MAX_CELLS and position not in self.blocks:
                raise ValueError("蓝图超过 250000 格，请缩小复刻比例。")
            self.blocks[position] = material


def box(start: Cell, end: Cell) -> Iterator[Cell]:
    """Inclusive cuboid, useful for decks, walls, pilasters or stairs."""
    x, y, z = start
    right, top, back = end
    for j in range(y, top + 1):
        for i in range(x, right + 1):
            for k in range(z, back + 1):
                yield i, j, k


def beam(start: Cell, end: Cell) -> Iterator[Cell]:
    """Digital segment with axis bridges so a diagonal never floats at a corner."""
    delta = [b - a for a, b in zip(start, end, strict=True)]
    steps = max(map(abs, delta))
    point = list(start)
    yield start
    for i in range(1, steps + 1):
        for axis, change in enumerate(delta):
            value = start[axis] + round(change * i / steps)
            if value != point[axis]:
                point[axis] = value
                yield point[0], point[1], point[2]


def _ellipse_span(y: float, rx: float, ry: float) -> float:
    return rx * sqrt(max(0.0, 1 - (y / ry) ** 2)) if ry > 0 and abs(y) < ry else -1


def ring(
    width: int, depth: int, y: int, thickness: float | None = None, inset: float = 0
) -> Iterator[Cell]:
    """Scanline ellipse or annulus. Even footprints have half-integer centres."""
    cx, cz = (width - 1) / 2, (depth - 1) / 2
    rx, rz = width / 2 - inset, depth / 2 - inset
    for z in range(depth):
        outer = _ellipse_span(z - cz, rx, rz)
        if outer < 0:
            continue
        start = math.ceil(cx - outer)
        end = width - 1 - start
        gap = -1 if thickness is None else _ellipse_span(z - cz, rx - thickness, rz - thickness)
        if gap < 0:
            for x in range(start, end + 1):
                yield x, y, z
        else:
            for x in range(start, math.ceil(cx - gap)):
                yield x, y, z
                yield width - 1 - x, y, z


def _sides(width: int, depth: int, y: int, a: int, b: int) -> Iterator[Cell]:
    for x in range(a, width - a):
        yield x, y, b
        yield x, y, depth - 1 - b
    for z in range(b + 1, depth - b - 1):
        yield a, y, z
        yield width - 1 - a, y, z


def pyramid(width: int, height: int, depth: int) -> Blocks:
    """A closed stepped skin. Fill each exposed ledge through to the next course."""
    out = Field()

    def profile(size: int, layer: int) -> int:
        return round(((size - 1) // 2) * min(layer, height - 1) / (height - 1))

    for y in range(height):
        a, b = profile(width, y), profile(depth, y)
        edge = _sides(width, depth, y, a, b)
        out.add(edge, "cut_sandstone" if y % 11 == 0 else "smooth_sandstone")
        while (a, b) != (profile(width, y + 1), profile(depth, y + 1)):
            a += int(a < profile(width, y + 1))
            b += int(b < profile(depth, y + 1))
            out.add(_sides(width, depth, y, a, b), "smooth_sandstone")
    return out.blocks


def mass(width: int, height: int, depth: int, family: str) -> Blocks:
    """Low-detail reconstruction of an uncatalogued footprint supplied by the player."""
    field = Field()
    if family == "tower":
        for y in range(height):
            is_floor = y % 5 == 0 or y == height - 1
            fill = "quartz_block" if is_floor else "glass"
            field.add(_sides(width, depth, y, 0, 0), fill)
            for x in (0, width - 1):
                for z in (0, depth - 1):
                    field.add([(x, y, z)], "quartz_block")
        field.add(box((0, height - 1, 0), (width - 1, height - 1, depth - 1)), "quartz_block")
    elif family in ("dome", "cylinder"):
        for y in range(height):
            if family == "cylinder":
                field.add(
                    ring(width, depth, y, 1.6 if y != height - 1 else None),
                    "quartz_block" if y % 5 == 0 else "white_concrete",
                )
            else:

                def radius(layer: int) -> float:
                    return sqrt(max(0, 1 - (layer / height) ** 2))

                outer, inner = radius(y), radius(y + 1)
                for z in range(depth):
                    cx = (width - 1) / 2
                    dz = z - (depth - 1) / 2
                    span = _ellipse_span(dz, width * outer / 2, depth * outer / 2)
                    cut = _ellipse_span(dz, width * inner / 2 - 1.5, depth * inner / 2 - 1.5)
                    field.add(
                        (
                            (x, y, z)
                            for x in range(math.ceil(cx - span), math.floor(cx + span) + 1)
                            if abs(x - cx) > cut
                        ),
                        "quartz_block",
                    )
        if family == "dome":
            field.add(
                box(
                    ((width - 1) // 2, height - 1, (depth - 1) // 2),
                    (width // 2, height - 1, depth // 2),
                ),
                "quartz_block",
            )
    else:
        raise ValueError("未知的建筑构件族。")
    return field.blocks


def _mirror(cells: Iterable[Cell], size: int) -> Iterator[Cell]:
    """Four-way reflection in the two vertical symmetry planes."""
    for x, y, z in cells:
        yield x, y, z
        yield size - 1 - x, y, z
        yield x, y, size - 1 - z
        yield size - 1 - x, y, size - 1 - z


def _facades(cells: Iterable[Cell], size: int) -> Iterator[Cell]:
    for x, y, z in _mirror(cells, size):
        yield x, y, z
        yield z, y, x


def lattice(width: int, height: int, floors: tuple[int, ...]) -> Blocks:
    """A tapered square truss assembled from four open trestles and a braced shaft."""
    if height < 24 or len(floors) != 3:
        raise ValueError("格构塔至少需要 24 格高度和三层平台。")
    low, mid, high = floors
    if not 2 <= low < mid < high < height - 1:
        raise ValueError("平台高度超出范围。")
    field = Field()
    centre = (width - 1) // 2
    foot = max(2, round(width / 5))
    # Stations constrain outer and inner corner chords, not individual block coordinates.
    stations = (
        (0, 0.0, 0.20),
        (low, 0.20, 0.34),
        (mid, 0.333, 0.43),
        (round(mid + 0.29 * (high - mid)), 0.399, 0.50),
        (high, 0.457, 0.50),
    )

    def chord(y: int) -> tuple[int, int]:
        for (a, left, right), (b, target_left, target_right) in zip(stations, stations[1:]):
            if a <= y <= b:
                t = (y - a) / (b - a)
                # Blend a linear member with gentle curvature to avoid sharp elbows.
                t += 0.16 * t * (1 - t)
                outer = min(centre, round(width * (left + t * (target_left - left))))
                inner = min(
                    centre, max(outer, round(width * (right + t * (target_right - right))) - 1)
                )
                return outer, inner
        raise ValueError("格构塔截面无有效边界。")

    def rail(a: Cell, b: Cell, material: str = "gray_concrete") -> None:
        field.add(_facades(beam(a, b), width), material)

    shoe = max(1, round(height * 0.012))
    field.add(_mirror(box((0, 0, 0), (foot - 1, shoe - 1, foot - 1)), width), "light_gray_concrete")
    # Four longitudinal load paths per leg plus cross bracing. Above the second
    # station the trestles converge into a single slender open shaft.
    for y in range(shoe, high):
        a, b = chord(y)
        c, d = chord(y + 1)
        rail((a, y, a), (c, y + 1, c), "brown_concrete")
        if y < mid:
            rail((a, y, b), (c, y + 1, d))
            rail((b, y, b), (d, y + 1, d), "brown_concrete")
    for start, end in ((shoe, low), (low, mid), (mid, high)):
        y = start
        while y < end:
            a, b = chord(y)
            if y >= mid:
                b = width - 1 - a
            y2 = min(end, y + max(3, round((b - a) * 0.9)))
            c, d = chord(y2)
            if y >= mid:
                d = width - 1 - c
            rail((a, y, a), (b, y, a))
            rail((a, y, a), (d, y2, c))
            rail((b, y, a), (c, y2, c))
            y = y2

    # The lower arch lies on the sloping outer faces. Short radial struts connect
    # its crown to the first deck without filling the opening below.
    spring = max(1, round(0.30 * low))
    start = chord(spring)[1]
    prior = (start, spring, chord(spring)[0])
    for x in range(start, centre + 1):
        u = (centre - x) / max(1, centre - start)
        arch_y = round(spring + (low * 0.85 - spring) * sqrt(1 - u**2))
        point = (x, arch_y, chord(arch_y)[0])
        rail(prior, point, "brown_concrete")
        if (centre - x) % max(2, width // 16) == 0 or x == centre:
            rail(point, (max(x, chord(low)[0]), low, chord(low)[0]))
        prior = point

    for y, fraction in zip(floors, (0.61, 0.365, 0.145), strict=True):
        a = max(0, min(centre - 1, round((1 - fraction) * width / 2)))
        last = width - a - 1
        field.add(box((a, y, a), (last, y, last)), "iron_block")
        field.add(_sides(width, width, y, a, a), "brown_concrete")
        if y < high and height >= 72:
            field.add(_sides(width, width, y - 1, a, a), "gray_concrete")
            for x in range(a, centre + 1, max(3, width // 10)):
                field.add(_facades([(x, y, a)], width), "sea_lantern")

    for y in range(high + 1, height):
        radius = round(width * 0.035 * max(0, 1 - (y - high) / ((height - high) * 0.58)))
        a = max(0, centre - radius)
        last = width - 1 - a
        material = "sea_lantern" if y == height - 1 else "light_gray_concrete"
        field.add(box((a, y, a), (last, y, last)), material)
    return field.blocks


def _columns(size: int, radius: float, count: int, y: int) -> Iterator[Cell]:
    """An even ring of pilasters offset by half a bay, leaving the axes open."""
    centre = (size - 1) / 2
    for i in range(count // 4):
        angle = (2 * i + 1) * pi / count
        x, z = round(centre - radius * cos(angle)), round(centre - radius * sin(angle))
        yield from _mirror([(x, y, z)], size)


def _terraces(field: Field, width: int, platform: int) -> None:
    """Three stepped terraces with parapets, posts and four stair axes."""
    centre = (width - 1) / 2
    radius = width / 2
    stair_half = max(1, round(width * 0.037))
    for level, diameter in enumerate((91, 80, 68)):
        inset = radius * (1 - diameter / 91)
        base, top = round(platform * level / 3), round(platform * (level + 1) / 3)
        for y in range(base, top - 1):
            field.add(ring(width, width, y, 1.6, inset), "quartz_block")
        # Hollow foundation, with adjoining ledges overlapping at the bearing wall.
        thickness = radius * 0.19 if level < 2 else None
        field.add(ring(width, width, top - 1, thickness, inset), "quartz_block")
        field.add(
            (
                p
                for p in ring(width, width, top, 1.6, inset)
                if min(abs(p[0] - centre), abs(p[2] - centre)) > stair_half
            ),
            "white_concrete",
        )
        if width >= 64:
            field.add(
                (
                    p
                    for p in _columns(width, radius - inset - 1, 40 - level * 4, top + 1)
                    if min(abs(p[0] - centre), abs(p[2] - centre)) > stair_half
                    and (p[0], top, p[2]) in field.blocks
                ),
                "quartz_block",
            )
        # Cut the stair notches through each balcony, preserving the central dais.
        for x in range(math.ceil(centre - stair_half), math.floor(centre) + 1):
            z0 = math.ceil(centre - _ellipse_span(x - centre, radius - inset, radius - inset))
            for step in range(top - base):
                y = base + step
                z = z0 + step
                for point in _facades(box((x, y + 1, z), (x, top, z)), width):
                    field.blocks.pop(point, None)
                field.add(_facades(box((x, base, z), (x, y, z)), width), "quartz_block")


def hall(width: int, height: int, levels: tuple[int, ...]) -> Blocks:
    """Concentric timber colonnades, post-and-lintel bands and three curved roofs."""
    if height < 24 or len(levels) != 4:
        raise ValueError("祈年殿至少需要 24 格高度。")
    platform, low, mid, high = levels
    if not 3 <= platform < low < mid < high < height - 2:
        raise ValueError("殿体尺寸无效。")
    field = Field()
    _terraces(field, width, platform)
    centre, radius = (width - 1) / 2, width / 2
    drum = radius * 32.7 / 91
    # The outer envelope leaves the central nave empty. Apply a timber frame,
    # glazing above the sill and gates on the four principal axes.
    for y in range(platform, low):
        elevation = (y - platform) / (low - platform)
        for x, _, z in ring(width, width, y, 1.55, radius - drum * 0.91):
            edge = min(abs(x - centre), abs(z - centre))
            if edge < max(0.7, drum * 0.13) and elevation < 0.76:
                continue
            color = "red_concrete"
            if 0.24 < elevation < 0.70 and round(edge) % 3:
                color = "glass"
            field.add([(x, y, z)], color)

    # The column heads are bound by a continuous painted ring.
    for count, factor, end, eave in (
        (12, 1.0, low, 1.145),
        (12, 0.68, mid, 0.99),
        (4, 0.32, high, 0.83),
    ):
        for x, _, z in _columns(width, drum * factor, count, platform):
            field.add(box((x, platform, z), (x, end - 1, z)), "red_concrete")
            field.add([(x, end - 2, z)], "gold_block")
        # Radial tie beams span from post heads to the projecting eave,
        # crossing the clerestory so that the roof is physically supported.
        post_heads = _columns(width, drum * factor, count, end - 1)
        eaves = _columns(width, drum * eave - 1, count, end - 1)
        for start, finish in zip(post_heads, eaves, strict=True):
            field.add(_mirror(beam(start, finish), width), "cyan_concrete")
        field.add(ring(width, width, end - 1, 2, radius - drum * factor - 0.7), "cyan_concrete")

    cap = max(high + 1, round(height * 0.91))
    for start, end, outer, inner in (
        (low, mid, drum * 1.145, drum * 0.76),
        (mid, high, drum * 0.99, drum * 0.60),
        (high, cap, drum * 0.83, 0),
    ):
        finish = end if not inner else max(start + 1, end - max(1, round(height * 0.052)))
        # Invert a convex roof profile. Each course overlaps the one above it.
        for y in range(start, finish):
            t, next_t = (y - start) / (finish - start), (y + 1 - start) / (finish - start)
            r = outer - (outer - inner) * t**0.68
            next_r = outer - (outer - inner) * next_t**0.68
            field.add(ring(width, width, y, r - next_r + 1.6, radius - r), "blue_concrete")
            field.add(ring(width, width, y, 0.9, radius - r), "lapis_block")
        if inner:
            for y in range(finish, end):
                field.add(ring(width, width, y, 1.6, radius - inner), "red_concrete")
                if y == end - 1:
                    field.add(ring(width, width, y, 1.6, radius - inner), "cyan_concrete")
        # A gold-trimmed underside under the overhanging eaves.
        field.add(ring(width, width, start - 1, 1.6, radius - outer + 0.5), "cyan_concrete")
        field.add(
            (p for p in _columns(width, outer - 1, 24, start - 1) if p in field.blocks),
            "gold_block",
        )

    for y in range(cap, height):
        t = (y - cap) / (height - cap)
        r = max(1, drum * (0.065 + 0.075 * sin(pi * (1 - t) ** 2)))
        field.add(ring(width, width, y, None, radius - r), "gold_block")
    return field.blocks


def campanile(width: int, height: int, tilt: float) -> Blocks:
    """Shear eight annular levels; reduce the bay count when individual piers merge."""
    if height < 32 or not 0 <= tilt <= 10:
        raise ValueError("斜塔高度至少 32 格，倾斜度上限为 10°。")
    field = Field()
    radius = width / 2
    boundaries = [0, *(round(height * (0.19 + 0.111 * i)) for i in range(7)), height]
    for story, (floor, next_floor) in enumerate(zip(boundaries, boundaries[1:])):
        r = radius * (0.75 if story == 7 else 1)
        bays = max(4, min(28, 4 * int(pi * r / 5)))
        for y in range(floor, next_floor):
            shift = round(y * tan(radians(tilt)))

            def translated(cells: Iterable[Cell]) -> Iterator[Cell]:
                for x, j, z in cells:
                    yield x + shift, j, z

            if y == floor or y == height - 1:
                field.add(translated(ring(width, width, y, None, radius - r)), "quartz_block")
                field.add(translated(ring(width, width, y, 1.0, radius - r)), "light_gray_concrete")
                continue
            # Inner wall is set back to cast shadows through the arcade.
            if story < 7:
                field.add(
                    translated(ring(width, width, y, 1.65, radius - r * 0.68)),
                    "white_concrete",
                )
            if y == next_floor - 1 or (story == 7 and y == height - 2):
                field.add(translated(ring(width, width, y, 1.8, radius - r)), "quartz_block")
            else:
                for x, _, z in _columns(width, r - 0.8, bays, y):
                    # Horizontal bridge across a one-voxel centre shift.
                    prior = round((y - 1) * tan(radians(tilt)))
                    field.add(box((x + prior, y, z), (x + shift, y, z)), "quartz_block")
    return field.blocks
