"""Metric, component-based construction for a five-aisle pointed-arch basilica."""

from math import atan2, ceil, cos, floor, hypot, pi, sin, sqrt

from .atelier import Layout, Masonry
from .blueprint import Blueprint
from .geometry import beam

ASHLAR = "smooth_sandstone"
SHADE = "cut_sandstone"
MOULD = "quartz_block"
SUN = "smooth_quartz"
GILT = "gold_block"
RECESS = "brown_concrete"
LEAD = "gray_concrete"
IRON = "black_concrete"
SLATE = "light_gray_concrete"
BLUE = "lapis_block"
WINDOW = "blue_concrete"
SKY = "light_blue_concrete"
RED = "red_concrete"


def pointed(u: float) -> float:
    """Two circular arcs meeting at a pointed apex, normalized to the opening."""
    return sqrt(max(0, 1 - (abs(u) + 0.5) ** 2 / 2.25)) * 1.06066


def rosette(plot, diameter: int, ribs: int, ornate: bool) -> None:
    """Concentric panes, a stone rim, ironwork and alternating radial medallions."""
    r = diameter / 2
    for i in range(-ceil(r) - 2, ceil(r) + 3):
        for j in range(-ceil(r) - 2, ceil(r) + 3):
            x = i + 0.5 if diameter % 2 == 0 else i
            radius = hypot(x, j)
            angle = atan2(j, x)
            if radius > r + 1.8:
                continue
            if radius > r:
                plot(i, j, 1, MOULD if radius < r + 0.95 else SHADE)
                continue
            if not ornate:
                plot(i, j, 0, BLUE)
                continue
            section = angle * ribs / (2 * pi)
            inner = radius < 0.55 * r
            phase = section / 2 if inner else section
            spoke = abs(phase - round(phase)) * 2 * pi * radius * (2 if inner else 1) / ribs
            block = WINDOW if cos(section * pi) > 0 else BLUE
            if abs(radius - r * 0.75) < 0.6:
                block = RED if round(section) % 2 == 0 else SKY
            if radius < 1.05:
                block = GILT
            elif radius <= 1.75 or abs(radius - 0.53 * r) < 0.34 or spoke < 0.26:
                block = MOULD if radius < 0.65 * r else SHADE
            plot(i, j, int(block in {MOULD, SHADE, GILT}), block)


