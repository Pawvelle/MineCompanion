"""Caldera / Malibu. Deterministic geometry only. Plan datum is 82, never a world edit."""

import math
import sys
from pathlib import Path

from kit import Studio, slab, stair, write
from sweep import inset, outlines, oval, rect, rim

ivory = "smooth_quartz"
bone = "white_concrete"
pale = "smooth_sandstone"
wood = "spruce_planks"
walnut = "dark_oak_planks"
metal = "gray_concrete"
shadow = "black_concrete"
ice = "light_blue_stained_glass"
mist = "light_gray_stained_glass"
glass = "glass"
bronze = "brown_concrete"
cool = "sea_lantern"
gold = "glowstone"
linen = "white_stained_glass"
gray = "light_gray_concrete"
alum = "iron_block"


def house(dest, revision):
    m = Studio()
    p, b = m.put, m.box
    w = outlines()
    pins = set()

    def sheet(t, y, mat):
        for x, z in sorted(t):
            p(x, y, z, mat)

    def line(t, y, z, mat):
        for x in t:
            p(x, y, z, mat)

    def root(t, y):
        pins.update((x, y, z) for x, z in t)

    def couch(x, y, z, n, way, material="smooth_quartz"):
        for i in range(n):
            p(
                x + i * (way in ("south", "north")),
                y,
                z + i * (way in ("east", "west")),
                stair(way, material),
            )

    def table(x, y, z, n, d, mat="dark_oak"):
        b(x, y, z, x + n - 1, y, z + d - 1, slab(mat))

    def lamp(x, y, z):
        p(x, y, z, walnut)
        p(x, y + 1, z, gold)
        for u, v in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            p(x + u, y + 1, z + v, linen)
        p(x, y + 2, z, slab())

    def tree(x, y, z, h):
        for i in range(h):
            u = x + int(i > h // 2)
            p(u, y + i, z, walnut)
            if i == h // 2:
                p(u + 1, y + i, z, walnut)
        for j in range(8):
            a = math.pi * j / 4
            for i in range(5 if j % 2 else 6):
                d = math.floor(i / 2) if i <= 2 else (1 if i < 4 else 0)
                u = x + 1 + round(i * math.cos(a))
                v = z + round(i * math.sin(a))
                p(u, y + h + d, v, "green_concrete")
                if i in (1, 2):
                    p(u, y + h + d - 1, v, "green_concrete")
                if i in (1, 3) and j % 2 == 0:
                    p(u, y + h + d, v + 1, "green_concrete")
        p(x + 1, y + h + 2, z, "green_concrete")

    def roof(t, fn, well):
        # A half-block outer lip over a variable-depth rib. The roof surface is not a floor.
        lip = rim(t)
        shadowline = rim(t - lip)
        for x, z in sorted(t):
            k = round(2 * fn(x, z))
            y = k // 2
            if (x, z) in well:
                p(x, y, z, mist if x % 7 else metal)
                continue
            p(x, y, z, slab("smooth_quartz") if k % 2 == 1 else ivory)
            p(x, y - 1, z, ivory if (x, z) not in shadowline else bone)
            if (x, z) in lip:
                continue
            if (x, z) in shadowline:
                p(x, y - 2, z, slab("dark_oak", "top"))
            else:
                p(x, y - 2, z, wood if (x, z) in inset(t, 5) else pale)
        for x, z in rim(well):
            y = round(2 * fn(x, z)) // 2
            p(x, y, z, metal)
            p(x, y - 1, z, gold)
            p(x, y - 2, z, linen)
            p(x, y + 1, z, slab())

    def curtain(t, floor, fn, doors, solid):
        for x, z in sorted(rim(t)):
            y = round(2 * fn(x, z)) // 2
            key = x if (x, z + 1) not in t or (x, z - 1) not in t else z
            mat = metal if key % 8 == 0 else glass
            opaque = solid(x, z)
            if opaque:
                mat = pale if key % 10 else walnut
            low = floor + (5 if doors(x, z) else 1)
            if low <= y - 2:
                b(x, low, z, x, y - 2, z, mat)
            p(x, y - 2, z, walnut if opaque else metal)

    m.part = "01 · Approach and gallery drive"
    motor = w["motor"]
    drive = w["drive"]
    for x, z in sorted(drive - motor):
        y = 78 if z <= -64 else 79
        p(x, y, z, stair("south", "smooth_sandstone") if z == -63 else pale)
        if (x, z) in rim(drive) and z not in (-72, -63):
            p(x, y, z, wood)
        root({(x, z)}, y)
    sheet(motor, 80, gray)
    sheet(rim(motor), 80, bone)
    root(inset(motor, 4), 80)
    for x, z in sorted(rim(motor)):
        if (x, z - 1) in drive and z < -49:
            p(x, 80, z, stair("south", "smooth_sandstone"))

    def hub(x, z):
        return 88.6 + 2 * math.sin(0.109 * (x - 14)) + 0.11 * (z + 43)

    m.part = "02 · Automotive atelier"
    carwall = inset(motor, 2)
    roof(motor - rect(0, -30, 50, 0), hub, oval(27, -44, 5, 3))
    curtain(
        carwall,
        80,
        hub,
        lambda x, z: z < -48 and 26 <= x <= 36 or z >= -30 and 19 <= x <= 28,
        lambda x, z: x < 18 or x > 37,
    )
    for x, finish in ((23, "red_concrete"), (34, alum)):
        b(x - 2, 80, -52, x + 2, 80, -45, shadow)
        b(x - 1, 81, -51, x + 1, 81, -45, finish)
        b(x - 1, 82, -49, x + 1, 82, -47, "gray_stained_glass")
        b(x, 82, -48, x, 82, -47, finish)
        for sign in (-1, 1):
            for z in (-50, -46):
                p(x + sign, 81, z, shadow)
            p(x + sign, 81, -51, cool)
            p(x + sign, 81, -45, "red_concrete")
            b(x + 2 * sign, 80, -51, x + 2 * sign, 80, -45, cool)
    m.part = "03 · Workshop and technology gallery"
    b(17, 81, -42, 18, 81, -35, walnut)
    b(17, 82, -41, 17, 84, -36, shadow)
    b(17, 83, -40, 17, 83, -37, "cyan_concrete")
    couch(20, 81, -40, 4, "east", "dark_oak")
    b(31, 81, -41, 35, 81, -38, metal)
    b(31, 82, -41, 35, 82, -38, slab())
    b(32, 82, -40, 34, 82, -39, cool)
    b(32, 83, -40, 34, 83, -39, ice)
    for x in (22, 28, 34):
        p(x, 81, -35, metal)
        p(x, 82, -35, cool)
        p(x, 83, -35, "cyan_stained_glass")
        p(x, 84, -35, slab())
    m.part = "04 · Public floor and cliff terrace"
    main = w["floor"]
    court = w["terrace"]
    deck = main | court
    glazing = w["glazing"]
    shell = w["canopy"]
    sheet(deck, 82, wood)
    sheet(rim(deck), 82, ivory)
    sheet(glazing, 82, pale)
    root(inset(main, 6) - rect(-20, -30, 1, 15), 82)
    root(inset(court, 9) - main, 82)
    for x, z in sorted(rim(deck)):
        p(x, 81, z, slab("smooth_quartz", "top"))
    for x, z in sorted(inset(deck) - inset(deck, 3)):
        if z > 3:
            p(x, 81, z, walnut)

    def sail(x, z):
        return (
            93.3
            + 0.076 * (z + 4)
            + 4.2 * math.exp(-(((x - 17) / 19) ** 2) - ((z - 8) / 21) ** 2)
            - 2.5 * math.exp(-(((x - 43) / 12) ** 2) - ((z + 7) / 13) ** 2)
            + 0.037 * (x - 10)
        )

    m.part = "05 · Ascending shell and light well"
    well = oval(17, -2, 8, 6, -0.15)
    roof(shell, sail, well)
    m.part = "06 · Panorama and sliding openings"
    curtain(
        glazing,
        82,
        sail,
        lambda x, z: (
            x <= 2
            or (x >= 31 and 8 <= z <= 14)
            or (z >= 15 and 15 <= x <= 18)
            or (z < -19 and 17 <= x <= 28)
        ),
        lambda x, z: z < -13 or (x > 35 and z < 2),
    )
    # Open the connection between the workshop and the entrance gallery.
    b(19, 81, -34, 27, 86, -32, None)
    b(19, 80, -35, 27, 80, -32, gray)
    b(19, 81, -32, 27, 81, -32, stair("south"))
    b(19, 82, -31, 27, 82, -31, stair("south"))
    b(19, 82, -30, 27, 82, -23, pale)
    b(19, 83, -31, 27, 86, -22, None)
    for x in (18, 28):
        b(x, 81, -33, x, 86, -24, walnut)
    m.part = "07 · Ocean conversation pit"
    # The carpet and circular sofa leave a full central aisle to the glass.
    mat = oval(21, 9, 9, 6)
    sheet(mat, 82, bone)
    for x, z in sorted(rim(mat)):
        if z <= 6 or (x > 27 and z <= 11):
            p(x, 83, z, stair("north" if z < 6 else "east"))
    table(18, 83, 8, 6, 3)
    table(20, 83, 8, 2, 2, "smooth_sandstone")
    couch(13, 83, 9, 4, "west", "spruce")
    for x, z in ((12, 5), (30, 6)):
        lamp(x, 83, z)
    # Hearth terminates the side of the room without blocking the outlook.
    b(10, 83, 0, 12, 90, 1, pale)
    b(10, 84, 1, 12, 85, 1, gold)
    b(10, 84, 2, 12, 85, 2, "orange_stained_glass")
    b(9, 83, 2, 13, 83, 2, metal)
    for x in (11, 12):
        b(x, 91, 0, x, 94, 0, pale)
    m.part = "08 · Dining and kitchen"
    b(33, 83, -12, 35, 85, -3, walnut)
    b(33, 84, -11, 33, 84, -5, linen)
    b(34, 84, -11, 34, 84, -5, gold)
    b(30, 83, -11, 31, 83, -3, wood)
    table(30, 84, -11, 2, 9, "quartz")
    for z in range(-10, -2, 2):
        p(28, 83, z, stair("west", "dark_oak"))
    b(19, 83, -10, 21, 83, -4, walnut)
    for z in (-10, -8, -6, -4):
        p(17, 83, z, stair("west", "spruce"))
        p(23, 83, z, stair("east", "spruce"))
    for z in (-9, -6):
        b(20, 89, z, 20, 94, z, metal)
        p(20, 88, z, gold)
        p(20, 87, z, linen)
    m.part = "09 · Media salon"
    b(10, 83, -13, 16, 88, -13, walnut)
    b(10, 84, -14, 16, 87, -14, shadow)
    b(11, 85, -14, 15, 87, -14, gray)
    couch(11, 83, -18, 6, "north", "dark_oak")
    table(12, 83, -16, 4, 1)
    m.part = "10 · Private wing and belvedere"
    petal = w["petal"]
    suite = w["suite"]
    platform = inset(petal, 2) | rect(-11, -13, 1, -6)

    def leaf(x, z):
        return 98.2 + 1.9 * math.sin((x + 3) * -0.105) + 0.108 * z

    sheet(platform, 88, wood)
    sheet(suite, 88, "pale_oak_planks")
    sheet(rim(platform), 88, ivory)
    sheet(rim(platform), 87, slab("smooth_quartz", "top"))
    root(inset(suite, 4) & rect(-33, -16, -18, 0), 88)
    roof(petal, leaf, oval(-22, -7, 5, 3, -0.25))
    curtain(
        suite,
        88,
        leaf,
        lambda x, z: x >= -9 and z < -4 or (x in range(-25, -21) and z >= 5),
        lambda x, z: z < -10 or x < -32,
    )
    m.part = "11 · Stair gallery and library"
    # A fan stair rises six blocks to the sole private apartment.
    b(-10, 89, -12, 7, 92, -7, None)
    for i in range(6):
        x = 6 - i
        b(x, 83, -12, x, 88, -7, None)
        b(x, 83 + i, -12, x, 83 + i, -7, stair("west"))
        b(x, 82, -12, x, 82, -7, pale)
        if i:
            b(x, 83, -12, x, 82 + i, -7, bone)
    b(-10, 88, -12, 0, 88, -7, ivory)
    b(-10, 89, -12, 0, 91, -7, None)
    b(-9, 83, -6, -8, 87, -5, walnut)
    b(-9, 85, -5, -8, 85, -5, linen)
    b(-9, 85, -6, -8, 85, -6, gold)
    # Book-lined reading alcove on the landing and library desk.
    b(-17, 89, -13, -11, 93, -13, walnut)
    for y in (90, 92):
        b(-17, y, -12, -11, y, -12, slab("spruce"))
    b(-16, 89, -6, -12, 89, -5, wood)
    p(-13, 90, -6, shadow)
    p(-14, 89, -8, stair("north", "dark_oak"))
    m.part = "12 · Owner suite and stone bath"
    b(-29, 89, -5, -21, 91, -5, walnut)
    b(-28, 89, -4, -23, 89, 1, bone)
    table(-28, 90, -4, 6, 1, "quartz")
    table(-28, 90, 1, 6, 1, "spruce")
    for x in (-30, -21):
        lamp(x, 89, -3)
    couch(-28, 89, 5, 5, "north")
    table(-27, 89, 7, 3, 1)
    b(-26, 89, -7, -17, 93, -7, pale)
    b(-18, 89, -7, -17, 91, -7, None)
    tub = oval(-23, -11, 3, 2)
    sheet(tub, 89, ice)
    sheet(rim(tub), 89, ivory)
    b(-20, 89, -15, -17, 89, -14, ivory)
    b(-20, 90, -15, -17, 92, -15, mist)
    b(-27, 89, -12, -27, 92, -9, glass)
    p(-27, 89, -8, slab())
    m.part = "13 · Infinity basin and sun court"
    pool = w["pool"]
    for x, z in sorted(pool):
        p(x, 80, z, bone)
        p(x, 81, z, cool if (x + 2 * z) % 13 == 0 else "cyan_concrete")
        p(x, 82, z, ice)
    for x, z in sorted(rim(pool)):
        p(x, 82, z, "cyan_stained_glass" if (x, z + 1) not in pool else ivory)
    for x, z in ((39, 8), (42, 8), (45, 8), (48, 7)):
        couch(x, 83, z, 2, "north")
        table(x, 83, z + 2, 2, 3, "smooth_quartz")
    couch(46, 83, 0, 6, "north", "spruce")
    table(47, 83, 2, 4, 2, "smooth_sandstone")
    m.part = "14 · Wind garden"
    for x, z in ((52, 2), (10, 21), (37, -18)):
        pot = oval(x, z, 2, 2) & deck
        sheet(pot, 83, "green_concrete")
        sheet(rim(pot), 83, slab("smooth_sandstone"))
        tree(x, 84, z, 7 if x == 52 else 5)
    # Curated piles of stepped limestone concentrate loads close to the rock.
    m.part = "15 · Recessed core"
    b(-9, 82, -12, -8, 87, -11, pale)
    for x, z in ((-8, -11), (-9, -11)):
        root({(x, z)}, 82)
    if revision > 1:
        refine(m, w, pins)
    if revision == 3:
        sculpt(m, w, pins)
    ox = -min(x for x, y, z in m.cells)
    oz = -min(z for x, y, z in m.cells)
    m.save(
        dest,
        "Malibu Residence · Caldera",
        dict(
            revision=revision,
            levels=[0, 2, 4, 10],
            datum=78,
            curves="piecewise cubic Bezier, half-block shell",
            sea="+Z",
            water="decorative optical basin",
        ),
        (ox, -78, oz),
    )
    write(Path(dest) / "bearings.json", sorted(pins))


def refine(m, w, pins):
    """Second cut. Tie the gallery into the rock and stitch the living spaces together."""
    p, b = m.put, m.box
    for pos, (owner, _) in list(m.cells.items()):
        if owner.startswith("14 ·"):
            p(*pos, None)
    m.part = "14 · Lee garden"
    # Two wind-bent trees with branches joined through each voxel step.
    for x, z, h in ((54, 5, 7), (39, -16, 4)):
        pot = oval(x, z, 3, 2) & (w["floor"] | w["terrace"])
        for u, v in sorted(pot):
            p(u, 83, v, slab("smooth_sandstone") if (u, v) in rim(pot) else "green_concrete")
        b(x, 84, z, x, 83 + h // 2, z, walnut)
        b(x + 1, 83 + h // 2, z, x + 1, 83 + h, z, walnut)
        for u, v in sorted(oval(x + 1, z, 4, 3, 0.3)):
            r = math.hypot(u - x - 1, v - z)
            if r < 3 or u == x + 1 or v == z or u - x - 1 == v - z:
                k = 84 + h - int(r >= 3)
                p(u, k, v, "green_concrete")
                if 2 <= r < 3 or r < 1.5:
                    p(u, 85 + h - 2 * int(r >= 2), v, "green_concrete")
    m.part = "01 · Approach and gallery drive"
    for x, y, z in sorted(pins.copy()):
        if z <= -67 and x == 32:
            p(x, y, z, None)
            pins.remove((x, y, z))
        if z == -63 and 31 <= x <= 38:
            p(x, y - 1, z, pale)
            pins.remove((x, y, z))
            pins.add((x, y - 1, z))
        if z == -72 and 33 <= x <= 38:
            p(x, y, z, stair("south", "smooth_sandstone"))
    for x, z in sorted(rim(w["motor"])):
        if (x, z - 1) in w["drive"] and z < -49:
            p(x, 79, z, pale)
            pins.add((x, 79, z))
    m.part = "16 · Gallery lighting"
    p(20, 95, -6, metal)
    # Elliptical pendant above the conversation pit. Indirect light behind an opal strip.
    ring = rim(oval(21, 9, 6, 4))
    for x, z in sorted(ring):
        p(x, 91, z, linen)
        p(x, 92, z, gold if (x + z) % 4 == 0 else ivory)
        p(x, 93, z, slab("smooth_quartz"))
        if (x, z) in [(15, 9), (27, 9), (21, 5), (21, 13)]:
            for y in range(93, 100):
                if y > 93 and (x, y, z) in m.cells:
                    break
                p(x, y, z, metal)
        for dx in (-1, 1):
            if (x + dx, z + 1) in ring:
                p(x, 92, z + 1, ivory)
    # Recessed, diffuse eave lights only on the underside, no visible luminous fascia.
    for t in ("canopy", "petal", "motor"):
        shape = inset(w[t], 3)
        for x, z in sorted(rim(shape)):
            if (x + 2 * z) % 6:
                continue
            for y in range(101, 85, -1):
                if m.cells.get((x, y, z), ("", None))[1] == ivory and m.cells.get(
                    (x, y - 1, z), ("", None)
                )[1] in (pale, wood):
                    p(x, y, z, gold)
                    p(x, y - 1, z, linen)
                    break
    m.part = "17 · Shore lounge and reading room"
    # A sea-facing low daybed in the private bay and a rug in the reading room.
    for u, v in sorted(oval(-18, -1, 4, 2) & w["suite"]):
        p(u, 88, v, bone)
    for u in range(-20, -15):
        p(u, 89, -2, stair("north", "spruce"))
    b(-20, 89, 0, -18, 89, 0, slab("quartz"))
    for u in (-30, -16):
        b(u, 89, -10, u, 92, -10, walnut)
        p(u, 92, -9, gold)
        p(u, 92, -8, linen)
    # Shallow plaster cheek and continuous walnut nosing below the suspended suites.
    t = inset(w["petal"], 4)
    for u, v in sorted(t):
        if (u, v) in rim(t) and (u, 87, v) not in m.cells and u < -13 and v >= 1:
            p(u, 87, v, slab("dark_oak", "top"))
    # The junction of the two shells is a solid pier. Keep glazing on the view sides.
    b(-6, 91, -3, -6, 93, -3, walnut)
    b(-5, 91, -4, -5, 92, -4, walnut)
    p(-2, 95, -5, pale)
    p(-2, 96, -5, ivory)
    # Recessed stone roots: at the lee of the cliff avoid deep infill on the valley side.
    for x, y, z in pins.copy():
        if (y == 88 and x > -23) or (y == 82 and x > 42) or (y == 80 and z < -50):
            pins.remove((x, y, z))


def sculpt(m, w, pins):
    """Third cut. Return the pool underside towards the rocks and open the west sight line."""
    p, b = m.put, m.box
    m.part = "18 · Swept soffits"
    platform = w["floor"] | w["terrace"]
    # Chamfered belly in three steps, overlapping the inner edges instead of vertical stilts.
    for depth, y in ((2, 81), (5, 80), (9, 79)):
        t = inset(platform, depth)
        for x, z in sorted(t):
            if z < 9 or x < 13 or x + z < 43 - depth:
                continue
            if (x, y, z) not in m.cells:
                mat = ivory if (x, z) in rim(t) else (pale if depth == 9 else bone)
                p(x, y, z, mat)
    # The underside of the private sitting bay curves up before the north cliff.
    for depth, y in ((4, 87), (7, 86), (10, 85)):
        t = inset(w["petal"], depth)
        for x, z in sorted(t):
            if z < 3 or x > -14:
                continue
            if (x, y, z) not in m.cells:
                p(x, y, z, ivory if (x, z) in rim(t) else pale)
    for x, z in sorted(rim(w["pool"])):
        p(x, 81, z, ice if (x, z + 1) not in w["pool"] else ivory)
        p(x, 80, z, ivory)
    # A narrow optical edge on the seaward side masks the cyan bed.
    for x, z in sorted(w["pool"]):
        if (x, z + 1) not in w["pool"]:
            p(x, 82, z, "cyan_stained_glass")
    m.part = "19 · Interior joinery"
    # Glass lintels over open sliders have no dark stubs.
    for shape, base in (("glazing", 82), ("suite", 88)):
        for x, z in sorted(rim(w[shape])):
            if (x, base + 1, z) not in m.cells:
                for y in range(base + 5, base + 15):
                    if m.cells.get((x, y, z), ("", None))[1] == metal and m.cells.get(
                        (x, y + 1, z), ("", None)
                    )[1] in (metal, glass):
                        p(x, y, z, glass)
    # A freestanding limestone media wall has a shallow console and two lit end reveals.
    b(10, 83, -14, 16, 83, -14, slab("dark_oak"))
    for x in (9, 17):
        b(x, 83, -13, x, 88, -13, pale)
        b(x, 84, -14, x, 86, -14, linen)
        b(x, 84, -13, x, 86, -13, gold)
    # A staggered library facing the stair landing and a basin with mirror.
    b(-16, 90, -13, -12, 92, -13, "spruce_planks")
    for x in (-16, -12):
        b(x, 90, -13, x, 92, -13, walnut)
    b(-20, 90, -14, -18, 90, -14, slab("smooth_quartz"))
    p(-19, 90, -14, ice)
    b(-20, 91, -16, -18, 91, -16, gold)
    # Floor-guided night lighting at the garage, kitchen and the six treads.
    for x, z, y in (
        (15, -38, 80),
        (26, -31, 80),
        (39, -44, 80),
        (31, 1, 82),
        (13, 12, 82),
        (17, 17, 82),
        (26, 17, 82),
        (34, 10, 82),
        (46, 13, 82),
        (51, 9, 82),
        (-23, 6, 88),
        (-11, -9, 88),
    ):
        if (x, y, z) in m.cells and (x, y + 1, z) not in m.cells and (x, y - 1, z) not in m.cells:
            p(x, y - 1, z, gold)
            p(x, y, z, linen)
    m.part = "20 · Terraced coastal garden"
    # Low, salt-pruned foliage on the land side and a smaller cluster near the sun beds.
    for a, c, r, d in ((48, -1, 6, 3), (55, 7, 3, 3), (34, 14, 3, 2), (11, 15, 2, 3)):
        zone = oval(a, c, r, d, -0.24) & inset(platform) - w["glazing"] - w["pool"]
        for x, z in sorted(zone):
            if (x, 83, z) in m.cells or (x, 84, z) in m.cells:
                continue
            if (x, z) in rim(zone):
                p(x, 83, z, slab("smooth_sandstone"))
            else:
                p(x, 83, z, "green_concrete")
                if (x + 2 * z) % 5 <= 1:
                    p(x, 84, z, "green_concrete")
    # A split crown and an asymmetrical second palm on the southern lookout.
    for x, z in sorted(oval(56, 5, 5, 2, 0.25)):
        p(x, 91, z, "green_concrete")
        if x < 56 and z == 5:
            p(x, 92, z, "green_concrete")
    b(48, 83, -1, 48, 87, -1, walnut)
    b(47, 87, -1, 47, 89, -1, walnut)
    for x, z in sorted(oval(47, -1, 4, 2, 0.36)):
        if (x, 89, z) not in m.cells:
            p(x, 89, z, "green_concrete")
        if (x - 47) ** 2 + (z + 1) ** 2 <= 4 and (x, z) != (46, -2):
            p(x, 90, z, "green_concrete")


if __name__ == "__main__":
    house(sys.argv[1], int(sys.argv[2]))
