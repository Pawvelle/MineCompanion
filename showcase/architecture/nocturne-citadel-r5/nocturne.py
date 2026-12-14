"""Nocturne Citadel. Local x points to the viewer's right, +z toward the approach.
Y is the survey elevation. Geometry runs offline. Each local sector is a separate Studio.
"""

import json
import sys
from math import atan2, ceil, cos, hypot, pi, sin, sqrt
from pathlib import Path
from typing import NamedTuple

from kit import Studio, slab, stair

from companion.architect import formats
from companion.architect.blueprint import Blueprint, digest
from companion.architect.geometry import beam
from companion.architect.site import neighbors
from companion.architect.terrain import VOID

D = Path(__file__).resolve().parent
W = "smooth_quartz"
Q = "quartz_block"
S = "smooth_sandstone"
C = "cut_sandstone"
A = "light_gray_concrete"
B = "stone_bricks"
K = "gray_concrete"
N = "black_concrete"
L = "lapis_block"
G = "gold_block"
OAK = "dark_oak_planks"
H = "spruce_planks"
F = "glowstone"
E = "sea_lantern"
ice = "light_blue_stained_glass"
blue = "blue_stained_glass"
wine = "red_stained_glass"
violet = "purple_stained_glass"
aqua = "cyan_stained_glass"
amber = "orange_stained_glass"
ivory = "white_stained_glass"
citrine = "yellow_stained_glass"
rose = "pink_stained_glass"
rail = slab("smooth_quartz")
ink = slab("deepslate_brick")
trim = slab("stone_brick")

TOP = 86


def sector(x, z):
    if z > 42 and abs(x) < 49:
        return "G"
    if abs(x) >= 49:
        return ("W" if x < 0 else "E") + ("1" if z < 0 else "2")
    return "A" if z <= -22 else "B"


sectors = {k: Studio() for k in ["A", "B", "W1", "E1", "W2", "E2", "G"]}
label = "stone"


def part(name):
    global label
    label = name
    for s in sectors.values():
        s.part = name


def put(x, y, z, b):
    sectors[sector(x, z)].put(x, y, z, b)


def get(x, y, z):
    return sectors[sector(x, z)].cells.get((x, y, z), ("", ""))[1]


def box(x, y, z, u, v, w, b):
    for a in range(x, u + 1):
        for c in range(z, w + 1):
            for h in range(y, v + 1):
                put(a, h, c, b)


def post(x, z, y, Y, b):
    for i in range(y, Y + 1):
        put(x, i, z, b)


def line(start, end, b):
    for x, y, z in beam(start, end):
        put(x, y, z, b)


def sig(q):
    return 1 if q >= 0 else -1


def surf(x, z, y, b):
    paving[x, z] = (y, b, label)
    put(x, y, z, b)


def deck(x, z, u, w, y, material):
    for a in range(x, u + 1):
        for c in range(z, w + 1):
            surf(a, c, y, material(a, c) if callable(material) else material)


def fmt(kind, face):
    return stair(face, kind)


def tip(x, y, z, h=6):
    post(x, z, y, y + h - 4, Q)
    put(x, y + h - 3, z, K)
    put(x, y + h - 2, z, G)
    put(x, y + h - 1, z, ink)


def jewel(x, y, z, c=amber):
    put(x, y, z, B)
    put(x, y + 1, z, F)
    put(x, y + 2, z, c)
    put(x, y + 3, z, ink)


def arc(u, r, rise):
    return round(rise * sqrt(max(0, (4 - (1 + abs(u) / r) ** 2) / 3)))


def cusp(u, r, spring, rise):
    return spring + arc(u, r, rise)


def point(x, z, u, y, b, side=False):
    if side:
        put(x, y, z + u, b)
    else:
        put(x + u, y, z, b)


def arch(x, z, y, r, spring, rise, b, side=False, legs=True):
    for sign in (-1, 1):
        prev = y + spring + rise
        for i in range(r + 1):
            a = cusp(i, r, y + spring, rise)
            high = a if i == 0 else max(a, prev - 1)
            for h in range(y if i == r and legs else a, high + 1):
                point(x, z, i * sign, h, b, side)
                if i > 0 and h == high:
                    point(x, z, (i - 1) * sign, h, b, side)
            prev = a