class Cathedral(Masonry):
    def __init__(self, layout: Layout, *, ornate: bool = True):
        super().__init__(layout)
        self.ornate = ornate
        self.s = layout.scale
        self.vault, self.ridge, self.parapet, self.tower = layout.levels
        self.front = 2 + round((self.w - layout.survey.front_width * self.s) / 2)
        self.inner, self.outer, self.aisle = layout.axes
        self.start, self.end = layout.transept
        self.centre = (self.start + self.end) // 2
        self.east = layout.choir[-1]
        self.sill = self.m(10.5)
        self.deck = self.m(16)
        self.shoulder = self.m(20)
        self.wall = max(2, self.aisle - self.m(3))
        self.bell_depth = layout.bays[2] + self.m(2)
        self.pier = self.inner - 1

    def m(self, metres: float) -> int:
        return round(metres * self.s)

    def column(self, x, y0, y1, z, material=ASHLAR):
        for y in range(y0, y1 + 1):
            self.put(x, y, z, material)

    def arc(self, p, q, spring, rise, block=MOULD):
        # Sample the apex explicitly, then stitch each span with the existing six-face beam.
        x0, z0 = p
        x1, z1 = q
        n = 2 * max(abs(x1 - x0), abs(z1 - z0), 2)
        prev = None
        for i in range(n + 1):
            t = i / n
            point = (
                round(x0 + (x1 - x0) * t),
                spring + round(rise * pointed(2 * t - 1)),
                round(z0 + (z1 - z0) * t),
            )
            if prev is not None:
                self.line(prev, point, block)
            prev = point

    def pave(self):
        self.begin("floor")
        for z in range(self.d):
            extension = max(0, z - self.east)
            limit = self.wall if z > self.bell_depth else self.front
            if self.start <= z <= self.end:
                limit = 1
            for x in range(limit, int(self.mid) + 1):
                radius = hypot(
                    (self.mid - x) / (self.mid - self.wall + 1),
                    extension / (self.d - 1 - self.east),
                )
                if extension and radius > 1.015:
                    continue
                border = x in (self.inner + 1, self.outer, self.aisle) or z in (
                    self.start,
                    self.end,
                )
                stone = "stone_bricks" if border else SLATE if (x // 3 + z // 3) % 2 else "stone"
                self.put(x, 0, z, stone)

    def bay_wall(self, x, a, b, y0, y1):
        centre = (a + b) / 2
        half = (b - a) / 2
        for z in range(a, b + 1):
            u = abs(z - centre)
            for y in range(y0, y1 + 1):
                rel = (y - y0) / (y1 - y0)
                inside = u <= half - 1 and 0.13 < rel < 0.64 + 0.33 * pointed(u / (half - 0.7))
                block = ASHLAR
                if inside:
                    block = LEAD if (z + y) % 7 else BLUE
                    if u < 0.62 or 0.6 < rel < 0.67:
                        block = SHADE
                    elif rel > 0.71 and u < 1.6:
                        block = WINDOW
                if rel in (0, 1):
                    block = MOULD
                self.put(x, y, z, block)
            if z in (a, b):
                self.column(x - 1, y0, y1 + 1, z, SHADE)
            if u < half:
                self.put(x - 1, y0 + 1, z, MOULD)
        self.arc((x - 1, a), (x - 1, b), y0 + round((y1 - y0) * 0.63), round((y1 - y0) * 0.34))

    def aisles(self):
        self.begin("nave/aisles")
        for segments in [self.layout.bays, self.layout.choir]:
            for a, b in zip(segments, segments[1:]):
                if b <= self.layout.bays[2]:
                    continue
                self.bay_wall(self.inner, a, b, self.shoulder, self.vault)
                self.bay_wall(self.wall, a, b, 1, self.sill)
                self.bay_wall(self.outer, a, b, self.sill, self.deck)
                for z in range(a, b + 1):
                    for x in range(self.wall, self.inner + 1):
                        if x < self.outer:
                            eave = self.sill + round((x - self.wall) * 0.36)
                        else:
                            eave = self.deck + round((x - self.outer) * 0.40)
                        self.column(x, eave, eave + 1, z, LEAD)
                        if x >= self.outer:
                            self.put(x, self.sill, z, SLATE)
                    self.column(self.inner, self.deck, self.shoulder, z, ASHLAR)
                    self.put(self.inner - 1, self.vault, z, MOULD)

    def web(self, a: int, b: int) -> None:
        """Intersect two pointed barrels above one bay, preserving the ribs below."""
        heights = {}
        for x in range(self.inner + 1, int(self.mid) + 1):
            transverse = pointed((self.mid - x) / (self.mid - self.inner))
            for z in range(a, b + 1):
                along = pointed((2 * z - a - b) / (b - a))
                rise = (self.vault - self.shoulder) * max(transverse, along)
                heights[x, z] = self.shoulder + round(rise) + 1
        for (x, z), y in heights.items():
            # Fill only upward at stair steps to keep the soffit height.
            upper = max(
                y, *(heights.get(q, y) for q in ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)))
            )
            self.column(x, y, upper, z, ASHLAR)

    def ribs(self):
        self.begin("nave/ribs")
        mid = int(self.mid)
        for segments in [self.layout.bays, self.layout.choir]:
            for z in segments[1:] if segments[0] == 0 else segments:
                for x in (self.inner, self.outer, self.aisle):
                    h = self.vault if x == self.inner else self.sill
                    self.column(x, 1, h, z)
                    for y in range(1, h + 1):
                        if y <= self.m(6.5) or y in (self.sill, self.deck, self.shoulder):
                            for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                                self.put(x + i, y, z + j, MOULD if y in (1, self.m(6.5)) else SHADE)
                # The outer supports divide side chapels. They are not a third
                # continuous, freestanding arcade along each side of the nave.
                if self.bell_depth < z < self.start or self.end < z < self.east:
                    for x in range(self.wall + 1, self.aisle):
                        self.column(x, 1, self.sill, z, ASHLAR)
                        self.put(x, self.m(6.5), z, MOULD)
                self.arc((self.inner, z), (self.outer, z), self.m(6.5), self.m(4))
                self.arc((self.outer, z), (self.aisle, z), self.m(6.5), self.m(3.6))
            for a, b in zip(segments, segments[1:]):
                if not a:
                    continue
                self.web(a, b)
                for x in (self.inner, self.outer, self.aisle):
                    self.arc((x, a), (x, b), self.m(6.5), self.sill - self.m(6.5))
                self.arc((self.inner, a), (self.inner, b), self.m(14), self.m(4))
                self.column(self.inner, self.sill, self.m(14), (a + b) // 2, MOULD)
                self.arc((self.inner, a), (self.inner, (a + b) // 2), self.m(14), self.m(3), SHADE)
                self.arc((self.inner, (a + b) // 2), (self.inner, b), self.m(14), self.m(3), SHADE)
            for i in range(0, len(segments) - 2, 2):
                a, m, b = segments[i : i + 3]
                for z in (a, m, b):
                    if z == 0:
                        continue
                    last = None
                    for u in range(self.inner, mid + 1):
                        t = (u - self.inner) / (self.mid - self.inner)
                        y = self.shoulder + round((self.vault - self.shoulder) * pointed(1 - t))
                        p = (u, y, round(z + (m - z) * t))
                        if u > self.inner:
                            self.line(last, p, MOULD)
                        last = p
                self.put(mid, self.vault, m, GILT)
        self.web(self.start, self.end)
        for z in (self.start, self.end):
            self.arc(
                (self.inner, z),
                (self.w - 1 - self.inner, z),
                self.shoulder,
                self.vault - self.shoulder,
            )
            # Mirror the two diagonal crossing ribs about the nave axis.
            last = None
            for x in range(self.inner, int(self.mid) + 1):
                t = (x - self.inner) / (int(self.mid) - self.inner)
                y = self.shoulder + round((self.vault - self.shoulder) * pointed(1 - t))
                p = (x, y, round(z + (self.centre - z) * t))
                if last:
                    self.line(last, p, MOULD)
                last = p
        self.put(mid, self.vault, self.centre, GILT)
        for z in range(self.layout.bays[1], self.east + 1):
            if not self.start < z < self.end:
                self.put(mid, self.vault, z, SHADE)

    def flyer(self, x, z, u, v):
        # A sloped cap with a curved intrados, carried by a stepped pier.
        top = self.m(21)
        for dx in range(-1, 2):
            for dz in range(-1, 2):
                self.column(
                    x + dx, 1, top - (1 if dx or dz else 0), z + dz, MOULD if dx and dz else SHADE
                )
        for y in (self.m(9.9), top - 5, top - 1):
            for dx, dz in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                self.put(x + dx, y, z + dz, MOULD)
        for y in range(top, top + self.m(4)):
            self.put(x, y, z, SUN if y % 3 else SHADE)
            if y < top + 3:
                for i in (-1, 1):
                    self.put(x + i, y, z, MOULD)
        points = list(beam((x, 0, z), (u, 0, v)))
        prev = top
        for i, (j, _, k) in enumerate(points):
            t = i / (len(points) - 1)
            heel = self.m(16)
            y = round(heel + (self.vault - 5 - heel) * sqrt(t))
            low = min(prev, y - 1 - round(4 * (1 - t) ** 9))
            self.column(j, low, y, k, ASHLAR)
            self.put(j, y + 1, k, MOULD)
            self.put(j, low, k, SHADE)
            prev = y + 1

    def flyers(self):
        self.begin("nave/flyers")
        for z in (*self.layout.bays[3:-1], *self.layout.choir[1:]):
            self.flyer(max(2, self.wall - 2), z, self.inner, z)

    def apse(self):
        self.begin("east/apse")
        mid = self.mid
        span = self.d - 1 - self.east
        for x in range(int(mid) + 1):
            for z in range(self.east, self.d):
                u = mid - x
                dz = z - self.east
                angle = atan2(dz / span, u / (mid - self.wall))
                bay = angle * 14 / pi
                stone = MOULD if abs(bay - round(bay)) < 0.13 else ASHLAR

                def radius(a, b):
                    return (1 - hypot(u / a, dz / b)) * min(a, b)

                r = radius(mid - self.wall, span)
                if r < -0.2:
                    continue
                outer = radius(mid - self.outer, span * 0.58)
                inner = radius(mid - self.inner, span * 0.32)
                if r < 1.5:
                    self.column(x, 1, self.sill, z, stone)
                    # Each east chapel has a pointed window and an individual gable.
                    u = abs(bay - round(bay)) * 2
                    tip = self.sill + round(self.m(3.2) * u)
                    self.column(x, self.sill, tip, z, ASHLAR)
                    self.put(x, tip + 1, z, MOULD)
                    if u > 0.24:
                        peak = self.sill - 3 + round(self.m(3) * pointed((1 - u) / 0.76))
                        self.column(x, 2, peak, z, LEAD)
                        self.put(x, peak, z, MOULD)
                        self.put(x, peak - 2, z, BLUE)
                        if u > 0.91:
                            self.column(x, 2, self.sill - 3, z, ASHLAR)
                if outer < 0.2:
                    y = self.sill + round(0.33 * r)
                    self.column(x, y, y + 1, z, LEAD)
                    if r < 1.5 and y + 1 >= tip:
                        self.put(x, y + 1, z, MOULD)
                elif outer < 1.6:
                    self.column(x, self.sill, self.deck, z, stone)
                if outer >= 0 and inner < 1.3:
                    self.put(x, self.sill, z, SLATE)
                    y = self.deck + round(outer * 0.42)
                    self.column(x, y, y + 1, z, LEAD)
                if -0.1 <= inner < 1.5:
                    self.column(x, self.deck, self.vault, z, stone)
                    if abs(bay - round(bay)) > 0.25:
                        self.column(x, self.shoulder + 2, self.vault - 4, z, LEAD)
                        self.put(x, self.vault - 6, z, BLUE)
                        self.put(x, self.shoulder + 5, z, SHADE)
                    self.put(x, self.vault - 1, z, MOULD)
                if inner >= -0.1:
                    y = self.vault + round((self.ridge - self.vault) * inner / (mid - self.inner))
                    self.column(x, y, min(self.ridge, y + 2), z, LEAD)
        self.begin("east/flyers")
        for i in range(3):
            theta = (i + 0.5) * pi / 6
            x = max(2, round(mid - (mid - self.wall + 1) * cos(theta)))
            z = min(self.d - 3, round(self.east + (span - 1) * sin(theta)))
            u = round(mid - (mid - self.inner) * cos(theta))
            v = round(self.east + span * 0.32 * sin(theta))
            self.flyer(x, z, u, v)
            self.column(u, 1, self.vault, v, MOULD)
            self.column(round((x + u) / 2), 1, self.sill, round((z + v) / 2), ASHLAR)
            self.line((u, self.vault - 1, v), (int(mid), self.vault, self.east), MOULD)

    def transept(self):
        self.begin("cross/transept")
        a, b = self.start, self.end
        mid = self.centre
        for z in range(a, b + 1):
            t = abs((z - mid) / ((b - a) / 2))
            top = self.vault + round((self.ridge - self.vault) * (1 - t))
            for y in range(1, top + 1):
                if y < self.m(6) and abs(z - mid) < self.m(2):
                    continue
                stone = ASHLAR
                if self.sill <= y < self.shoulder - 3 and z % 3 and a + 1 < z < b - 1:
                    stone = LEAD
                if self.vault + 1 <= y < top - 2 and z % 3 != 0:
                    stone = SHADE
                self.put(2, y, z, stone)
                if y in (self.sill - 1, self.shoulder - 3, self.vault, top):
                    self.put(1, y, z, MOULD)
            if z in (a, b):
                for x in range(3):
                    self.column(x, 0, self.vault + 3, z, SHADE if x else MOULD)
                    self.column(x, 0, self.sill, z + (1 if z == a else -1), ASHLAR)
                self.column(1, self.vault + 4, self.vault + 9, z, SUN)
            if z % 3 == 0:
                self.put(1, top + 1, z, MOULD)
        for z in (a, b):
            for x in range(2, self.inner + 1):
                self.column(x, self.sill, self.vault, z, ASHLAR)
                if 4 < x < self.inner - 2 and x % 4:
                    self.column(x, self.shoulder + 1, self.vault - 4, z, LEAD)
                self.put(x, self.vault, z - 1 if z == a else z + 1, MOULD)
            self.arc((2, z), (self.inner, z), self.sill - 6, 6)
        for k in range(3):
            self.arc(
                (1, mid - 5 - k),
                (1, mid + 5 + k),
                self.m(5),
                self.m(5) + k,
                SHADE if k % 2 else MOULD,
            )

        def window(i, j, relief, block):
            self.put(1, self.m(25) + j, mid + i, block)
            if relief:
                self.put(0, self.m(25) + j, mid + i, block)

        rosette(window, round(self.s * self.layout.survey.side_rose), 20, self.ornate)
        # Projecting string course, secondary oculus and openwork triangular gable.
        for z in range(a, b + 1):
            self.put(1, self.vault, z, MOULD)
            self.put(0, self.vault, z, ASHLAR)
            if z % 2:
                self.put(0, self.vault + 1, z, MOULD)
            self.put(0, self.vault + 2, z, SHADE)
            dz = abs(z - mid)
            cap = self.ridge - round((self.ridge - self.vault) * dz / ((b - a) / 2))
            self.column(1, cap - 1, cap, z, MOULD)
            if dz > self.m(3.6):
                continue
            for j in range(-self.m(3), self.m(3) + 1):
                r = hypot(z - mid, j)
                if r > self.m(3.1):
                    continue
                y = self.vault + self.m(4) + j
                if y < cap:
                    outline = r > self.m(3.1) - 1 or r < 1
                    block = SHADE if dz == abs(j) else LEAD
                    self.put(1, y, z, MOULD if outline else block)
        for z in (a, b):
            for dz in (-1, 1):
                self.column(1, self.vault - 2, self.vault + 5, z + dz, MOULD)
            self.column(1, self.vault + 6, self.ridge - 1, z, SHADE)
            self.put(1, self.ridge, z, SUN)
        for z in range(mid - 6, mid + 7):
            peak = self.m(15.2) - abs(z - mid) * 2
            self.column(1, peak - 1, peak, z, SHADE)
            self.put(0, peak, z, MOULD)
            if abs(z - mid) <= 3:
                self.column(2, 1, self.m(5), z, RECESS)
                if z == mid:
                    self.column(1, 1, self.m(5), z, MOULD)

    def roof(self):
        self.begin("cross/roof")
        for x in range(2, int(self.mid) + 1):
            for z in range(self.m(5), self.east + 1):
                u = (x - self.inner + 1) / (self.mid - self.inner + 1)
                v = 1 - abs(z - self.centre) / ((self.end - self.start) / 2 + 1)
                t = max(u, v)
                if t < 0:
                    continue
                y = self.vault + round((self.ridge - self.vault) * t)
                self.column(x, y, y + 2, z, LEAD)
                if y >= self.ridge - 1:
                    self.put(x, y + 2, z, SLATE)
                    if (z % 3 == 0 and u > v) or (x % 3 == 0 and u <= v):
                        self.put(x, y + 3, z, LEAD)
                if x == self.inner + 1 and z % 9 in (2, 3, 4) and v < 0:
                    self.column(x, y + 1, y + 3, z, SLATE if z % 9 != 3 else IRON)
                    self.put(x, y + 4, z, LEAD)
                if z in (self.centre - 1, self.centre + 1) and x < self.inner:
                    self.put(x, y + 2, z, SLATE)
        self.column(2, self.ridge + 1, self.ridge + 6, self.centre, MOULD)
        self.line((2, self.ridge + 4, self.centre - 1), (2, self.ridge + 4, self.centre + 1), MOULD)

    def spire(self):
        self.begin("cross/spire")
        mid = self.mid
        z0 = self.centre
        drum = self.m(54)
        needle = self.m(64)
        for y in range(self.ridge - 9, self.h):
            if y < drum:
                r = self.m(5.5) - max(0, y - self.ridge - 1) * 0.22
            elif y < needle:
                r = self.m(3.7) - 0.1 * (y - drum)
            else:
                r = max(0.65, self.m(3.2) * ((self.h - y) / (self.h - needle)) ** 1.3)
            for x in range(max(0, floor(mid - r)), int(mid) + 1):
                for j in range(-ceil(r), ceil(r) + 1):
                    a, b = mid - x, abs(j)
                    dist = max(a, b, (a + b) * 0.7071)
                    if dist > r:
                        continue
                    block = LEAD
                    if y in (drum - 1, needle - 1, self.ridge + 2):
                        block = SLATE
                    elif self.ridge + 3 < y < needle and dist > r - 1.3:
                        block = IRON if min(a, b) > 0.7 and abs(a - b) > 1 else SLATE
                    if y >= self.h - 3:
                        block = GILT
                    self.put(x, y, z0 + j, block)
        for sign in (-1, 1):
            self.put(int(mid), self.h - 4, z0 + sign, GILT)
            for i in range(4):
                off = self.m(7) - i * 2
                y = self.ridge - self.m(5) + 3 * i + 2
                x = round(mid) - off
                z = z0 + sign * off
                self.column(x, y - 9, y + 1, z, LEAD)
                self.column(x, y + 2, y + 4, z, "cyan_concrete")
                self.put(x, y + 5, z, SLATE)
            for x, j in ((int(mid) - 5, 2), (int(mid) - 2, 5)):
                self.column(x, self.ridge - 2, needle - 4, z0 + sign * j, LEAD)
                self.put(x, needle - 3, z0 + sign * j, SLATE)

    def towers(self):
        self.begin("west/towers")
        a, b = self.front, self.pier
        t = self.tower
        z1 = self.bell_depth
        for y in range(1, t):
            for pos in range(a, b + 1):

                def tone(u, v):
                    between = (u - v / 2) / v
                    rel = abs(abs(between) - 0.18)
                    if y < self.parapet:
                        return (
                            LEAD if self.sill + 1 < y < self.shoulder + 8 and rel < 0.10 else ASHLAR
                        )
                    f = (y - self.parapet) / (t - self.parapet)
                    if 0.055 < f < 0.68 + 0.125 * pointed(rel / 0.125) and rel < 0.125:
                        return IRON if y % 4 else LEAD
                    if rel < 0.17 and f < 0.86:
                        return SHADE
                    return MOULD if f > 0.9 else ASHLAR

                for z in (4, z1 - 1):
                    # The western vestibules must open into the aisles behind the towers.
                    delta = abs(pos - (a + b) / 2)
                    if delta < (b - a) * 0.29 and y < self.m(6.5):
                        continue
                    block = tone(pos - a, b - a)
                    if y >= self.parapet or z == z1 - 1:
                        self.put(pos, y, z, block)
                        if y >= self.parapet and block not in (IRON, LEAD):
                            self.put(pos, y, z + (-1 if z == 4 else 1), block)
            for z in range(4, z1):
                block = tone(z - 4, z1 - 5)
                for x in (a, b):
                    if x == b and abs(z - (4 + z1) / 2) < self.m(2.7) and y < self.m(6.5):
                        continue
                    self.put(x, y, z, block)
                    if y >= self.parapet and block not in (IRON, LEAD):
                        self.put(x + (-1 if x == a else 1), y, z, block)
                if y in (self.sill, self.shoulder, self.m(35), self.parapet - 1, t - 4, t - 2):
                    self.put(a - 1, y, z, MOULD)
        for wall_z in (z1 - 2, z1):
            lo, hi = round(a + 0.21 * (b - a)), round(a + 0.79 * (b - a))
            self.arc((lo, wall_z), (hi, wall_z), self.m(6.5), self.m(4))
            for x in (lo, hi):
                self.column(x, 1, self.m(6.5), wall_z, MOULD)
        for x in range(a, b + 1):
            for z in range(3, z1 + 1):
                self.put(x, t - 3, z, LEAD)
                if x in (a, b) or z in (3, z1):
                    self.put(x, t - 2, z, SHADE)
                    self.put(x, t - 1, z, MOULD)
                if x in (a + 1, b - 1) or z in (4, z1 - 1):
                    self.put(x, t - 4, z, MOULD)
            for y in (t - 4, t - 2, t - 1):
                self.put(x, y, 2, MOULD if y != t - 2 or x % 2 else SHADE)
        for x in (a, b):
            for z in (3, z1):
                for y in range(1, t):
                    reach = 3 if y < self.m(21) else 2 if y < self.parapet else 1
                    if y in (self.sill, self.shoulder, self.m(35), self.parapet - 1, t - 4):
                        reach = min(3, reach + 1)
                    left = MOULD if y % 9 == 0 else ASHLAR
                    for i in range(-1, 2):
                        self.column(x + i, y, y, z, SHADE)
                        self.put(x, y, z + i, MOULD)
                    for i in range(1, reach + 1):
                        self.put(x, y, z - i, left)
                        self.put(max(a - 2, x - i), y, z, SHADE if i < reach else MOULD)
                    if y > self.parapet:
                        self.put(x + 1, y, z - 1, SHADE)
                        self.put(x - 1, y, z - 1, SHADE)
        for z in (3, z1):
            for i in range(a, b + 1):
                for y in (self.parapet - 1, t - 5, t - 4):
                    self.put(i, y, z, MOULD)
                    if i % 2:
                        self.put(i, y - 1, z, SHADE)
                if z == z1:
                    for y in (self.m(34), self.m(35)):
                        self.put(i, y, z, MOULD)
                    self.column(
                        i, self.m(35) + 1, self.parapet - 3, z, ASHLAR if i % 3 == 0 else LEAD
                    )
        # Double lancets, blind arches and a stone walkway below the belfry.
        for i in range(2):
            z = round(4 + (z1 - 4) * (0.31 + 0.38 * i))
            radius = round((z1 - 4) * 0.155)
            for bottom, spring, peak in ((2, 9, 14), (22, 28, 32), (36, 39, 42)):
                lo, base, top = map(self.m, (bottom, spring, peak))
                for j in range(-radius, radius + 1):
                    y = base + round((top - base) * pointed(j / radius))
                    self.column(a, lo, y, z + j, LEAD if j else SHADE)
                    self.put(a - 1, lo, z + j, MOULD)
                self.arc((a - 1, z - radius), (a - 1, z + radius), base, top - base)
                for edge in (-radius, radius):
                    self.column(a - 1, lo, base, z + edge, MOULD)
        # Each belfry has two recessed louvred lancets on each side.
        mid = (a + b) / 2
        for c in (round(mid - 0.18 * (b - a)), round(mid + 0.18 * (b - a))):
            k = max(2, round((b - a) * 0.14))
            spring = self.parapet + round((t - self.parapet) * 0.65)
            for z in (2, z1):
                for i in (c - k, c + k):
                    self.column(i, self.parapet, spring, z, MOULD)
                self.arc((c - k, z), (c + k, z), spring, self.m(4.6), MOULD)
                self.arc(
                    (c - k - 1, z + int(z == 2)),
                    (c + k + 1, z + int(z == 2)),
                    spring,
                    self.m(5.6),
                    SHADE,
                )
        for z in (4 + round((z1 - 4) * 0.32), 4 + round((z1 - 4) * 0.68)):
            k = max(2, round((z1 - 4) * 0.14))
            self.arc((a - 2, z - k), (a - 2, z + k), spring, self.m(4.6), MOULD)
            for j in (-k, k):
                self.column(a - 2, self.parapet, spring, z + j, MOULD)

    def portals(self):
        self.begin("west/portals")
        trim = []
        side = (self.front + self.pier) / 2
        for x in range(self.front, int(self.mid) + 1):
            centre = side if x < self.pier else self.mid
            lateral = centre == side
            distance = abs(x - centre)
            radius = (self.pier - self.front) / 2 - 1 if lateral else self.mid - self.pier - 0.4
            edge = self.m(13.6 if lateral else 14.9)
            spring = self.m(6.1)
            for y in range(1, self.m(16.3) + 1):
                if distance <= radius * 0.42 and y < spring:
                    if distance > radius * 0.27 or y >= spring - 2:
                        self.put(x, y, 4, RECESS if y % 4 else IRON)
                    elif y >= 4:
                        self.put(x, y, 5, RECESS)
                    if distance < 0.9 and radius > 5.5:
                        self.put(x, y, 4, MOULD if y in (1, spring - 1) else SHADE)
                    continue
                ring = 0
                for j in range(5):
                    if (
                        radius > j
                        and distance <= radius - j
                        and y <= spring + (edge - j - spring) * pointed(distance / (radius - j))
                    ):
                        ring = j + 1
                z = min(5, 1 + ring)
                block = (ASHLAR, MOULD, SHADE, ASHLAR, "sandstone", SHADE)[ring]
                if ring == 5 and y in (spring + 1, spring + 4, spring + 7):
                    block = MOULD
                if ring == 5 and y > spring and (x + y) % 3 == 0:
                    block = "sandstone"
                if ring in (2, 4) and y > spring and (x + y) % 2 == 0:
                    block = "stone"
                for k in range(z, 6):
                    self.put(x, y, k, block if k == z else SHADE)
                if 0 < ring < 5 and y == spring:
                    self.put(x, y, z - 1, MOULD)
            if self.ornate and distance < radius - 0.7:
                peak = round(self.m(15.8) - (distance * 0.9))
                self.put(x, peak, 0, MOULD)
                self.put(x, peak, 1, SHADE)
                trim.append((x, peak, 1))
        self.anchor_trim(trim, 4, SHADE)
        for x in (self.front, self.pier):
            for y in range(1, self.m(16.5)):
                self.put(x, y, 0, MOULD if y % 7 == 0 else ASHLAR)
                if self.m(6) <= y <= self.m(10.5):
                    self.put(x, y, 0, SHADE if y % 5 else MOULD)
            self.put(x, self.m(10.5) + 1, 0, MOULD)

    def kings(self):
        self.begin("west/kings")
        base, top = self.m(16.5), self.m(20.1)
        for x in range(self.front, int(self.mid) + 1):
            self.column(x, base - 1, top + 2, 3, SHADE)
            self.column(x, base, top, 2, RECESS)
            for y in (base - 1, base, top, top + 1, top + 3):
                for z in range(1, 4):
                    self.put(x, y, z, MOULD if y in (top + 1, base) else ASHLAR)
            if x % 2 == 0:
                self.put(x, top + 2, 1, SHADE)
        for i in range(14):
            x = round(self.front + (i + 0.5) * (self.w / 2 - self.front) / 14)
            self.column(x, base + 1, top - 1, 1, ASHLAR)
            self.put(x, top - 2, 0, MOULD)
            self.put(x, top - 1, 1, SHADE)
            self.put(x, base + 1, 0, MOULD)

    def rose(self):
        self.begin("west/rose")
        centre = self.m(self.layout.survey.rose_height)
        edge = self.m(35)
        for x in range(self.front, int(self.mid) + 1):
            self.column(x, self.m(20.1) + 2, edge, 4, ASHLAR)
            for y in (edge, edge - 1):
                self.line((x, y, 1), (x, y, 4), MOULD if y == edge else SHADE)

        def window(i, j, k, block):
            x = int(self.mid) + 1 + i
            self.put(x, centre + j, 3, block)
            if k:
                self.put(x, centre + j, 2, block)

        diameter = 2 * round(self.layout.survey.rose * self.s / 2)
        rosette(window, diameter, 24, self.ornate)
        centrex = (self.front + self.pier) // 2
        sill = self.m(21.4)
        for c in (centrex - self.m(2.4), centrex + self.m(2.4)):
            k = max(2, self.m(1.75))
            for i in range(-k, k + 1):
                h = round(self.m(26) + self.m(2.8) * pointed(i / k))
                self.column(c + i, sill, h, 3, IRON if i % 3 else LEAD)
                self.column(c + i, h, h + 1, 2, MOULD)
            self.arc((c - k, 2), (c + k, 2), self.m(26), self.m(3), MOULD)
        self.arc((self.front + 2, 2), (self.pier - 2, 2), self.m(26), self.m(7.5), MOULD)
        for i in range(-3, 4):
            for j in range(-3, 4):
                r = hypot(i, j)
                if r <= 3.1:
                    self.put(
                        centrex + i,
                        self.m(30) + j,
                        3,
                        MOULD if r >= 2.1 else SHADE if i * j else SLATE,
                    )
        for x in (self.front, self.pier):
            self.column(x, sill, edge, 1, ASHLAR)
            for y in (sill, self.m(27), edge - 1):
                self.put(x, y, 0, MOULD)
                self.put(x + 1, y, 1, MOULD)

    def gallery(self):
        self.begin("west/gallery")
        base, top = self.m(35), self.parapet
        for x in range(self.front, int(self.mid) + 1):
            for z in range(1, 6):
                self.put(x, top - 2, z, SHADE if z == 1 else "stone")
                self.put(x, top - 1, z, MOULD)
            if x < self.pier:
                self.column(x, base, top - 2, 5, LEAD)
            if x % 2 == 0:
                self.put(x, top, 2, MOULD)
            self.put(x, top + 1, 2, SHADE)
        for a, b, count in ((self.front, self.pier, 6), (self.pier, self.w - 1 - self.pier, 8)):
            for i in range(count):
                lo = round(a + (b - a) * i / count)
                hi = round(a + (b - a) * (i + 1) / count)
                for x in (lo, hi):
                    self.column(x, base, top - 4, 2, MOULD)
                    self.put(x, base + 1, 1, SHADE)
                    self.put(x, top - 6, 1, SHADE)
                self.arc((lo, 2), (hi, 2), top - 6, 4, MOULD)
                self.arc((lo, 3), (hi, 3), top - 7, 5, SHADE)
        for x in (self.pier, self.front):
            self.column(x, base, top + 2, 1, ASHLAR)
            self.column(x, base, top, 0, SHADE)

    def construct(self, name: str) -> tuple[Blueprint, dict]:
        self.pave()
        self.aisles()
        self.ribs()
        self.flyers()
        self.apse()
        self.transept()
        self.roof()
        self.spire()
        self.towers()
        self.portals()
        self.kings()
        self.rose()
        self.gallery()
        return self.finish(name)
