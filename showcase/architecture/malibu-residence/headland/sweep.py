"""Closed cubic contours and inward offsets for a cliff residence. +z looks out to sea."""

import math


def spline(start, *segments):
    points = []
    a, b = start
    for (c, d), (e, f), (g, h) in segments:
        n = max(
            16,
            int(
                6 * (math.hypot(a - c, b - d) + math.hypot(c - e, d - f) + math.hypot(e - g, f - h))
            ),
        )
        for j in range(n):
            t = j / n
            s = 1 - t
            points.append(
                (
                    a * s**3 + 3 * c * t * s**2 + 3 * e * t * t * s + g * t**3,
                    b * s**3 + 3 * d * t * s**2 + 3 * f * t * t * s + h * t**3,
                )
            )
        a, b = g, h
    assert (a, b) == start
    rows = {}
    for (a, b), (c, d) in zip(points, points[1:] + points[:1]):
        for z in range(math.ceil(min(b, d)), math.ceil(max(b, d))):
            rows.setdefault(z, []).append(a + (c - a) * (z - b) / (d - b))
    filled = set()
    for z, cut in rows.items():
        cut.sort()
        assert len(cut) % 2 == 0
        for a, b in zip(cut[::2], cut[1::2]):
            filled.update((x, z) for x in range(math.ceil(a), math.floor(b) + 1))
    return filled


def oval(a, b, r, s, shear=0):
    return {
        (i, j)
        for i in range(math.floor(a - r), math.ceil(a + r) + 1)
        for j in range(math.floor(b - s - r * abs(shear)), math.ceil(b + s + r * abs(shear)) + 1)
        if ((i - a) / r) ** 2 + ((j - b - shear * (i - a)) / s) ** 2 <= 1
    }


def rect(a, b, c, d):
    return {(x, z) for x in range(a, c + 1) for z in range(b, d + 1)}


def inset(t, steps=1):
    for _ in range(steps):
        t = {
            (x, z)
            for x, z in t
            if (x + 1, z) in t and (x, z + 1) in t and (x - 1, z) in t and (x, z - 1) in t
        }
    return t


def rim(t):
    return t - inset(t)


def outlines():
    # A single upturned shell with a pointed southern lip, broad brow and pinched neck.
    canopy = spline(
        (-12, -11),
        ((-9, -21), (2, -16), (8, -24)),
        ((15, -37), (28, -34), (36, -23)),
        ((42, -14), (47, -1), (55, 1)),
        ((44, 4), (42, 22), (26, 26)),
        ((15, 29), (7, 22), (7, 12)),
        ((7, 3), (1, -1), (-6, -1)),
        ((-10, -1), (-15, -5), (-12, -11)),
    )
    floor = spline(
        (-13, -13),
        ((-9, -22), (1, -17), (8, -26)),
        ((16, -36), (34, -33), (40, -19)),
        ((47, -4), (40, 10), (37, 18)),
        ((31, 25), (20, 29), (12, 23)),
        ((5, 17), (11, 4), (2, 2)),
        ((-8, 0), (-16, -2), (-13, -13)),
    )
    glazing = spline(
        (-8, -9),
        ((-7, -17), (3, -14), (11, -23)),
        ((20, -32), (35, -26), (37, -13)),
        ((41, 0), (34, 18), (23, 20)),
        ((12, 21), (10, 16), (10, 8)),
        ((10, -3), (-9, 0), (-8, -9)),
    )
    # Quiet wing turns away from the social spaces around its own smaller court.
    petal = spline(
        (-38, 4),
        ((-34, -10), (-31, -20), (-20, -21)),
        ((-7, -22), (4, -13), (1, -5)),
        ((-5, 7), (-20, 20), (-32, 16)),
        ((-37, 14), (-39, 10), (-38, 4)),
    )
    suite = spline(
        (-34, 3),
        ((-31, -8), (-29, -16), (-19, -17)),
        ((-9, -18), (-1, -11), (-5, -4)),
        ((-12, 5), (-25, 15), (-31, 12)),
        ((-35, 10), (-35, 6), (-34, 3)),
    )
    # Water court curls around the south-west edge. The western rim has no parapet.
    terrace = spline(
        (22, 18),
        ((27, 8), (34, -8), (47, -5)),
        ((59, -3), (66, 8), (56, 18)),
        ((50, 26), (31, 31), (24, 27)),
        ((21, 25), (20, 22), (22, 18)),
    )
    pool = spline(
        (31, 23),
        ((36, 18), (49, 18), (53, 9)),
        ((56, 2), (62, 5), (58, 14)),
        ((54, 22), (41, 27), (33, 26)),
        ((30, 26), (29, 25), (31, 23)),
    )
    motor = spline(
        (13, -36),
        ((12, -50), (18, -60), (31, -60)),
        ((42, -60), (43, -53), (41, -41)),
        ((39, -29), (35, -22), (25, -22)),
        ((17, -22), (13, -29), (13, -36)),
    )
    drive = spline(
        (23, -49),
        ((23, -58), (32, -61), (32, -72)),
        ((34, -72), (37, -72), (39, -72)),
        ((40, -58), (38, -46), (31, -39)),
        ((28, -39), (22, -41), (23, -49)),
    )
    return dict(
        canopy=canopy,
        floor=floor,
        glazing=glazing,
        petal=petal,
        suite=suite,
        terrace=terrace,
        pool=pool,
        motor=motor,
        drive=drive,
    )