def window(x, z, y, r, spring, rise, side=False, phase=0):
    """Paired trefoil lights set under one outer lancet."""
    for u in range(-r + 1, r):
        k = abs(u)
        h = cusp(u, r, y + spring, rise)
        for j in range(y + 1, h + 1):
            v = j - y
            inner = arc(2 * k - r, r, rise * 0.59) + spring - 1
            rad = hypot(u, v - spring - rise * 0.53)
            m = (blue, ice, violet, wine, ice)[(phase + v // 5 + (k * 3) // r) % 5]
            if v == 1 or k == r - 1:
                m = amber if v % 5 in (0, 1) else aqua
            if (k == 0 and v <= spring) or v == inner or abs(rad - r * 0.36) < 0.65:
                m = S
            if v == spring // 2 and r > 3:
                m = Q
            if v >= spring and rad < r * 0.23:
                m = citrine
            point(x, z, u, j, m, side)
    arch(x, z, y, r, spring, rise, Q, side)


def wheel(x, y, z, r, side=False, petals=12):
    for a in range(-r - 1, r + 2):
        for b in range(-r - 1, r + 2):
            d = hypot(a, b)
            rho = d / r
            t = atan2(b, a)
            q = t * petals / 2
            if d > r + 1:
                continue
            rib = abs(sin(q + 0.48 * sin(rho * pi))) * d * 2 / petals
            petal = hypot((rho - 0.61) * 1.75, rib / r * 1.75)
            m = (aqua, blue, violet, wine, ice, blue)[
                (int((t + pi) * petals / pi) + int(rho * 6)) % 6
            ]
            if rho < 0.18:
                m = citrine if rho < 0.1 else wine
            if 0.20 < rho < 0.28 or 0.81 < rho < 0.86:
                m = amber
            if (
                rib < 0.48
                and 0.25 < rho < 0.87
                or abs(petal - 0.355) * r < 0.68
                or min(abs(rho - 0.24), abs(rho - 0.84)) * r < 0.46
            ):
                m = W
            if d >= r - 1:
                m = S if d >= r else Q
            if d < 0.82:
                m = G
            point(x, z, a, y + b, m, side)
            if m in (S, W, Q, G):
                for s in (-1, 1):
                    point(x + s * side, z + s * (not side), a, y + b, m, side)
            elif d > r * 0.72 and d < r * 0.81 and rib < 1.08:
                point(x - side, z - (not side), a, y + b, F, side)


def portal(x, z, y, r, spring, rise, face, levels=3, side=False):
    for i in range(levels):
        a = x + face * i * side
        c = z + face * i * (not side)
        rr = r + i
        for u in range(-rr, rr + 1):
            for h in range(y + 1, cusp(u, rr, y + spring, rise + i) + 1):
                point(a, c, u, h, None, side)
        arch(a, c, y + 1, rr, spring, rise + i, [C, Q, S, W][i % 4], side)
        for s in (-1, 1):
            for h in [1, 2, spring, spring + 1]:
                point(a, c, s * rr, y + h, Q if h % 2 else A, side)
    for u in (-r + 1, r - 1):
        for h in range(1, spring + 1):
            point(x, z, u, y + h, G if h in (3, 7) else OAK, side)


def octa(r):
    n = round(0.41 * r)
    pts = [(r, n), (n, r), (-n, r), (-r, n), (-r, -n), (-n, -r), (n, -r), (r, -n)]
    result = set()
    for (a, b), (c, d) in zip(pts, pts[1:] + pts[:1]):
        for i, j, k in beam((a, 0, b), (c, 0, d)):
            result.add((i, k))
    return result


def cone(x, z, y, r, h, ornate=False):
    last = r
    for j in range(h):
        t = j / h
        k = max(1, round(r * (1 - t) ** 1.19))
        for a, b in octa(k):
            val = K
            if a == 0 or b == 0:
                val = A if ornate else B
            elif abs(abs(a) - abs(b)) <= 0.5:
                val = B
            elif j in (1, int(h * 0.19), int(h * 0.55)) and k > 2:
                val = L
            if ornate and j % 13 == 1 and k > 2 and not a * b:
                val = G
            put(x + a, y + j, z + b, val)
        if last > k:
            for a in range(-last, last + 1):
                for b in range(-last, last + 1):
                    d = abs(a) + abs(b)
                    if d <= last + round(last * 0.41) and (
                        max(abs(a), abs(b)) >= k - 1 or d >= k + round(0.41 * k) - 1
                    ):
                        put(x + a, y + j - 1, z + b, K)
            for a, b in octa(last):
                put(x + a, y + j - 1, z + b, K if a * b else A)
        if ornate and j % 11 == 4 and k > 3:
            for i, lateral in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
                put(x + i * (k + 1), y + j, z + lateral * (k + 1), ink)
        last = k
    post(x, z, y + h - 3, y + h + 2, K)
    put(x, y + h + 3, z, G)


def turret(x, z, y, r, h, cap, grand=False, belfry=False):
    """Chamfered lantern. Recessed openings under multiple orders and an open crown."""
    sides = octa(r)
    end = y + h
    tiers = max(1, h // (23 if grand else 16))
    for j in range(h + 1):
        floor_num = min(tiers - 1, j * tiers // h)
        v = j - ceil(floor_num * h / tiers)
        hh = ceil((floor_num + 1) * h / tiers) - ceil(floor_num * h / tiers)
        top = floor_num == tiers - 1
        for a, b in sides:
            A1, B1 = sorted([abs(a), abs(b)])
            k = max(1, round(r * 0.32))
            rib = A1 in (round(0.41 * r), round(0.41 * r) + 1) and B1 >= r - 1
            m = Q if rib else S if A1 < B1 else C
            slot = A1 < k and B1 == r
            if slot and 3 <= v <= (hh - 5 + arc(A1, k, 4)):
                if top and (grand or belfry):
                    m = None if A1 > 0 or r < 6 else Q
                else:
                    m = K if v % 8 != 4 else amber
                if v == 4 and not top and A1 == 0:
                    m = F
                if grand and not top and A1 > 0:
                    m = blue if v % 5 else ice
            if v in (0, 1, hh - 2):
                m = A if v == 1 else Q
            put(x + a, y + j, z + b, m)
        if v in (1, hh - 2) or j == h:
            for a, b in octa(r + 1):
                put(x + a, y + j, z + b, C if v == 1 else W)
        if v == 2 and top and (tiers > 1 or r < 8):
            for i in range(-r + 1, r):
                for lateral in range(-r + 1, r):
                    if abs(i) + abs(lateral) <= r + round(0.4 * r):
                        put(x + i, y + j, z + lateral, OAK)
            if belfry:
                post(x, z, y + j + 2, end - 2, OAK)
                for i in range(-2, 3):
                    for lateral in range(-2, 3):
                        if abs(i) + abs(lateral) <= 3:
                            put(x + i, y + j + 5, z + lateral, G if i * lateral == 0 else C)
        if top and v in (6, hh - 6) and r >= 5:
            for i, lateral in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                for a in [-1, 1]:
                    put(
                        x + (r - 2) * i + a * lateral,
                        y + ceil(floor_num * h / tiers) + v,
                        z + (r - 2) * lateral + a * i,
                        F,
                    )
                    put(
                        x + (r - 1) * i + a * lateral,
                        y + ceil(floor_num * h / tiers) + v,
                        z + (r - 1) * lateral + a * i,
                        amber,
                    )
        if v == 4 and not top and r >= 4:
            for s in (-1, 1):
                put(x + (r - 1) * s, y + j, z, F)
                put(x, y + j, z + (r - 1) * s, F)
    for s in (-1, 1):
        for t in (-1, 1):
            a = round(r * 0.41)
            for i, lateral in [(r + 1, a), (a, r + 1)]:
                post(x + s * i, z + t * lateral, y + 1, end, Q if grand else C)
                tip(x + s * i, end + 1, z + t * lateral, 9 if grand else 5)
    cone(x, z, end + 1, r, cap, grand)


def gable(x, z0, z1, y, r, rise, side=False):
    for u in range(-r, r + 1):
        h = y + round((r - abs(u)) * rise / r)
        prev = y + round((r - abs(u) + 1) * rise / r) if u else h + 1
        for v in range(z0, z1 + 1):
            for j in range(h, max(prev, h + 1)):
                b = K
                if u == 0:
                    b = B
                elif abs(u) == r or (v - z0) % 12 == 0:
                    b = B
                elif v in (z0, z1):
                    b = A
                if side:
                    put(v, j, x + u, b)
                else:
                    put(x + u, j, v, b)
            if u == 0:
                a, c = (v, x) if side else (x, v)
                put(a, h + 1, c, G if v % 12 == 0 else ink)
                if v % 12 == 0:
                    tip(a, h + 2, c, 5)
            if v in (z0, z1):
                for j in range(y, h):
                    point(
                        v if side else x, x if side else v, u, j, C if abs(u) % 5 == 0 else S, side
                    )


def fan(x, z, y, r, d, h, extra=False):
    for s in (-1, 1):
        for t in (-1, 1):
            for tx, tz in (
                [(0, 0), (0, t * d), (s * r, 0), (0, t * d // 2), (s * r // 2, 0)]
                if extra
                else [(0, 0), (0, t * d), (s * r, 0)]
            ):
                prev = (x + r * s, y, z + d * t)
                for j in range(1, 15):
                    a = pi * j / 28
                    now = (
                        round(x + tx + (r * s - tx) * cos(a)),
                        round(y + h * sin(a)),
                        round(z + tz + (d * t - tz) * cos(a)),
                    )
                    line(prev, now, S if (tx or tz) else W)
                    prev = now
    put(x, y + h - 1, z, G)
    put(x, y + h - 2, z, F)
    put(x, y + h - 3, z, amber)


def pillar(x, z, y, h, r=1):
    for a, b in [(0, 0), (1, 0), (-1, 0), (0, -1), (0, 1)]:
        post(x + a, z + b, y + 1, y + h, Q if a * b == 0 and b else C)
    for j in (1, 2, 4, h - 2, h):
        for a in range(-r, r + 1):
            for b in range(-r, r + 1):
                if abs(a) + abs(b) <= r + 1:
                    put(x + a, y + j, z + b, A if j == 2 else W)
    if h > 13:
        for a in [-1, 1]:
            put(x + a, y + 5, z, F)
            put(x + 2 * a, y + 5, z, amber)


def tile(a, b):
    return Q if a % 12 == 0 or b % 12 == 0 else S if (a + b) % 2 else C


def aisle_tile(x, z):
    a = abs(x)
    if a <= 3:
        return wine_floor if a < 3 else (G if z % 8 == 0 else C)
    if a in (4, 10, 15, 21):
        return B if a == 10 else Q
    if a == 5 and z % 6 == 0:
        return F
    return tile(x, z)


wine_floor = "red_concrete"
paving = {}


def report():
    print(
        "budget",
        {k: len(s.cells) for k, s in sectors.items()},
        sum(len(s.cells) for s in sectors.values()),
        "paving",
        len(paving),
        flush=True,
    )


def sanctum():
    part("01 • Sanctuary and crossing")
    y = TOP
    deck(-23, -85, 23, 12, y, aisle_tile)
    deck(-44, -49, 44, -27, y, aisle_tile)
    # Faceted ambulatory. Two radii spring from the same east wall.
    for dz in range(0, 24):
        span = round(sqrt(max(0, 23**2 - dz**2)))
        nxt = round(sqrt(max(0, 23**2 - (dz + 1) ** 2)))
        for a in range(-span, span + 1):
            z = -85 - dz
            surf(a, z, y, aisle_tile(a, z))
            if abs(a) >= min(span, nxt + 1) or dz == 23:
                post(a, z, y + 1, y + 27, S)
                if a % 4:
                    post(a, z, y + 6, y + 22, blue if a % 2 else violet)
                else:
                    post(a, z, y + 1, y + 31, Q)
                put(a, y + 25, z, C)
            r = hypot(a, dz)
            if r >= 13:
                put(a, y + 27 + round((23 - r) * 0.95), z, K)
            if 12.8 <= r < 14.1:
                post(a, z, y + 1, y + 58, S)
                if abs(a) % 4:
                    post(a, z, y + 33, y + 52, ice if a % 3 else wine)
                if abs(a) % 4 == 0:
                    post(a, z, y + 27, y + 59, Q)
            if r <= 14:
                put(a, y + 58 + round((14 - r) * 1.38), z, K)
    for i in range(7):
        ang = i * pi / 6
        a = round(22 * cos(ang))
        z = -85 - round(22 * sin(ang))
        turret(a, z, y + 22, 3, 12, 13)
        line((a, y + 25, z), (round(a * 0.56), y + 48, -85 + round((z + 73) * 0.56)), Q)
        x = round(13 * cos(ang))
        b = -85 - round(13 * sin(ang))
        post(x, b, y + 1, y + 53, Q)
        line((x, y + 49, b), (0, y + 58, -85), S)
    part("02 • Vault, clerestory and arcades")
    stations = list(range(-85, 12, 12))  # -85 -61 -49 -37 -25 -13 -1 11
    for s in [-1, 1]:
        for z in range(-85, 13):
            if -49 < z < -27:
                continue
            for i in (13, 23):
                x = s * i
                if i == 23:
                    post(x, z, y + 1, y + 26, S)
                else:
                    post(x, z, y + 26, y + 58, S)
                for k in [2, 3, 23, 25, 26] if i == 23 else [26, 27, 32, 33, 55, 57, 58]:
                    put(x + s, y + k, z, C if k % 2 else Q)
            for i in range(13, 25):
                put(s * i, y + 26 + round((24 - i) * 0.72), z, K)
        for i, z in enumerate(stations):
            if z == -37:
                continue
            pillar(s * 13, z, y, 42, 2)
            if i < len(stations) - 1 and z not in (-49, -37):
                c = z + 6
                window(s * 23, c, y + 4, 5, 9, 8, True, i - 1)
                window(s * 13, c, y + 33, 5, 11, 9, True, i)
                for a in (-3, 0, 3):
                    post(14 * s, c + a, y + 27, y + 31, K)
                for a in range(-6, 7):
                    post(s * 13, c + a, cusp(a, 6, y + 17, 9), y + 26, C)
                arch(13 * s, c, y, 6, 17, 9, Q, True)
                arch(12 * s, c, y, 6, 17, 9, S, True)
                fan(s * 18, c, y + 16, 5, 6, 8)
            for a in (14, 23):
                post(s * a, z, y + 1, y + (58 if a == 14 else 34), C)
                tip(s * a, y + (59 if a == 14 else 35), z, 8)
            if z == 11:
                continue
            # Individual buttress bases are separate from the aisle wall.
            for a in range(26, 32):
                for dz in range(-1, 2):
                    surf(s * a, z + dz, y, Q)
            for level in range(1, 47):
                w = 2 if level < 9 else 1 if level < 32 else 0
                for a in range(29 - w, 30 + w):
                    for dz in range(-1, 2):
                        b = Q if dz == 0 else C if level % 10 not in (0, 1) else A
                        put(s * a, y + level, z + dz, b)
            for h in (9, 23, 32, 40):
                box(s * 29 - 2, y + h, z - 2, s * 29 + 2, y + h, z + 2, S)
            turret(29 * s, z, y + 40, 2, 6, 10)
            for level, rise in [(26, 17), (38, 15)]:
                for d in range(16):
                    x = (29 - d) * s
                    lo = level - 5 + round((rise + 3) * sqrt(1 - (1 - d / 15) ** 2))
                    hi = level + 5 + round((rise - 4) * d / 15)
                    if d % 4 == 0:
                        post(x, z, y + lo, y + hi, Q)
                    for u in [lo, lo + 1, hi, hi + 1]:
                        put(x, y + u, z, Q if u in (lo, hi + 1) else C)
                for d in range(15):
                    x = (29 - d) * s
                    lo = level - 5 + round((rise + 3) * sqrt(1 - (1 - d / 15) ** 2))
                    v = level - 5 + round((rise + 3) * sqrt(1 - (1 - (d + 1) / 15) ** 2))
                    post(x, z, y + lo, y + v, C)
            if z not in (-49, -25):
                for a in range(-2, 3):
                    h = 34 - abs(a)
                    post(s * 23, z + a, y + 25, y + h, C)
                    put(s * 23, y + h + 1, z + a, Q)
        for z in [-49, -27]:
            for x in range(13, 45):
                post(x * s, z, y + 1, y + 50, S)
                for h in (2, 3, 25, 28, 48, 50):
                    put(x * s, y + h, z + sig(z + 38), Q)
            for x in (19, 31, 41):
                window(x * s, z, y + 5, 4, 11, 7, False, x // 5)
                window(x * s, z, y + 28, 4, 10, 8, False, x // 5 + 1)
            for x in (13, 25, 37, 44):
                pillar(s * x, z, y, 50)
                tip(s * x, y + 51, z, 12)
        box(s * 44, y + 1, -49, s * 44, y + 50, -27, S)
        wheel(s * 44, y + 32, -38, 10, True, 10)
        portal(s * 44, -38, y, 5, 8, 8, s, 2, True)
        for u in (-9, 9):
            turret(s * 44, -38 + u, y + 35, 3, 23, 19)
        for h in (18, 45, 49):
            for a in range(-11, 12):
                put(45 * s, y + h, -38 + a, Q)
        for x in (20, 32):
            fan(s * x, -38, y + 32, 6, 11, 16, True)
    for z in (-79, -67, -55, -19, -7, 5):
        fan(0, z, y + 40, 13, 6, 16, True)
        for a in (-1, 1):
            for c in range(-6, 7):
                for j in range(2):
                    put(a * 12, y + 28 + j, z + c, A if j == 0 else trim)
            for i in (-4, 0, 4):
                put(a * 12, y + 29, z + i, F)
        if z in (-19, 5, -55):
            chandelier(0, z, y + 54, 16, 4)
    gable(0, -85, 12, y + 58, 15, 20)
    gable(-38, -44, 44, y + 50, 13, 17, True)
    # Clear roof crossings and let the octagonal lantern receive the four vaults.
    for x in range(-15, 16):
        for i in range(-15, 16):
            if max(abs(x), abs(i)) < 14 and abs(x) + abs(i) <= 18:
                post(x, -38 + i, y + 40, y + 80, None)
    part("03 • Crown of the meridian")
    for s in [-1, 1]:
        for t in [-1, 1]:
            x = s * 12
            z = -38 + t * 11
            pillar(x, z, y, 67, 2)
            turret(x, z, y + 52, 4, 35, 33, True)
        arch(0, -38 + 11 * s, y, 12, 38, 18, Q)
        arch(12 * s, -38, y, 11, 38, 18, Q, True)
    for level in range(54, 80):
        for a, b in octa(15):
            if level < 59 and (abs(a) < 11 or abs(b) < 10):
                continue
            put(a, y + level, -38 + b, C if level % 5 == 0 else S)
    turret(0, -38, y + 73, 14, 52, 98, True)
    for s in (-1, 1):
        for a in (-5, 5):
            for x, z in [(s * 14, -38 + a), (a, -38 + 14 * s)]:
                turret(x, z, y + 110, 2, 20, 23)
    for j in range(13):
        for a, c in octa(13 - j):
            put(a, y + 112 + j, c - 38, A if j % 4 else W)
    chandelier(0, -38, y + 109, 55, 7)
    part("04 • Antiphon façade")
    for a in range(-23, 24):
        u = abs(a)
        post(a, 12, y + 1, y + max(58, 78 - int(u * 1.34)), S)
        if u <= 15:
            for j in range(2):
                put(a, y + 78 - round(u * 1.33) - j, 13, Q)
        if u in (15, 16, 22):
            post(a, 13, y + 1, y + 64, C)
    for s in (-1, 1):
        turret(s * 23, 6, y, 7, 67, 43, True, True)
        for i in range(16, 31):
            for j in range(-2, 15):
                if abs(i - 23) + abs(j - 6) <= 10:
                    surf(s * i, j, y, tile(i, j))
        for a in (-4, 4):
            turret(s * 23 + a, 13, y + 39, 2, 28, 16)
        post(s * 16, 14, y + 1, y + 65, Q)
        tip(s * 16, y + 66, 14, 15)
        for j in (6, 22, 49):
            for u in range(17, 32):
                put(s * u, y + j, 14, Q)
        window(s * 23, 14, y + 12, 4, 11, 7, False, 2)
        for j in range(6):
            for c in (-1, 1):
                put(s * 16 + c, y + 10 + j * 8, 15, F)
                put(s * 16 + c, y + 10 + j * 8, 16, amber)
    wheel(0, y + 42, 12, 14)
    for i in range(-14, 15):
        for h in (24, 26, 58):
            put(i, y + h, 13, Q)
    for i in range(-12, 13, 4):
        arch(i, 14, y + 21, 2, 2, 3, C)
        put(i, y + 23, 13, K)
        put(i, y + 22, 13, G)
    for i in (-12, 12):
        window(i, 12, y + 3, 3, 10, 5, False, 1)
    for i in (-6, 0, 6):
        window(i, 12, y + 59, 2, 5 if i else 9, 4, False, 2)
    portal(0, 12, y, 6, 10, 9, 1, 4)
    for i in range(-9, 10):
        put(i, y + 24 - abs(i), 16, W)
        put(i, y + 25 - abs(i), 16, C)
    tip(0, y + 25, 16, 6)
    for i in (-10, 10):
        for j in (14, 16):
            post(i, j, y + 1, y + 22, Q)
            tip(i, y + 22, j, 10)
            put(i, y + 6, j + 1, F)
            put(i, y + 6, j + 2, amber)
    # Altar, dark choir stalls, inset floor constellation.
    part("05 • Choir and high altar")
    for x in range(-10, 11):
        for z in range(-48, -27):
            r = hypot(x, z + 38)
            b = (
                Q
                if abs(r - 9) < 0.6 or abs(r - 5) < 0.5
                else L
                if r < 0.9 or abs(r - 7) < 0.4
                else G
                if abs(x) == abs(z + 38) and int(r) == 4
                else B
                if max(abs(x), abs(z + 38)) < 9 and (x == 0 or z == -38)
                else S
            )
            put(x, y, z, b)
    for s in (-1, 1):
        for z in list(range(-21, 6, 3)) + list(range(-77, -51, 3)):
            for a in range(5, 11):
                put(s * a, y + 1, z, stair("south", "dark_oak"))
                put(s * a, y + 1, z - 1, slab("spruce"))
            for a in (5, 10):
                put(a * s, y + 2, z, OAK)
                put(a * s, y + 3, z, slab("dark_oak"))
        for z in (-82, -74, -62, -47, -29, -10, 6):
            jewel(s * 4, y + 1, z)
    for k in range(3):
        for x in range(-9 + k, 10 - k):
            for z in range(-93, -79 - k):
                put(x, y + k + 1, z, stair("north", "smooth_quartz") if z == -80 - k else Q)
    box(-4, y + 4, -89, 4, y + 5, -87, C)
    box(-5, y + 6, -89, 5, y + 6, -87, W)
    for a in range(-8, 9, 2):
        top = y + 21 - abs(a)
        post(a, -94, y + 1, top, OAK)
        post(a, -93, y + 7, top - 1, G if a == 0 else Q)
        tip(a, top, -94, 9)
        put(a, y + 9, -92, F)
        put(a, y + 9, -91, amber)
    wheel(0, y + 33, -97, 7, False, 8)
    post(0, -93, y + 16, y + 29, G)
    for i in range(-4, 5):
        put(i, y + 23, -93, G)


def chandelier(x, z, y, drop, r):
    post(x, z, y - drop, y, K)
    for a, b in octa(r):
        put(x + a, y - drop, z + b, OAK)
        if min(abs(a), abs(b)) < 1:
            line((x, y - drop + r, z), (x + a, y - drop, z + b), B)
            put(x + a, y - drop + 1, z + b, F)
            put(x + a, y - drop + 2, z + b, citrine)
    post(x, z, y - drop - 3, y - drop, G)
    put(x, y - drop - 4, z, F)
    put(x, y - drop - 5, z, amber)


def longhall(x, c0, count, r, y, h, kind):
    z1 = c0 + count * 12
    deck(x - r, c0, x + r, z1, y, lambda a, b: tile(a - x, b - c0))
    for z in range(c0, z1 + 1):
        for s in (-1, 1):
            a = x + s * r
            post(a, z, y + 1, y + h, S)
            for j in (1, 2, 5, h - 4, h - 1, h):
                put(a + s, y + j, z, C if j in (2, 5) else Q)
    for z in (c0, z1):
        box(x - r, y + 1, z, x + r, y + h, z, S)
    gable(x, c0, z1, y + h, r + 2, r + 4)
    for i in range(count + 1):
        z = c0 + 12 * i
        for s in (-1, 1):
            a = x + s * r
            pillar(a, z, y, h, 2)
            pillar(a - 5 * s, z, y, h - 10, 1)
            if i < count:
                window(a, z + 6, y + 6, 5, h - 21, 10, True, i + kind)
                arch(a - 5 * s, z + 6, y, 6, h - 21, 11, W, True)
                for u in range(-4, 5):
                    put(a - s, y + 4, z + 6 + u, C)
                put(a - s, y + 5, z + 6, F)
                put(a - 2 * s, y + 5, z + 6, amber)
                if kind == 1:
                    for w in (-3, 3):
                        for b in range(2, 13):
                            m = (
                                OAK
                                if b % 4 == 1
                                else [L, OAK, H, "red_concrete", "cyan_concrete"][(b + w + i) % 5]
                            )
                            for t in range(-1, 2):
                                put(
                                    a - 2 * s,
                                    y + b,
                                    z + 6 + w + t,
                                    m if b % 4 == 1 or t == 0 else H,
                                )
                    for j in range(-1, 2):
                        put(a - 4 * s, y + 1, z + 6 + j, slab("dark_oak"))
            for j in range(1, h + 4):
                b = a + s * (3 if j < 13 else 2)
                post(b, z, y + j, y + j, C if j % 8 else Q)
                if j < 13:
                    put(a + 2 * s, y + j, z, S)
            tip(a + 2 * s, y + h + 4, z, 10 if i % 2 == 0 else 7)
        if i < count:
            fan(x, z + 6, y + h - 12, r - 5, 6, 11, True)
            if i % 2 == 0:
                chandelier(x, z + 6, y + h - 1, 11, 3)
    for s, z in [(-1, c0), (1, z1)]:
        for u in range(-r, r + 1):
            for j in (4, h - 2, h):
                point(x, z + s, u, y + j, Q)
            level = y + h + round((r + 2 - abs(u)) * (r + 4) / (r + 2))
            point(x, z + s, u, level, Q)
        wheel(x, y + h - 8, z, min(r - 4, 9), False, 8 if kind else 12)
        for t in (-1, 1):
            window(x + (r - 5) * t, z, y + 3, 3, 10, 6, False, 1)
            turret(x + r * t, z, y, 4, h + 7, 19, False, True)
        arch(x, z + s, y + h - 1, 5, 3, 7, Q)
        window(x, z, y + h + 1, 3, 3, 5)
    portal(x, z1, y, 5, 9, 8, 1, 3)
    for s in (-1, 1):
        for z in range(c0 + 6, z1 - 5):
            put(x + s * 4, y, z, G if z % 9 == 0 else B)
            if kind == 0:
                put(x + s * 6, y + 1, z, stair("east" if s > 0 else "west", "dark_oak"))
        if kind == 1:
            for z in (c0 + 9, c0 + 20):
                a = x + 4 * s
                box(a - 1, y + 2, z - 3, a + 1, y + 2, z + 3, OAK)
                for dz in (-3, 0, 3):
                    post(a, z + dz, y + 1, y + 1, H)
                    put(a + 2 * s, y + 1, z + dz, stair("east" if s > 0 else "west", "spruce"))
                put(a, y + 3, z, F)
                put(a, y + 4, z, amber)


def throne():
    part("06 • Palace of the Hours")
    x = 76
    y = 79
    longhall(x, -80, 6, 18, y, 41, 0)
    portal(58, -38, y, 5, 8, 8, -1, 2, True)
    for z in range(-64, -7):
        for a in range(-2, 3):
            put(x + a, y, z, "red_concrete" if abs(a) < 2 else C)
    for step in range(5):
        for a in range(-11 + step, 12 - step):
            for z in range(-79, -61 - step):
                put(
                    x + a,
                    y + step + 1,
                    z,
                    stair("north", "smooth_quartz")
                    if z == -62 - step
                    else Q
                    if abs(a) > 2
                    else wine_floor,
                )
    box(x - 3, y + 6, -75, x + 3, y + 7, -71, OAK)
    for a in range(-4, 5):
        h = 17 - abs(a)
        post(x + a, -75, y + 6, y + h, G if abs(a) in (4, 2) else L)
        put(x + a, y + h + 1, -75, G)
        if a % 2 == 0:
            tip(x + a, y + h + 2, -75, 6)
    for s in (-1, 1):
        box(x + 3 * s - 1, y + 7, -74, x + 3 * s + 1, y + 9, -71, OAK)
        put(x + s * 3, y + 10, -71, G)
        for z in range(-65, -8, 9):
            jewel(x + s * 5, y + 1, z)
    part("07 • Astronomers' belfry")
    for X, Z, r, h, spire in [(96, -64, 8, 79, 43), (98, -21, 6, 52, 32), (53, -72, 5, 49, 26)]:
        for a in range(-r, r + 1):
            for b in range(-r, r + 1):
                if abs(a) + abs(b) <= r + round(0.42 * r):
                    surf(X + a, Z + b, y, tile(a, b))
        turret(X, Z, y, r, h, spire, True, True)
        if r == 8:
            for s in (-1, 1):
                wheel(X, y + 55, Z + s * r, 5, False, 8)
    for i in range(7):
        for a in range(-11, 12):
            b = 9 + i * 2
            if abs(a) <= b:
                surf(x + a, -7 + i, y, Q if abs(a) == b else S)


def library():
    part("08 • Reliquary and archive")
    longhall(-79, -91, 3, 15, 74, 34, 1)
    for X, Z, r, h, spire in [(-99, -77, 6, 49, 35), (-59, -82, 6, 57, 35)]:
        for a in range(-r, r + 1):
            for b in range(-r, r + 1):
                if abs(a) + abs(b) <= r + round(0.42 * r):
                    surf(X + a, Z + b, 74, C)
        turret(X, Z, 74, r, h, spire, True, True)
    part("09 • The long stair and choir bridges")
    for s in (-1, 1):
        end = 79 if s < 0 else 58
        for i in range(45, end + (5 if s < 0 else 0)):
            height = 86 if s < 0 else max(79, 86 - max(0, i - 50))
            for b in range(-4, 5):
                m = (
                    stair("west", "smooth_quartz")
                    if s > 0 and 50 <= i <= 56
                    else Q
                    if abs(b) in (2, 4)
                    else C
                )
                surf(s * i, b - 38, height, m)
                if abs(b) == 4:
                    put(s * i, height + 1, b - 38, Q)
                    put(s * i, height + 2, b - 38, rail)
                    if (i - 45) % 6 == 0:
                        post(s * i, b - 38, height + 1, 96, C)
                        put(s * i, 90, b - 38, F)
                if i < end - 2:
                    j = 97 + 4 - abs(b)
                    put(s * i, j, b - 38, K)
                    put(s * i, j - 1, b - 38, K)
                    if abs(b) == 4:
                        put(s * i, j - 1, b - 38, Q)
        for i in range(48, end - 2, 6):
            for side in (-1, 1):
                arch(s * i, -38 + 4 * side, 88, 3, 4, 4, Q, False)
        if s < 0:
            for i in (49, 61, 73):
                arch(-i, -38, 87, 4, 6, 4, Q, True)
    for i in range(12):
        for u in range(-5, 6):
            a = -79 + u
            surf(a, -43 - i, 86 - i, stair("south", "smooth_quartz") if abs(u) < 5 else C)
            if abs(u) == 5:
                put(a, 87 - i, -43 - i, Q)
    for u in range(-4, 5):
        surf(-79 + u, -55, 74, Q)
    # The west gallery steps around a natural pool.
    for z in range(-33, 20):
        h = max(78, 86 - max(0, z + 30))
        for a in range(-4, 5):
            x = -79 + a
            surf(
                x,
                z,
                h,
                stair("north", "smooth_sandstone") if -30 <= z < -22 else Q if abs(a) == 4 else S,
            )
            if abs(a) == 4:
                put(x, h + 1, z, rail)
                if (z + 33) % 6 == 0:
                    post(x, z, h + 1, h + 5, C)
                    put(x, h + 5, z, F)
                    put(x, h + 6, z, ink)
    for z in (-23, -12, -1, 10):
        for a in (-1, 1):
            post(-79 + 4 * a, z, 79, 91, Q)
            tip(-79 + 4 * a, 91, z, 6)
            if z < 10:
                for v in range(1, 11):
                    put(-79 + 4 * a, 90, z + v, C)
                    put(-79 + 4 * a, 91, z + v, rail)
                arch(-79 + 4 * a, z + 5, 78, 5, 5, 7, C, True)
        arch(-79, z, 78, 4, 8, 5, S)
    # Reading pavilion guarding the spring.
    x = -78
    z = 13
    r = 10
    y = 78
    for a in range(-r, r + 1):
        for b in range(-r, r + 1):
            if abs(a) + abs(b) <= r + round(0.42 * r):
                surf(x + a, z + b, y, tile(a, b))
    turret(x, z, y, r, 28, 33, True)
    for s in (-1, 1):
        portal(x, z + 10 * s, y, 4, 6, 6, s, 2)
        window(x + 10 * s, z, y + 3, 4, 8, 6, True, 2)
        for a in (-6, 6):
            post(x + a, z, y + 1, y + 6, OAK)
            put(x + a, y + 6, z, F)
    chandelier(x, z, 107, 10, 4)


def pavement():
    part("10 • Divided processional stair")
    # Stair heights, starting at the sanctuary landing.
    for z in range(13, 42):
        t = z - 13
        h = 86 - min(5, max(0, t - 3)) - min(5, max(0, t - 11)) - min(3, max(0, t - 19))
        stair_run = 3 <= t < 8 or 11 <= t < 16 or 19 <= t < 22
        w = 14 + min(8, t // 3)
        for x in range(-w, w + 1):
            a = abs(x)
            b = Q if a in (w, w - 2, 6) else C if a == 7 or z % 6 == 0 else S
            if stair_run:
                b = stair("north", "smooth_quartz" if a in (6, w - 2) else "smooth_sandstone")
            surf(x, z, h, b)
            if a >= w - 1 and t <= 23:
                put(x, h + 1, z, C)
                put(x, h + 2, z, rail)
                if t in (2, 8, 16, 22):
                    pillar(x, z, h, 4, 1)
                    jewel(x, h + 4, z)
    # Terrace rings finish against the sloping shoulders instead of a square platform.
    for s in (-1, 1):
        for z in range(13, 36):
            for a in range(14, 37):
                x = s * a
                if (x, z) in paving or (a - 19) * 0.72 + z > 40:
                    continue
                if (a - 24) ** 2 + (z - 8) ** 2 < 54:
                    continue
                g = site[x, z]
                h = max(73, 86 - ((z - 12) // 4) * 3 - max(0, (a - 30) // 2))
                if g.status not in ("ground", "cover") or g.y >= h:
                    continue
                surf(x, z, h, Q if z % 4 == 0 or a % 6 == 0 else C if (z + a) % 3 else S)
                if z % 4 == 3 and a in (23, 27, 31):
                    jewel(x, h + 1, z)
    part("11 • The eight-point court")
    # Interlocking octagonal paths, sky dial, two stepped light basins and clipped lawns.
    for x in range(-49, 50):
        for z in range(31, 76):
            if (x, z) in paving:
                continue
            a, b = abs(x), abs(z - 53)
            r = hypot(x, z - 53)
            theta = atan2(z - 53, x)
            band = abs(r - (9 + 5 * cos(4 * theta) ** 2))
            if (
                a <= 16
                and b <= 19
                or b <= 5
                or 17 <= max(a, b) <= 21
                or a <= 11
                or 20 <= a <= 42
                and b <= 17
                or a <= 39
                and z >= 68
            ):
                if site[x, z].y >= 73:
                    continue
                mat = S if (a + b) % 2 else C
                if r < 17:
                    mat = (
                        Q
                        if band < 0.92 or abs(r - 16) < 0.62
                        else L
                        if r < 4 or band < 2
                        else B
                        if r < 13 and abs(sin(theta * 8)) * r < 1.6
                        else S
                    )
                    if abs(r - 6.5) < 0.6:
                        mat = G if a * b == 0 else C
                elif a in (18, 21, 28, 39) or b in (5, 15, 18) or (a + b) % 14 == 0:
                    mat = Q
                surf(x, z, 73, mat)
    for s in (-1, 1):
        cx = s * 30
        for i in range(-9, 10):
            for j in range(-11, 12):
                x = cx + i
                z = 53 + j
                if abs(i) + abs(j) > 14:
                    continue
                if (x, z) not in paving:
                    continue
                if abs(i) + abs(j) == 14 or abs(i) == 9 or abs(j) == 11:
                    put(x, 74, z, rail)
                else:
                    surf(x, z, 73, E if (i + j) % 6 == 0 else L)
                    put(x, 74, z, aqua if abs(i) + abs(j) > 4 else ice)
        for i in (-8, 8):
            for j in (-10, 10):
                jewel(cx + i, 74, 53 + j)
        for i in (-3, 3):
            pillar(cx + i, 53, 74, 5)
            tip(cx + i, 80, 53, 7)
        arch(cx, 53, 74, 3, 3, 6, Q)
        put(cx, 80, 53, G)
        put(cx, 81, 53, F)
        for x in (17, 43):
            for z in (36, 45, 61, 70):
                if (x * s, z) in paving:
                    jewel(x * s, 74, z)
    for s in (-1, 1):
        for z in (36, 70):
            for a in range(15, 40):
                if (a * s, z) in paving and a % 8 not in (0, 1, 2):
                    put(a * s, 74, z, slab("dark_oak"))


def populate():
    sanctum()
    throne()
    library()
    pavement()


def cloister(x, z, end, h, side=False, r=4, roof=True):
    """Span length in multiples of eight. Leave the centre open to walking."""

    def at(i, u):
        return (x + u, i) if side else (i, x + u)

    for i in range(z, end + 1):
        for u in range(-r, r + 1):
            a, b = at(i, u)
            if (a, b) not in paving:
                surf(a, b, h, Q if abs(u) == r - 1 else C if i % 8 in (0, 1) else S)
            if roof:
                put(a, h + 16 - abs(u), b, K if u else B)
                put(a, h + 15 - abs(u), b, K)
                if u == 0:
                    put(a, h + 17, b, ink)
            if abs(u) == r:
                put(a, h + 10, b, Q)
                put(a, h + 11, b, C)
                put(a, h + 12, b, rail)
                if abs(i - z) % 8 == 0:
                    post(a, b, h + 1, h + 12, S)
                    for j in (2, 8, 11):
                        put(a, h + j, b, Q)
                    if (i - z) % 16 == 0:
                        tip(a, h + 12, b, 7)
                    put(a, h + 5, b, F)
                    put(a, h + 6, b, amber)
                if (i - z) % 8 == 4:
                    if side:
                        arch(a, b, h, 4, 5, 5, S, True)
                    else:
                        arch(a, b, h, 4, 5, 5, S)
            if u == 0 and abs(i - z) % 8 == 0:
                arch(a, b, h, r, 8, 6, Q, not side)
                if i % 16 == z % 16:
                    put(a, h + 11, b, F)
                    put(a, h + 10, b, amber)


def foregate():
    part("12 • Gate of nightfall")
    # Lower platform. Leave both existing trees outside of the processional path.
    deck(-19, 74, 19, 91, 73, tile)
    for s in (-1, 1):
        for z in range(74, 90):
            for a in range(9, 24):
                if abs(a - 16) + abs(z - 82) <= 10 and (a * s, z) not in paving:
                    surf(a * s, z, 73, C)
        turret(16 * s, 82, 73, 7, 37, 26, True, True)
        for a in (13, 19):
            turret(a * s, 88, 98, 2, 13, 11)
        window(s * 16, 89, 79, 3, 7, 5, False, 3)
        for z in [77, 85]:
            pillar(9 * s, z, 73, 27, 2)
        for a in (8, 11):
            tip(a * s, 99, 87, 11)
    for z in range(77, 87):
        for u in range(-10, 11):
            h = round(1.24 * (10 - abs(u)))
            put(u, 99 + h, z, K if z not in (77, 86) else Q)
            for j in range(94, 99 + h):
                if z in (77, 86) or j == 94:
                    put(u, j, z, S)
        if z in (77, 79, 84, 86):
            arch(0, z, 73, 9, 10, 11, Q)
            arch(0, z, 73, 10, 11, 11, C)
    for z in (77, 86):
        wheel(0, 100, z, 4, False, 8)
        for u in (-6, 6):
            window(u, z, 94, 2, 3, 3)
    for z in (78, 83):
        chandelier(0, z, 94, 3, 2)
    tip(0, 111, 86, 7)
    for s in (-1, 1):
        for a in range(19, 73):
            v = 81 - round((a - 19) * 0.18)
            if s < 0 and a in range(50, 64):
                v -= 2
            h = 73 if s < 0 or a < 48 else min(76, 73 + (a - 48) // 2)
            for b in range(v - 2, v + 3):
                if (a * s, b) not in paving:
                    surf(a * s, b, h, A)
                if b == v + 2:
                    post(a * s, b, h + 1, h + 8, C if a % 6 == 0 else S)
                    put(a * s, h + 9, b, Q)
                    put(a * s, h + 10, b, rail)
                    if a % 6 == 0:
                        post(a * s, b + 1, h + 1, h + 11, Q)
                        tip(a * s, h + 11, b + 1, 5)
                    elif a % 6 == 3:
                        post(a * s, b, h + 3, h + 6, blue)
                        put(a * s, h + 4, b - 1, F)
                if b == v - 2:
                    put(a * s, h + 1, b, rail)
    part("13 • West and east cloisters")
    # Detached areas are linked by arcades with landings, never by a single filler rectangle.
    cloister(-79, 32, 72, 73, True)
    cloister(76, 0, 72, 79, True)
    cloister(53, -79, -39, 73)
    cloister(53, 43, 75, 79)
    for s in (-1, 1):
        for z in range(48, 59):
            for a in range(36, 47):
                if s < 0 and (-a, z) in paving:
                    continue
                h = 73 if s < 0 else 73 + min(6, max(0, a - 36))
                surf(
                    a * s,
                    z,
                    h,
                    stair("east", "smooth_quartz")
                    if s > 0 and 37 <= a <= 42
                    else Q
                    if z in (48, 58)
                    else S,
                )
        for b in range(76, 84):
            for z in range(22, 33):
                h = 78 - min(5, max(0, z - 25))
                surf(-b, z, h, stair("north", "smooth_quartz") if 25 <= z < 30 else S)
    # Covered bay on the library pond and a royal gallery serving the eastern stair.
    for s in (-1, 1):
        x = 76 if s > 0 else -79
        h = 79 if s > 0 else 73
        for a in range(x - 11, x + 12):
            for b in range(61, 84):
                if abs(a - x) + abs(b - 72) <= 16 and (a, b) not in paving:
                    surf(a, b, h, tile(a, b))
        turret(x, 72, h, 10, 41 if s < 0 else 38, 35 if s < 0 else 28, True, True)
        portal(x, 62, h, 4, 7, 6, -1, 2)
        for t in (-1, 1):
            window(x + t * 10, 72, h + 4, 4, 10, 8, True, 3)
            window(x, 72 + t * 10, h + 19, 4, 7, 7, False, 2)
        chandelier(x, 72, h + 29, 12, 4)
        for dx in (-5, 5):
            for b in (68, 75):
                jewel(x + dx, h + 1, b)
    part("14 • Court of music")
    # Off-axis oratory with a tall eastern lantern.
    x = 98
    longhall(x, 3, 3, 11, 78, 27, 2)
    for a in range(82, 98):
        for b in range(39, 47):
            surf(a, b, 78, tile(a, b))
    deck(76, 39, 81, 46, 79, Q)
    for z in range(39, 47):
        surf(82, z, 79, stair("west", "smooth_quartz"))
    for s in (-1, 1):
        for z in (12, 18, 25, 30):
            for i in range(2, 7):
                put(x + i * s, 79, z, stair("south", "spruce"))
    box(95, 79, 7, 101, 80, 9, OAK)
    part("15 • Ramparts and chapter garden")
    for s in [-1, 1]:
        # Narrow rear processional paths, with the high ground left visible.
        x = -79 if s < 0 else 76
        for z in range(-99, -85 if s < 0 else -79):
            for a in range(x - 4, x + 5):
                if (a, z) not in paving and site[a, z].y < 80:
                    surf(a, z, 80 if s > 0 else 74, S)
        for i in range(36, 96):
            z = -103 + max(0, (i - 71) // 5)
            for b in range(z, z + 5):
                h = 79 if s > 0 else 74
                if (
                    site[s * i, b].y < h
                    and site[s * i, b].status in ("ground", "cover")
                    and site[s * i, b].y > 64
                ):
                    surf(s * i, b, h, S if b != z else Q)
                    if b == z:
                        put(s * i, h + 1, b, rail)
                        if i % 7 == 0:
                            post(s * i, b, h + 1, h + 4, Q)
                            tip(s * i, h + 5, b)
        for x, z, r, h in (
            [(56, -100, 5, 26), (94, -94, 5, 21)] if s > 0 else [(48, -99, 6, 32), (73, -99, 4, 20)]
        ):
            ground = 79 if s > 0 else 74
            for a in range(-r, r + 1):
                for b in range(-r, r + 1):
                    if abs(a) + abs(b) <= r + round(0.41 * r):
                        surf(x * s + a, z + b, ground, Q)
            turret(x * s, z, ground, r, h, 17, False, True)


class Bank(NamedTuple):
    y: int
    status: str
    below: str


def build() -> None:
    global site
    site = {}
    index = 0
    for count, value in json.loads((D / "relief.json").read_text()):
        bank = Bank(
            TOP + value // 4, "excluded" if value & 2 else "ground", "air" if value & 1 else "solid"
        )
        for _ in range(count):
            site[index % 321 - 160, index // 321 - 160] = bank
            index += 1
    if index != 321 * 321:
        raise ValueError("Incomplete relief")
    populate()
    foregate()


def springline(x: int) -> int:
    # Keep every piece of the deck within four face neighbours of solid ground
    # in its own sector, even when the adjoining transept does not exist yet.
    for left, right in ((-72, -64), (-64, -56), (-56, -49)):
        if left < x < right:
            t = abs(2 * x - left - right) / (right - left)
            return round(77 + 6 * (1 - t) ** 0.55)
    return 0


def foundations():
    part("16 • North apron, carved sill and bank")
    for y in [127, 130, 132]:
        put(-32, y, 1, None)
        put(-31, y, 1, Q)
    for z in (-42, -34):
        for x in range(-82, -75):
            for y in range(87, 94):
                put(x, y, z, None)
    part("17 • Plinth, stepped strings and crypt windows")
    rim = {}
    # An enclosed ribbed undercroft carries the cap. Keep stepped edges solid.
    ribs = set()
    for p, (y, _, _) in paving.items():
        x, z = p
        if site[p].below in VOID or site[p].y < 62:
            continue
        if (
            x % 6 == 0
            or z % 6 == 0
            or y - site[p].y <= 3
            or (x < -115 and -85 < z < -65)
            or any(
                q not in paving
                or site[q].below in VOID
                or paving[q][0] != y
                or sector(*q) != sector(x, z)
                for q in neighbors(x, z)
            )
        ):
            ribs.add(p)
    for (x, z), (y, _, _) in paving.items():
        floor = site[x, z].y
        if site[x, z].below in VOID or site[x, z].y < 62:
            floor = y - 2
        edge = any(k not in paving for k in neighbors(x, z))
        span = -72 <= x <= -47 and -42 <= z <= -34
        if span:
            floor = max(floor, springline(x))
        if not span and (x, z) not in ribs:
            floor = max(floor, y - 2)
        for h in range(floor + 1, y):
            if get(x, h, z):
                continue
            b = B if h < y - 2 else C
            if edge:
                b = S if h % 4 else C
                if h == y - 1:
                    b = Q
                if h == floor + 1:
                    b = C if not span else Q
                if not span and y - site[x, z].y >= 7:
                    if (x + z) % 6 == 3 and y - 5 <= h <= y - 3:
                        b = blue if h != y - 4 else F
                    if (x + z) % 6 == 3 and h == y - 2:
                        b = Q
            put(x, h, z, b)
        if not edge or span:
            continue
        for u, v in neighbors(x, z):
            if (u, v) in paving:
                continue
            height = y - 2 if (x + z) % 6 in (0, 1) else min(y - 2, site[x, z].y + 2)
            if height < site[u, v].y + 1:
                continue
            n = 2 if height - site[u, v].y > 4 else 1
            for i in range(n):
                a = u + i * (u - x)
                c = v + i * (v - z)
                q = site[a, c]
                if (
                    (a, c) in paving
                    or q.status not in ("ground", "cover")
                    or q.below in VOID
                    or q.y < 62
                ):
                    break
                rim[a, c] = max(rim.get((a, c), 0), height - 3 * i)
    for (x, z), top in rim.items():
        for h in range(site[x, z].y + 1, top + 1):
            if not get(x, h, z):
                put(x, h, z, Q if h == top else C if h % 3 == 0 else S)
    part("18 • Opened arch, keystones")
    for x in range(-72, -46):
        for z in [-42, -34]:
            q = site[x, z]
            h = springline(x)
            if q.y < h and not get(x, h, z):
                put(x, h, z, Q)


def full():
    build()
    refine()
    chevet()
    part("23 • Upper court landings and short flights")
    # Guard the side of the pools. Approach the west stair level with their outer edges.
    for z in range(49, 58):
        for x in range(43, 50):
            if paving[x, z][0] == 73:
                put(x, 73, z, None)
            surf(x, z, 79, S if z not in (49, 57) else C)
    for z in range(48, 59):
        for x in range(37, 43):
            surf(x, z, 73 + x - 36, stair("east", "smooth_quartz"))
            for h in range(1, 6):
                put(x, 73 + x - 36 + h, z, None)
    for z in range(35, 49):
        for x in range(43, 47):
            if (x, z) not in paving or paving[x, z][0] == 73:
                surf(x, z, 79, S)
    for z in range(36, 41):
        for x in range(34, 45):
            surf(
                x,
                z,
                min(79, 73 + max(0, x - 36)),
                stair("east", "smooth_quartz") if 37 <= x <= 42 else C,
            )
            if x >= 35:
                for h in range(1, 6):
                    put(x, paving[x, z][0] + h, z, None)
    for z in range(-40, -35):
        for x in range(68, 73):
            post(x, z, 80, 85, None)
    expansion()
    outer_walks()
    foundations()
    # Light cladding on outward-facing stone brick courses, including stepped recesses.
    for studio in sectors.values():
        for (x, y, z), (name, material) in studio.cells.items():
            if (
                name.startswith("17 ")
                and material == B
                and any(site[a, b].y < y and not get(a, y, b) for a, b in neighbors(x, z))
            ):
                studio.cells[x, y, z] = (name, C if y % 4 == 0 else S)
    masonry()
    fix = Path(__file__).with_name("joints.json")
    if fix.exists():
        part("24 • Lantern braces and vault bonds")
        for x, y, z, b in json.loads(fix.read_text()):
            put(x, y, z, b)

    vesper()


def refine():
    part("19 • The star atlas and the organ loft")
    # The back wall of the reading room. Paired illuminated atlas shelves below a fan.
    for i in range(-7, 8):
        for j in range(1, 14):
            b = (
                OAK
                if j % 3 == 1 or i % 4 == 0
                else H
                if j % 3 == 0
                else [L, "cyan_concrete", H, OAK, wine_floor][(i + 2 * j) % 5]
            )
            put(-79 + i, 74 + j, -90, b)
            if j % 3 == 1:
                put(-79 + i, 74 + j, -89, slab("dark_oak"))
    for i in (-6, -2, 2, 6):
        arch(-79 + i, -89, 75, 2, 10, 4, Q)
        jewel(-79 + i, 85, -88)
    for i in (-8, 8):
        post(-79 + i, -89, 75, 95, C)
        put(-79 + i, 82, -88, F)
        put(-79 + i, 83, -88, amber)
    box(-82, 75, -85, -76, 75, -83, C)
    for i in range(-2, 3):
        put(-79 + i, 76, -84, slab("dark_oak"))
    for i in range(-3, 4):
        for j in range(1, 12 - abs(i)):
            put(98 + i, 80 + j, 5, Q if i % 2 else G if j in (1, 10 - abs(i)) else C)
    part("20 • Ring of lanterns, leeward gallery")
    for i in range(16):
        a = round(14 * cos(pi * i / 8))
        b = round(14 * sin(pi * i / 8))
        for y in (167, 180, 211):
            put(a, y, -38 + b, F)
            put(a, y + 1, -38 + b, citrine)
    for s in [-1, 1]:
        for z in (-67, -55, -19, -7, 5):
            for h in (97, 129):
                x = (22 if h < 120 else 12) * s
                put(x, h, z, F)
                put(x, h + 1, z, amber)
                put(x, h - 1, z, Q)
        for z in [-59, -46, -30, -17]:
            for x in (15, 16):
                if get(s * x, 148, z):
                    put(s * x, 148, z, F)
                    put(s * x, 149, z, amber)
    # Low arched light chambers below the ambulatory.
    for i in range(1, 10):
        a = round(23 * cos(i * pi / 10))
        b = round(-85 - 23 * sin(i * pi / 10))
        for t in range(-2, 3):
            x = a + round(t * sin(i * pi / 10))
            z = b + round(t * cos(i * pi / 10))
            if (x, z) not in paving:
                surf(x, z, 86, C if t else Q)
        if a == 0:
            for j in (89, 96, 108):
                put(0, j, -107, F)
    part("21 • Twin gardens of the eclipse")
    # Quiet side, leave the hollow and oak unclaimed. Stair from the quadrangle.
    for i in range(13):
        for u in range(-2, 3):
            h = 73 + min(i, 5)
            surf(-53 + u, 49 - i, h, stair("north", "smooth_sandstone") if 1 <= i <= 5 else S)
    for i in range(-16, 17):
        for j in range(-16, 17):
            x = -54 + i
            z = 25 + j
            d = hypot(i, j)
            if (
                (x, z) in paving
                or site[x, z].status not in ("ground", "cover")
                or site[x, z].y >= 78
            ):
                continue
            if (
                11.5 <= d <= 14.5
                or abs(i) <= 1
                and abs(j) <= 13
                or abs(j) <= 1
                and abs(i) <= 13
                or d <= 5
            ):
                surf(x, z, 78, Q if 11.5 <= d <= 12.5 or d <= 2 else L if d < 4 else C)
                if abs(i * j) == 84 and max(abs(i), abs(j)) == 12:
                    jewel(x, 79, z)
                if 3.5 < d <= 4.5:
                    put(x, 79, z, rail)
    for i in (-1, 1):
        for j in (-1, 1):
            x = -54 + i * 8
            z = 25 + 10 * j
            jewel(x, 79, z)
    for x in range(-58, -53):
        for z in range(36, 40):
            if (x, z) not in paving:
                surf(x, z, 78, Q)
    # Royal side. Petals of lawn are retained between the curved borders.
    for i in range(-24, 25):
        for j in range(-28, 31):
            x = 51 + i
            z = 16 + j
            d = hypot(i, j)
            if (
                (x, z) in paving
                or site[x, z].status not in ("ground", "cover")
                or site[x, z].y >= 79
            ):
                continue
            f = abs(d - 13 + 3 * cos(4 * atan2(j, i)))
            if (
                18 <= d <= 21
                or d <= 6
                or f < 1.2
                or abs(i) <= 2
                and -20 <= j <= 30
                or abs(j) <= 2
                and -20 <= i <= 22
            ):
                surf(x, z, 79, Q if d <= 3 or f < 0.6 else C if d > 19 else S)
                if f < 0.6 and abs(i * j) > 8:
                    put(x, 80, z, slab("smooth_quartz"))
    for a in (-14, 14):
        for b in (-14, 14):
            jewel(51 + a, 80, 16 + b)
    for i in range(-5, 6):
        for j in range(-5, 6):
            if abs(i) + abs(j) <= 7:
                for h in (80, 81):
                    put(
                        51 + i,
                        h,
                        16 + j,
                        (L if h == 80 else aqua)
                        if abs(i) + abs(j) < 7 and max(abs(i), abs(j)) < 5
                        else Q
                        if h == 80
                        else rail,
                    )
    pillar(51, 16, 81, 7)
    tip(51, 89, 16, 8)
    for z in (45, 46, 47, 48):
        for x in range(49, 54):
            if (x, z) not in paving:
                surf(x, z, 79, C)
    for s in [-1, 1]:
        for z in [73, 78, 83]:
            # Recesses beside the gate, warm lights under the lintel.
            put(7 * s, 94, z, F)
            put(7 * s, 93, z, citrine)


def masonry():
    part("22 • Structural joints and bell supports")
    for x, z, y in [(76, 72, 79), (-79, 72, 73), (-78, 13, 78)]:
        for i in range(-7, 8):
            for j in range(-7, 8):
                if abs(i) + abs(j) <= 11 and get(x + i, y + 2, z + j) == OAK:
                    put(x + i, y + 2, z + j, None)
        for i in (-6, 6):
            for j in (-4, 4):
                post(x + i, z + j, y + 1, y + 8, C)
                jewel(x + i, y + 9, z + j)
    # Keep 5 cells clear in the palace stair and west transept.
    for x in range(41, 61):
        for z in range(-40, -35):
            h = paving[x, z][0]
            for y in range(h + 1, h + 5):
                put(x, y, z, None)
    for x in range(46, 60):
        for z in range(-40, -35):
            if x >= 58:
                continue
            h = paving[x, z][0]
            if 50 <= x <= 56:
                put(x, h, z, stair("west", "smooth_quartz"))
    for x in range(35, 46):
        for z in range(51, 56):
            h = paving[x, z][0]
            for j in (1, 2, 3, 4):
                put(x, h + j, z, None)
    # An aisle into the south-east chapel.
    for x in range(76, 98):
        for z in (41, 42, 43):
            for j in (1, 2, 3):
                put(x, paving[x, z][0] + j, z, None)


def chevet():
    part("25 • The corona chapels")
    # A low ring on the south slope conceals the foot of the ambulatory.
    for x in range(-29, 30):
        for z in range(-118, -84):
            d = hypot(x, z + 85)
            if (x, z) in paving or d > 31 or d < 22.5:
                continue
            h = 81 if d < 26.5 else 79
            if site[x, z].y >= h:
                continue
            surf(x, z, h, Q if abs(d - 29) < 0.55 or d > 30 or x % 10 == 0 else S)
            if d > 30.1:
                put(x, h + 1, z, rail)
    # Nine blades spring from the low terrace, wrapping both tiers of glass.
    for i in range(9):
        phi = i * pi / 8

        def point_on_ring(r, k=0):
            return (round(r * cos(phi) + k * sin(phi)), round(-85 - r * sin(phi) + k * cos(phi)))

        x, z = point_on_ring(27)
        h = 79
        for a in range(x - 2, x + 3):
            for b in range(z - 2, z + 3):
                if (a, b) not in paving:
                    surf(a, b, max(site[a, b].y + 1, h), C)
                if abs(x - a) + abs(z - b) > 3:
                    continue
                for j in range(1, 41):
                    if j > 11 and abs(x - a) + abs(z - b) > 1:
                        continue
                    if j > 25 and a != x and b != z:
                        continue
                    put(a, h + j, b, Q if (a == x or b == z) and j % 7 else C)
        for j in [10, 21, 32, 40]:
            box(x - 1, h + j, z - 1, x + 1, h + j, z + 1, S)
        turret(x, z, 119, 2, 6, 10 + i % 2 * 4)
        for y, rise in [(103, 10), (113, 16)]:
            for d in range(15):
                a, b = point_on_ring(27 - d)
                low = y + round(rise * sqrt(1 - (1 - d / 14) ** 2))
                hi = y + 7 + round((rise - 4) * d / 14)
                if d % 4 == 0:
                    post(a, b, low, hi, C)
                put(a, low, b, Q)
                put(a, low + 1, b, C)
                put(a, hi, b, S)
                put(a, hi + 1, b, Q)
        for d in (23, 24):
            a, b = point_on_ring(d)
            post(a, b, 85, 110, C if d == 23 else Q)
        a, b = point_on_ring(28)
        for j in (89, 104, 115):
            put(a, j, b, F)
            put(a, j + 1, b, amber)
    # Traceried lancets beneath the apse stringcourse.
    for i in range(8):
        phi = (i + 0.5) * pi / 8
        for k in range(-4, 5):
            x = round(23 * cos(phi) + k * sin(phi))
            z = round(-85 - 23 * sin(phi) + k * cos(phi))
            a = round(23.9 * cos(phi) + k * sin(phi))
            b = round(-85 - 23.9 * sin(phi) + k * cos(phi))
            t = 101 + arc(k, 4, 8)
            for y in range(92, 110):
                m = (
                    Q
                    if y == t or k in (-4, 0, 4) or y == 95
                    else C
                    if y > t
                    else (
                        ice
                        if (y + abs(k)) % 8 == 0
                        else amber
                        if y == 102 and abs(k) == 2
                        else blue
                        if abs(k) < 2
                        else violet
                    )
                )
                put(x, y, z, m)
                if y >= t or k in (-4, 4) or y == 95:
                    put(a, y, b, Q if y == t or y == 95 else S)
            if k == 0:
                for y in (97, 103):
                    put(x, y, z, F)
                    put(a, y, b, citrine)
    # Processional path steps from the book court down to the long walk.
    for x in range(-42, 44):
        h = 79 - min(5, max(0, -x - 26))
        for z in range(-116, -110):
            if site[x, z].y >= h:
                continue
            surf(
                x,
                z,
                h,
                stair("east", "smooth_sandstone")
                if -30 <= x <= -26
                else Q
                if z in (-104, -99)
                else C,
            )
            if z == -116 and abs(x) % 7 == 0:
                jewel(x, h + 1, z)
    for s in (-1, 1):
        for i in range(25, 34):
            for z in range(-113, -98):
                x = s * i
                if (x, z) in paving or abs(z + 108) + abs(i - 29) > 9:
                    continue
                h = 79 if s > 0 else max(74, 79 - max(0, i - 26))
                if h > site[x, z].y:
                    surf(x, z, h, C)
    # Rear façades carry the same stone orders as the forecourt.
    for x, z, y, r in [(-79, -91, 74, 15), (76, -80, 79, 18)]:
        for j in (-1, 1):
            for m in (6, 10):
                a = x + j * m
                post(a, z - 2, y + 1, y + 21, Q)
                tip(a, y + 22, z - 2, 7)
                for h in [3, 10, 17]:
                    put(a, y + h, z - 3, C)
        window(x, z, y + 3, 4, 7 if r == 15 else 9, 7)
        for j in [-3, 0, 3]:
            arch(x + j, z - 2, y + 1, 2, 7, 5, S)
        for i in range(-6, 7):
            put(x + i, y + 19 - abs(i), z - 3, C)
            put(x + i, y + 20 - abs(i), z - 3, Q)
    part("26 • Eight-point sign of the gate")
    for z in (86, 77):
        s = 1 if z == 86 else -1
        for x in range(-4, 5):
            for h in range(-4, 5):
                d = hypot(x, h)
                if d > 4.3:
                    continue
                b = (
                    Q
                    if d >= 3.72
                    else G
                    if d < 1
                    else amber
                    if d < 1.6
                    else ice
                    if (x * h == 0 or abs(x) == abs(h))
                    else L
                )
                put(x, 100 + h, z, b)
                put(x, 100 + h, z + s, W if d >= 3.72 else G if not d else None)
                put(x, 100 + h, z - s, F if b == ice and d > 2 else C)
    for x in [-5, 5]:
        tip(x, 102, 87, 5)
    # Crest the visible roof ribs of the crossing spire with lapis and pale finials.
    part("27 • The twelve hours of the crossing")
    for i in range(12):
        a = round(12 * cos(pi * i / 6))
        b = round(12 * sin(pi * i / 6))
        y = 221 + 4 * (i % 2)
        post(a, b - 38, 210, y, C)
        tip(a, y + 1, b - 38, 7)
        put(a, y - 1, b - 38, F)
        put(a, y, b - 38, citrine)
    for i in (-1, 1):
        for j in (-1, 1):
            for k in range(27):
                u = round(10 * (1 - k / 85) ** 1.25)
                put(u * i, 212 + k, -38 + u * j, B if k % 6 else Q)
                if not k % 9:
                    put(u * i, 213 + k, -38 + u * j, G)


def tower_pad(x, z, h, r, rise, spire):
    for a in range(-r - 1, r + 2):
        for b in range(-r - 1, r + 2):
            if abs(a) + abs(b) <= r + round(0.41 * r) + 1:
                surf(x + a, z + b, h, C if abs(a) + abs(b) > r else tile(a, b))
    turret(x, z, h, r, rise, spire, True, True)
    for sign in (-1, 1):
        window(x + r * sign, z, h + 4, max(2, r // 2), 9, 6, True, 2)
        if r >= 6:
            window(x, z + r * sign, h + rise // 2, max(2, r // 2), 7, 5, False, 1)


def expansion():
    part("28 • North parvis and double processional stair")
    # The broad upper landing crosses a natural saddle. Last riser touches the turf.
    for z in range(92, 143):
        t = max(0, z - 128)
        h = 73 - min(4, t) - min(4, max(0, t - 7))
        w = min(23, 14 + (z - 92) // 2) if z < 121 else max(8, 23 - (z - 120))
        for x in range(-w, w + 1):
            g = site[x, z]
            if g.y >= h or g.status not in ("cover", "ground"):
                continue
            r = hypot(x, z - 111)
            angle = atan2(x, z - 111)
            m = Q if abs(x) in (w, 5) or z in (98, 125) else C if abs(x) % 6 == 0 else B
            if r < 13:
                m = (
                    G
                    if r < 1.5
                    else L
                    if r < 4
                    else Q
                    if abs(r - 11) < 0.58 or abs(r - 6 - 4 * cos(angle * 6)) < 0.65
                    else K
                    if int(angle * 6 / pi) % 2
                    else B
                )
            if 0 <= z - 128 <= 3 or 135 <= z <= 138:
                m = stair("north", "smooth_quartz" if abs(x) in (4, w) else "smooth_sandstone")
            if z >= 139 and g.y == 64:
                m = stair("north", "smooth_sandstone") if z == 142 else C
            surf(x, z, h, m)
            if abs(x) == w and z < 131:
                put(x, h + 1, z, rail)
                if z % 7 == 0:
                    jewel(x, h + 1, z)
    for s in (-1, 1):
        # Shallow processional porch; keep the existing rose in view.
        for z in (105, 122):
            x = s * 16
            pillar(x, z, 73, 12, 1)
            for j in (4, 8, 12):
                box(x - 1, 73 + j, z - 1, x + 1, 73 + j, z + 1, Q)
            turret(x, z, 85, 2, 7, 11)
            for u in (-1, 1):
                put(x + u, 80, z + 1, F)
                put(x + u, 80, z + 2, amber)
        for z in range(106, 122):
            put(16 * s, 85, z, C)
        for z in (109, 117):
            arch(16 * s, z, 73, 4, 6, 6, Q, True)
        for x in range(14, 18):
            for z in range(107, 121):
                if (s * x, z) in paving:
                    put(x * s, 74, z, slab("dark_oak") if x == 14 else rail)
    # Connect the ambulatory walk to both chapter gardens.
    for s in (-1, 1):
        h = 74 if s < 0 else 79
        for x in range(36, 43):
            for z in range(-112, -100):
                if (s * x, z) not in paving:
                    surf(s * x, z, h, C if x in (36, 42) else S)
    part("29 • The observatory of tides")
    # New hearing hall and two lanterns facing the shore.
    longhall(128, -34, 3, 10, 77, 28, 2)
    for x, z, r, h, c in [(140, -32, 6, 48, 32), (116, -32, 5, 35, 22), (138, 0, 5, 31, 27)]:
        tower_pad(x, z, 77, r, h, c)
    for i in range(-3, 4):
        post(128 + i, -32, 78, 87 - abs(i) * 2, G if i == 0 else OAK)
    for z in (-22, -16, -10, -4):
        for x in (-6, -5, -4, -3, 3, 4, 5, 6):
            put(128 + x, 78, z, stair("south", "dark_oak"))
        for x in (-7, 7):
            jewel(128 + x, 78, z)
    for z in range(3, 43):
        h = 77 if z <= 30 else 78
        for x in range(119, 138):
            if site[x, z].y >= h:
                continue
            surf(
                x,
                z,
                h,
                stair("south", "smooth_quartz")
                if z == 31
                else Q
                if x in (121, 135)
                else tile(x, z),
            )
            if x in (119, 137):
                put(x, h + 1, z, rail)
                if z % 8 == 4:
                    pillar(x, z, h, 4)
                    jewel(x, h + 5, z)
    for x in [121, 135]:
        for z in (10, 18, 26):
            arch(x, z, 77, 4, 7, 5, Q, True)
            tip(x, 90, z - 4, 7)
            for b in range(z - 4, z + 5):
                put(x, 90, b, C)
    part("30 • The royal long gallery")
    cloister(43, 96, 136, 78)
    cloister(131, 46, 70, 78, True)
    for s in (-1, 1):
        for a in range(5, 32):
            x = 131 - a
            for b in range(-2, 3):
                z = 62 + s * 6 + b
                if (x, z) not in paving:
                    surf(x, z, 78, Q if abs(b) == 2 else C)
    for x in range(99, 103):
        for z in range(43, 71):
            if (x, z) not in paving:
                surf(x, z, 78, C)
    tower_pad(131, 63, 78, 8, 41, 32)
    portal(131, 55, 78, 4, 7, 6, -1, 2)
    tower_pad(100, 68, 78, 5, 30, 22)
    for x in (107, 115, 123):
        arch(x, 69, 78, 4, 6, 6, Q)
        arch(x, 55, 78, 4, 6, 6, Q)
        for z in (55, 69):
            for u in range(x - 4, x + 5):
                put(u, 91, z, C)
            tip(x + 4, 91, z, 6)
    part("31 • The winter scriptorium")
    longhall(-125, -110, 4, 11, 73, 27, 1)
    for x, z, r, h, c in [(-139, -106, 6, 56, 36), (-110, -106, 5, 43, 29), (-139, -68, 5, 38, 24)]:
        tower_pad(x, z, 73, r, h, c)
    for x in range(-134, -116):
        for z in range(-61, -53):
            surf(x, z, 73, B if x % 4 else Q)
    cloister(-57, -125, -93, 73)
    for x in range(-98, -87):
        for z in range(-66, -61):
            if (x, z) not in paving:
                surf(x, z, 74 if x >= -94 else 73, C)
    for z in range(-66, -61):
        surf(-94, z, 74, stair("east", "smooth_quartz"))
        post(-94, z, 75, 81, None)
        post(-95, z, 74, 81, None)
        post(-96, z, 74, 81, None)
    for z in range(-65, -55):
        for x in range(-102, -96):
            if (x, z) not in paving:
                surf(x, z, 73, C)
            post(x, z, 74, 77, None)
    portal(-94, -64, 74, 3, 6, 5, -1, 1, True)
    for z in (-65, -64, -63):
        for x in range(-97, -85):
            if x >= -94:
                surf(x, z, 74, stair("east", "smooth_quartz") if x == -94 else C)
            post(x, z, 75 if x >= -94 else 74, 79, None)
    part("32 • Snow court and astronomical stair")
    # An open ring around the high shoulder on the snowy side.
    for x in range(-133, -81):
        h = 78 + min(4, max(0, -x - 89))
        for z in range(9, 18):
            if x >= -88 or (x == -89 and z == 9):
                continue
            surf(
                x,
                z,
                h,
                stair("west", "smooth_quartz") if -93 <= x <= -90 else C if abs(z - 13) == 4 else S,
            )
            if z in (9, 17):
                put(x, h + 1, z, rail)
                if x % 6 == 0:
                    jewel(x, h + 1, z)
    portal(-88, 13, 78, 3, 6, 5, -1, 2, True)
    for x in range(-89, -79):
        for z in range(11, 16):
            surf(x, z, 78, Q)
            post(x, z, 79, 82, None)
    tower_pad(-135, 13, 82, 8, 47, 35)
    portal(-127, 13, 82, 4, 8, 7, 1, 2, True)
    portal(-135, 21, 82, 4, 8, 7, 1, 2)
    for x in range(-143, -124):
        for z in range(0, 24):
            if (x, z) not in paving and abs(x + 135) + abs(z - 13) <= 15:
                surf(x, z, 82, C)
    for z in range(22, 65):
        h = 82 - min(5, max(0, z - 24)) - min(4, max(0, z - 32))
        for x in range(-139, -130):
            surf(
                x,
                z,
                h,
                stair("north", "smooth_quartz")
                if 24 <= z <= 28 or 32 <= z <= 35
                else Q
                if abs(x + 135) == 4
                else S,
            )
            if abs(x + 135) == 4:
                put(x, h + 1, z, rail)
                if z % 5 == 0:
                    jewel(x, h + 1, z)
    cloister(-135, 40, 64, 73, True)
    cloister(64, -135, -87, 73)
    tower_pad(-135, 64, 73, 7, 34, 29)
    portal(-135, 57, 73, 3, 6, 5, -1, 2)
    portal(-128, 64, 73, 3, 6, 5, 1, 2, True)
    for x in (-119, -103):
        for z in range(35, 61):
            for a in range(-2, 3):
                h = 73 + min(4, max(0, 41 - z))
                if site[x + a, z].y >= h:
                    continue
                surf(x + a, z, h, stair("north", "smooth_sandstone") if 37 <= z <= 40 else C)
        tower_pad(x, 35, 77, 4, 22 if x == -119 else 28, 19)
    for x in range(-126, -86):
        for z in range(61, 67):
            if (x, z) not in paving:
                surf(x, z, 73, S)
    part("33 • Crossings and door reveals")
    # Three clear paths through the junctions.
    for x in range(96, 132):
        for z in range(42, 45):
            if (x, z) not in paving:
                surf(x, z, 78, S)
            post(x, z, 79, 82, None)
    for x in range(127, 130):
        for z in range(37, 50):
            if (x, z) not in paving:
                surf(x, z, 78, Q)
            post(x, z, 79, 82, None)
    for x in range(-137, -132):
        for z in range(55, 67):
            post(x, z, 74, 77, None)
    for x in range(-137, -121):
        for z in range(62, 67):
            post(x, z, 74, 77, None)
    for z in range(62, 67):
        for x in range(-92, -78):
            if (x, z) not in paving:
                surf(x, z, 73, C)
            post(x, z, 74, 77, None)


def outer_walks():
    part("34 • Gardens of the two moons")
    # Stone paths alternate with intact meadow. The rings hold views open between wings.
    for x0, z0, h, r in [
        (-110, 1, 81, 18),
        (-112, 46, 73, 16),
        (112, 23, 78, 14),
        (-62, -61, 74, 13),
        (40, -71, 78, 13),
    ]:
        for i in range(-r - 1, r + 2):
            for j in range(-r - 1, r + 2):
                x = x0 + i
                z = z0 + j
                q = site[x, z]
                if (x, z) in paving or q.status not in ("ground", "cover") or not 0 < h - q.y <= 6:
                    continue
                d = hypot(i, j)
                ang = atan2(i, j)
                if d > r + 1 or (
                    d < r - 2
                    and min(abs(i), abs(j)) > 1
                    and abs(d - r * 0.61 - 1.8 * cos(4 * ang)) > 1.4
                ):
                    continue
                surf(x, z, h, C if d > r or d < 4 else Q if abs(d - r + 2) < 0.68 else B)
                if abs(i) == abs(j) and abs(d - r) < 0.68 and not get(x, h + 1, z):
                    jewel(x, h + 1, z)
    part("35 • The descending precinct")
    # Follow the actual contours with low, independent terraces and balustrades.
    for side in (-1, 1):
        for i in range(19, 84):
            for z in range(80, 124):
                x = side * i
                q = site[x, z]
                if (x, z) in paving or q.status not in ("ground", "cover") or q.below in VOID:
                    continue
                t = z - 100 + round((i - 18) * 0.22)
                narrow = (
                    abs(t + 8) < 3
                    or abs(t - 10) < 3
                    or (abs((i - 18) % 22 - 11) < 3 and -8 <= t <= 10)
                )
                arc = abs(hypot(i - 36, t) - 12) < 2.6
                if not (narrow or arc or (i <= 34 and abs(t) <= 10)):
                    continue
                h = (68 if t > 6 else 69 if i >= 40 else 71) if side < 0 else (75 if t < 0 else 73)
                if not 0 < h - q.y <= 5:
                    continue
                surf(x, z, h, Q if t in (-10, 12) else B if i % 6 else C)
                if t in (-10, 12) and i % 8 == 0:
                    jewel(x, h + 1, z)
    part("36 • South promenade")
    for s in [-1, 1]:
        for i in range(37, 122):
            z0 = -110 - round(5 * cos((i - 40) * 0.072))
            for j in range(-3, 4):
                x = i * s
                z = z0 + j
                q = site[x, z]
                if (x, z) in paving or q.status not in ("cover", "ground") or q.below in VOID:
                    continue
                h = 73 if s < 0 else max(72, 78 - max(0, (i - 83) // 5))
                if not 0 < h - q.y <= 6:
                    continue
                surf(x, z, h, C if abs(j) == 3 else Q if i % 8 == 0 else B)
                if j == -3:
                    put(x, h + 1, z, rail)
                    if i % 10 == 0:
                        jewel(x, h + 2, z)
    part("37 • River stair")
    for x in range(132, 150):
        for z in range(3, 48):
            q = site[x, z]
            if (
                (x, z) in paving
                or q.status not in ("ground", "cover")
                or abs(z - 25) + x - 142 > 22
            ):
                continue
            h = 77 - min(5, max(0, x - 138))
            if not 0 < h - q.y <= 6:
                continue
            if x >= 146 and abs(z - 26) > 4:
                continue
            surf(
                x,
                z,
                h,
                stair("west", "smooth_sandstone") if 138 <= x < 143 else C if z % 4 == 0 else B,
            )
    part("38 • The quiet walk")
    # Trace the retained central lawn from the archive to the south gallery.
    for x in range(-62, -33):
        for z in range(-103, -50):
            if (x, z) in paving or site[x, z].status not in ("ground", "cover"):
                continue
            ring = hypot((x + 47) * 1.46, z + 78)
            if abs(ring - 17) > 3 and abs(x + 48) > 2 and abs(z + 67) > 2:
                continue
            h = 74 if z < -61 else min(78, 74 + (z + 61) // 2)
            if site[x, z].y >= h:
                continue
            surf(x, z, h, Q if abs(ring - 17) < 0.7 else B)
            if x in (-58, -36) and z in (-86, -72):
                jewel(x, h + 1, z)
    for z in range(-98, -61):
        for x in range(-61, -57):
            if (x, z) not in paving and site[x, z].y < 74:
                surf(x, z, 74, C)
    # Reopen the side bays, preserving a straight passage.
    for x in range(129, 134):
        for z in range(51, 70):
            if (x, z) not in paving:
                surf(x, z, 78, S)
            post(x, z, 79, 83, None)
    for x in range(127, 138):
        for z in range(22, 29):
            post(x, z, 78, 81, None)


DEEP = slab("deepslate_brick", "double")


def vesper():
    """Map by architectural role, keeping continuous returns, glazing and heraldry."""
    for studio in sectors.values():
        for (x, y, z), (label, m) in list(studio.cells.items()):
            g = int(label[:2])
            b = m
            trim_band = g in (10, 11, 16, 17, 18, 21, 23, 28, 34, 35, 36, 37, 38)
            if "stairs" in m or "slab" in m:
                if (
                    "smooth_quartz" in m
                    or "smooth_sandstone" in m
                    or "quartz_" in m
                    or "sandstone_" in m
                ):
                    b = (
                        m.replace("smooth_quartz", "stone_brick")
                        .replace("smooth_sandstone", "deepslate_brick")
                        .replace("quartz_", "stone_brick_")
                        .replace("sandstone_", "deepslate_brick_")
                    )
            elif m == S:
                b = DEEP if trim_band or y < 85 else K
            elif m == C:
                b = K if trim_band or y < 84 else DEEP
            elif m == B:
                b = DEEP if y < 86 or y > 135 else B
            elif m == W:
                b = (
                    Q
                    if (g in (2, 6, 8, 12, 25, 29, 31) and (y > 105 or g == 12))
                    or (g == 4 and hypot(x, y - 128) < 6)
                    else A
                )
            elif m == Q:
                below = get(x, y - 1, z)
                above = get(x, y + 1, z)
                face = (not above or not below) and not trim_band
                if trim_band:
                    b = A if g == 18 or (g == 17 and y in (72, 78, 85)) else B
                elif g == 5 and y >= 90:
                    b = A
                elif face or y in (
                    88,
                    89,
                    94,
                    99,
                    101,
                    109,
                    110,
                    115,
                    119,
                    120,
                    128,
                    129,
                    134,
                    138,
                    139,
                    144,
                    145,
                    151,
                    154,
                    160,
                    169,
                    183,
                    209,
                ):
                    b = A
                else:
                    b = B
            elif m == A:
                b = A if y < 173 else B
            elif m == K:
                b = N if y > 99 else DEEP
            elif m == L and y > 110:
                b = K
            if b != m:
                studio.cells[x, y, z] = label, b
    part("39 • Amber clerestory lights")
    # Conceal hot cores behind existing upper windows; avoid changes to the rose.
    for s in (-1, 1):
        for z in (-79, -67, -55, -19, -7, 5):
            for h in (124, 131):
                for k in (-2, 2):
                    x = 12 * s
                    if not get(x, h, z + k):
                        put(x, h, z + k, F)
                        put(x - s, h, z + k, amber)
                        put(x, h + 1, z + k, DEEP)
                        put(x, h - 1, z + k, B)
        for z in (-76, -64, -52, -28, -16, -4, 8):
            for y in (94, 104):
                if get(s * 13, y, z) and not get(12 * s, y, z):
                    put(12 * s, y, z, F)
                    put(11 * s, y, z, amber)
    # Maintain a restrained guiding line in two long galleries.
    for x, z0, z1, h in [(-79, 36, 61, 73), (76, 1, 61, 79), (131, 48, 62, 78), (-135, 42, 59, 73)]:
        for z in range(z0, z1, 8):
            for sx in (-3, 3):
                if get(x + sx, h, z):
                    put(x + sx, h, z, F)
                    put(x + sx, h + 1, z, amber)

    # Hidden light in the embrasures of each subsidiary tower.
    for x, z, y in [(-135, 13, 82), (-135, 64, 73), (131, 63, 78), (-125, -98, 73), (128, -20, 77)]:
        for s in (-1, 1):
            for h in (y + 11, y + 16):
                for dx in range(5, 13):
                    if "glass" in get(x + s * dx, h, z):
                        put(x + s * (dx - 1), h, z, F)
                        put(x + s * (dx - 2), h, z, amber)
                        break
    # Screen sources at the lit finials with thin amber glazing on the approach side.
    for s in (-1, 1):
        for x, z in [(16, 105), (16, 122)]:
            put(s * x, 80, z + 1, amber)
            put(s * x, 80, z, F)
    # Under the tower floor an eight-sided rose lantern closes the see-through bay.
    for a in range(-5, 6):
        for b in range(-5, 6):
            r = hypot(a, b)
            if r <= 5:
                put(
                    a, 198, -38 + b, DEEP if r > 4 else G if r < 1 else amber if not a * b else blue
                )
    for a, b in [(4, 0), (-4, 0), (0, 4), (0, -4)]:
        post(a, -38 + b, 199, 203, DEEP)
        put(a, 197, -38 + b, F)
        put(a, 196, -38 + b, amber)
    for a in range(6, 14):
        for s in (-1, 1):
            put(s * a, 198, -38, DEEP)
            put(0, 198, -38 + s * a, DEEP)

    part("40 • Astrolabe and illuminated folios")
    for a in range(-7, 8):
        x = -125 + a
        high = 8 if abs(a) <= 3 else 13 - abs(a) // 3
        for j in range(1, high + 1):
            material = (
                OAK
                if abs(a) in (3, 7) or j % 3 == 0
                else H
                if j % 3 == 1
                else [L, "red_concrete", OAK, "cyan_concrete"][a % 4]
            )
            put(x, 73 + j, -109, material)
            if j % 3 == 0:
                put(x, 73 + j, -108, slab("dark_oak"))
        if a in (-6, 6):
            for j in (4, 9):
                put(x, 73 + j, -109, F)
                put(x, 73 + j, -108, amber)
    for i in range(-4, 5):
        for j in range(-4, 5):
            r = hypot(i, j)
            if r <= 4.4:
                x = -125 + i
                y = 85 + j
                put(x, y, -109, F if abs(i * j) == 2 else DEEP)
                put(
                    x,
                    y,
                    -108,
                    G
                    if r > 3.6 or r < 1
                    else Q
                    if i * j == 0
                    else amber
                    if abs(i * j) == 2
                    else blue,
                )
    for a in (-6, 6):
        for z in (-99, -87, -75):
            put(-125 + a, 73, z, F)
            put(-125 + a, 74, z, amber)
    # Backlight the tide hall's reed pipes in amber, keeping the central aisle free.
    for i in (-5, -3, -1, 1, 3, 5):
        put(128 + i, 81, -33, F)
        put(128 + i, 82, -33, amber)
        put(128 + i, 81, -32, amber)
    for z in (-27, -15, -3):
        for i in (-2, 2):
            if get(128 + i, 77, z):
                put(128 + i, 77, z, F)
                put(128 + i, 78, z, amber)


def export(directory: Path) -> None:
    """Check assembly identity before writing files into a new directory."""
    specification = json.loads((D / "assembly.json").read_text())
    cells = {p: b for studio in sectors.values() for p, (_, b) in studio.cells.items()}
    if (
        len(cells) != specification["blocks"]
        or digest([[*p, b] for p, b in sorted(cells.items())]) != specification["hash"]
    ):
        raise ValueError("Assembly mismatch")
    directory.mkdir(parents=True, exist_ok=False)
    for item in specification["parts"]:
        name = item["id"]
        x, y, z = item["bounds"][:3]
        bp = Blueprint(
            "Nocturne Citadel · " + name + " · R5",
            "Codex development session · Python & MineCompanion Studio",
            {(a - x, h - y, c - z): b for (a, h, c), (_, b) in sectors[name].cells.items()},
        )
        if bp.version != item["version"]:
            raise ValueError("Version mismatch for " + name)
        native = directory / (name + ".json")
        native.write_text(json.dumps(bp.pack(), ensure_ascii=False, separators=(",", ":")))
        if Blueprint.unpack(json.loads(native.read_text())).blocks != bp.blocks:
            raise ValueError("Native read-back failed")
        for ext in ("nbt", "schem"):
            other = native.with_suffix("." + ext)
            other.write_bytes(formats.encode(bp, ext == "schem"))
            restored = formats.decode(other.read_bytes(), other.name)
            if restored.blocks != bp.blocks or restored.size != bp.size:
                raise ValueError("Import failed for " + other.name)
        print(name, len(bp.blocks), bp.version[:12])
    (directory / "assembly.json").write_bytes((D / "assembly.json").read_bytes())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Provide a new output directory")
    full()
    export(Path(sys.argv[1]))
