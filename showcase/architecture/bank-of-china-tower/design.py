"""Bank of China Tower. South triangle carries the service spine. -Z is the approach."""

import sys

from kit import Studio, slab, stair


def tower(out, revision=1):
    m = Studio()
    p, b = m.put, m.box
    q = "smooth_quartz"
    metal = "iron_block"
    dark = "gray_concrete"
    ice = "light_blue_stained_glass"
    sky = "cyan_stained_glass"
    white = "white_concrete"
    ink = "black_concrete"
    light = "sea_lantern"
    oak = "dark_oak_planks"
    m.part = "01 · Granite podium and reflecting courts"
    for x in range(-26, 27):
        for z in range(-30, 27):
            a = abs(x)
            if a + abs(z + 2) > 48:
                continue
            curb = a == 26 or z in (-30, 26) or a + abs(z + 2) == 48
            paving = (
                dark
                if curb
                else "stone"
                if (a % 6 == 0 or (z + 2) % 6 == 0)
                else "light_gray_concrete"
            )
            if a < 9 and z < -18:
                paving = metal if a in (7, 8) else q
            p(x, 0, z, paving)
            if 18 <= a <= 24 and -21 <= z <= 22:
                p(x, 0, z, light if z % 7 == 0 and a == 21 else "cyan_concrete")
                p(x, 1, z, dark if a in (18, 24) or z in (-21, 22) else ice)
            if a <= 17 and -18 <= z <= 17:
                b(x, 1, z, x, 3, z, dark if a == 17 or z in (-18, 17) else "stone_bricks")
                p(x, 3, z, "smooth_sandstone" if a < 15 and -15 <= z <= 15 else metal)
    for i in range(3):
        b(-8, i + 1, -21 + i, 8, i + 1, -21 + i, stair("south"))
        if i:
            b(-8, 1, -21 + i, 8, i, -21 + i, dark)
        for s in [-1, 1]:
            b(s * 9, 1, -21 + i, s * 9, i + 1, -21 + i, metal)
            p(s * 9, i + 1, -21 + i, light)
    for s in (-1, 1):
        for z in (-25, -16, -6, 4, 14, 24):
            x = (21 if revision >= 2 and z == 24 else 25) * s
            b(x, 1, z, x, 3, z, ink)
            p(x, 4, z, light)
            p(x, 5, z, slab("stone"))
        for x in range(11, 21):
            p(x * s, 1, -25, slab("dark_oak"))

    # A roof is a plane on each triangle, not a paint operation on a box.
    # The last facet folds towards a short ridge shared by the two masts.
    def height(x, z):
        t = []
        if -z >= abs(x):
            t.append(63 + z)
        if x >= abs(z):
            t.append(97 - x)
        if -x >= abs(z):
            t.append(131 + x)
        if z >= abs(x):
            t.append(199 - abs(z - 10) - max(0, abs(x) - 2))
        return max(t)

    top = {(x, z): height(x, z) for x in range(-16, 17) for z in range(-16, 17)}
    for (x, z), h in top.items():
        a, c = abs(x), abs(z)
        edge = max(a, c) == 16
        ns = [top.get((x + i, z + j), 3) for i, j in ((0, 1), (0, -1), (1, 0), (-1, 0))]
        outside = min(ns)
        for y in range(4, h + 1):
            level = (y - 13) % 34
            cap = y >= h - 1
            if y > outside or cap:
                m.part = "03 · Inclined glazed skylights" if cap else "02 · Prismatic curtain wall"
                if edge:
                    u = x if c == 16 else z
                    delta = abs(abs(level - 17) - abs(u) * 17 / 16)
                    truss = delta <= 0.85 or abs(u) == 16
                    mullion = abs(u) % 4 == 0
                else:
                    u = c
                    truss = abs(a - c) <= 1 and (
                        min(a, c) == 0
                        or max(a, c) == 16
                        or min(abs(level - 2 * u), abs(level - 34 + 2 * u)) <= 1
                    )
                    mullion = u % 4 == 0
                block = sky if y % 8 not in (2, 3) else "blue_stained_glass"
                if mullion:
                    block = "gray_stained_glass"
                if edge and y < 13:
                    block = "glass" if not mullion else metal
                if cap:
                    block = ice if (x + z) % 5 else sky
                    if edge or a == c or (z > 0 and z >= a and (z == 10 or a == 2)):
                        truss = True
                if truss:
                    m.part = "04 · Silver X frames and corner posts"
                    block = white if y % 17 else light
                    if edge and abs(u) == 16:
                        block = metal if y % 17 else light
                p(x, y, z, block)
            elif (y - 3) % 8 == 0 and h - y >= 5:
                m.part = "05 · Floor plates and light coffers"
                strip = min(16 - a, 16 - c) == 1
                lamp = (a in (5, 12) and c % 5 == 2) or (c == 13 and a % 5 == 2)
                p(x, y, z, light if lamp else "cyan_concrete" if strip else "light_gray_concrete")
    if revision >= 2:
        # Backpan stripes behind the outer skin, night-lit nodes at the diagonals.
        # The occupied strip above the sill remains transparent.
        for (x, z), h in top.items():
            a, c = abs(x), abs(z)
            if max(a, c) != 15:
                continue
            m.part = "02 · Prismatic curtain wall"
            for y in range(13, h - 4):
                if (x, y, z) in m.cells:
                    continue
                if (y - 3) % 8 in (1, 6, 7):
                    lit = min(a, c) in (1, 8, 14) and (y - 3) % 8 == 7
                    p(x, y, z, light if lit else "cyan_concrete" if (y - 3) % 8 == 1 else dark)
                elif min(a, c) % 4 == 0:
                    p(x, y, z, dark)
        # Steel at the diagonal folds keeps each X visually independent.
        for y in range(63, 188):
            p(0, y, 0, metal if y % 17 else light)
        for s in (-1, 1):
            for y in range(13, 182):
                for t in (-1, 1):
                    if y < top[s * 16, t * 16] - 2:
                        p(s * 16, y, t * 16, metal if y % 17 else light)
    m.part = "06 · Bank hall and portal"
    b(-4, 4, -16, 4, 9, -16, None)
    for s in (-1, 1):
        for z in (-16, -9, 0, 9):
            x = s * (5 if z == -16 else 10)
            b(x, 4, z, x, 10, z, metal)
            for y in (4, 10):
                b(x - 1, y, z - 1, x + 1, y, z + 1, q)
            p(x, 9, z - 1, light)
        b(s * 7 - 2, 4, -5, s * 7 + 2, 4, -5, oak)
        b(s * 7 - 2, 5, -5, s * 7 + 2, 5, -5, slab())
        for x in (6, 8):
            p(x * s, 5, -4, ink)
        for z in (-10, 1, 4):
            p(13 * s, 4, z, stair("east" if s == 1 else "west", "dark_oak"))
    b(-8, 10, -22, 8, 10, -16, metal)
    for x in (-6, -3, 0, 3, 6):
        b(x, 10, -21, x, 10, -17, light)
    for x in (-6, 6):
        b(x, 1, -21, x, 9, -21, dark)
    b(-3, 4, 0, 3, 4, 0, oak)
    b(-3, 5, 0, 3, 5, 0, slab())
    b(-2, 4, 3, 2, 8, 3, ink)
    for x in range(-1, 2):
        p(x, 6 + abs(x), 2, "gold_block")
    # Central suspended lantern and a void above the entrance level.
    b(-4, 11, -12, 4, 11, -5, None)
    for x in range(-3, 4, 2):
        for z in (-10, -7):
            y = 12 + abs(x)
            b(x, y + 1, z, x, 18, z, metal)
            p(x, y, z, "glowstone")
            p(x, y - 1, z, "white_stained_glass")
    m.part = "07 · Trading desks, boardrooms and sky salons"
    for y in range(11, 180, 8):
        for x in (-11, -6, 6, 11):
            for z in (-10, -3, 5, 12):
                if min(top[u, v] for u in range(x - 2, x + 3) for v in range(z - 2, z + 3)) < y + 8:
                    continue
                if z >= 5 and abs(x) == 6:
                    continue
                if (x + z + y) % 3:
                    b(x - 1, y + 1, z, x + 1, y + 1, z, oak)
                    for u in (-1, 1):
                        p(x + u, y + 2, z, ink)
                        p(x + u, y + 1, z + 1, stair("south", "dark_oak"))
                else:
                    b(x - 1, y + 1, z, x + 1, y + 1, z, slab("smooth_quartz"))
                    for u in (-1, 1):
                        for s in (-1, 1):
                            p(x + u, y + 1, z + s, stair("north" if s < 0 else "south", "spruce"))
        if y >= 115:
            b(-3, y + 1, 13, 3, y + 1, 13, slab("spruce"))
            for x in (-4, 4):
                p(x, y + 1, 13, stair("west" if x < 0 else "east", "quartz"))
    m.part = "08 · Switchback core and illuminated landings"
    for y in range(3, 179, 8):
        b(-2, y + 1, 7, 2, y + 7, 10, None)
        b(-2, y + 8, 7, 2, y + 8, 10, None)
        b(-2, y, 5, 2, y, 6, q)
        b(-2, y + 4, 11, 2, y + 4, 12, q)
        for i in range(4):
            b(-2, y + i + 1, 7 + i, -1, y + i + 1, 7 + i, stair("south"))
            b(1, y + i + 5, 10 - i, 2, y + i + 5, 10 - i, stair("north"))
        b(0, y + 1, 7, 0, y + 8, 10, dark)
        for z in (7, 10):
            p(0, y + 3, z, light)
        for x in (-3, 3):
            b(x, y + 1, 7, x, y + 7, 10, "gray_stained_glass")
            b(x, y + 1, 9, x, y + 7, 9, metal)
    b(-2, 179, 5, 2, 179, 6, q)
    if revision >= 2:
        m.part = "07 · Trading desks, boardrooms and sky salons"
        # A pair of reading benches and a lower table at the upper overlook.
        for s in (-1, 1):
            b(5 * s, 180, 10, 5 * s, 180, 12, stair("east" if s > 0 else "west", "dark_oak"))
            p(4 * s, 180, 11, slab())
        # Support the edge of the intermediate landings.
        for y in range(3, 179, 8):
            for x in (-2, 2):
                b(x, y + 1, 12, x, y + 3, 12, metal)
    m.part = "09 · Mast head and twin aerials"
    for x in (-2, 2):
        b(x - 1, 194, 9, x + 1, 200, 11, metal)
        b(x, 201, 10, x, 232, 10, white)
        for y in (201, 214, 225, 232):
            p(x, y, 10, light)
    m.save(
        out,
        "Bank of China Tower",
        dict(
            revision=revision,
            width_m=52,
            height_m=367.4,
            transfer_floors=[25, 38, 51, 70],
            scale=33 / 52,
            body=200,
            apex=233,
            stair_rise=8,
        ),
        (26, 0, 30),
    )


if __name__ == "__main__":
    tower(sys.argv[1], int(sys.argv[2]))
