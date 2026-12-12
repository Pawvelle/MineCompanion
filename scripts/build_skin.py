"""Original companion pixel sheets. Run python -m scripts.build_skin."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from desktop.skins import ASSETS, parts

ENTITY = (
    ASSETS.parents[1] / "client-mod/src/main/resources/assets/minecompanion_client/textures/entity"
)
# Pearl bob, rose barrette, ink-blue pleats and a gold clasp.
# Each row is in Minecraft UV order, viewed from outside. Dots leave the
# second layer transparent. The base is complete even with overlays disabled.
INK = {
    "A": "#FFFDFB",
    "B": "#F4DEE9",
    "C": "#D7C9DF",
    "D": "#B6A3BE",
    "E": "#917C99",
    "F": "#776480",
    "s": "#FFEADC",
    "t": "#F8D6CB",
    "p": "#FFAFB9",
    "x": "#312936",
    "W": "#FFFCF8",
    "w": "#EFE9F4",
    "v": "#CFC7DD",
    "n": "#282942",
    "k": "#393F62",
    "m": "#5D618E",
    "h": "#858BB9",
    "G": "#E8B97C",
    "g": "#FFDB90",
    "2": "#B96A85",
    "3": "#E182A3",
    "4": "#FFADC7",
}


def sheet(model: str) -> QImage:
    image = QImage(64, 64, QImage.Format.Format_RGBA8888)
    image.fill(Qt.GlobalColor.transparent)
    for name, part in parts(model).items():
        for outer in (False, True):
            for face, (x, y, w, h) in part.faces(outer).items():
                pattern = paint(name, face, w, h, outer)
                assert outer or all("." not in line for line in pattern)
                assert len(pattern) == h and all(len(line) == w for line in pattern)
                for j, line in enumerate(pattern):
                    for i, pixel in enumerate(line):
                        if pixel != ".":
                            image.setPixelColor(x + i, y + j, QColor(INK[pixel]))
    return image


def hair(face: str, outer: bool) -> list[str]:
    # From nape to forehead. A curved part ends one pixel to the right of centre.
    if face == "top":
        return [
            "CBAABBBC",
            "BBAAABBA",
            "AABCAAAA",
            "ABB.BAAB" if outer else "ABBDBAAB",
            "ABC.BBAA" if outer else "ABCDBBAA",
            "AABA.CBA" if outer else "AABADCBA",
            "ABABCBAA",
            "BAAACBAB",
        ]
    if face == "bottom":
        if outer:
            return ["........"] * 8
        return ["DEEEEEED", "EFFFFFFE"] + ["EFttttFE"] * 4 + ["EtsssstE", "DtsssstD"]
    if face == "front":
        if outer:
            return [
                "BAAACBAB",
                "AACBEAAA",
                "BBDE.DBC",
                "BD....DB",
                "A......A",
                "A......A",
                "C......C",
                "........",
            ]
        # The shadow below the fringe traces the notch even without the hat layer.
        return [
            "BAAACBAB",
            "AACBEAAA",
            "BBDEtDBC",
            "DtttsttD",
            "DsxssxsD",
            "CpxssxpC",
            "DtsssstD",
            "EtsssstE",
        ]
    if face == "back":
        rows = [
            "CBBBAABC",
            "BABACBAB",
            "AAABAAAB",
            "ABBACBAA",
            "BCAABCCB",
            "BDAACDBB",
            "CEBBDEBD",
            "EDCDEECD",
        ]
        if outer:
            rows[4:] = ["B.AAB.CB", "B.AAC.BB", "C.BB..B.", "..C...C."]
        return rows
    # Side locks taper at different heights. Only the left temple wears the clip.
    rows = [
        "BBABAAAC",
        "AAACBAAB",
        "AABAAAAA",
        "BBABABAA",
        "BAAABCAB",
        "BCDBBCAB",
        "CCEDDDBC",
        "DEFCCEED",
    ]
    if outer:
        rows[4:] = ["BAAAB.AB", "BC.BB.AB", ".C.BC.B.", "...C...."]
    if face == "left":
        rows[2:5] = ["A3B3AAAB", "BB2BABAA", "B3A3B.AB" if outer else "B3A3BCAB"]
        return rows
    return [row[::-1] for row in rows]


def dress(face: str, outer: bool) -> list[str]:
    if face == "front":
        if outer:
            return [
                "WW....WW",
                "wWW..WWw",
                ".44WW44.",
                ".43gg34.",
                ".23..32.",
                "..4..4..",
                "........",
                "knnnnnnk",
                "mhkmmkhm",
                ".hk..kh.",
                ".hk..kh.",
                ".hk..kh.",
            ]
        return [
            "WWwttwWW",
            "mWWwwWWm",
            "k44WW44k",
            "k43gg34k",
            "k23kk32k",
            "km4mm4mk",
            "nkkkkkkn",
            "knnnnnnk",
            "mhkmmkhm",
            "mhkmmkhm",
            "mhkmmkhm",
            "mhkmmkhm",
        ]
    if face == "back":
        if outer:
            return [
                "WWwwwwWW",
                "WWWWWWWW",
                ".wW44Ww.",
                "........",
                "........",
                "........",
                ".44..44.",
                ".433334.",
                "..3223..",
                "..4..4..",
                ".3....3.",
                "........",
            ]
        return [
            "WWwwwwWW",
            "WWWWWWWW",
            "mwW44Wwm",
            "kmwwwwmk",
            "kmmmmmmk",
            "kmmmmmmk",
            "n44kk44n",
            "n433334n",
            "mh3223hm",
            "mh4mm4hm",
            "m3kmmk3m",
            "mhkmmkhm",
        ]
    return [c * 4 for c in ("Ww.....nm..." if outer else "Wwkkkkknmmmm")]


def sleeve(outside: bool, w: int, outer: bool) -> list[str]:
    # Map the same lantern sleeve to both three- and four-pixel arm models.
    if outer:
        rows = [
            "wWWw",
            "WWWW",
            "WWWW",
            "wWWw",
            ".ww.",
            "....",
            "....",
            ".ww.",
            "wWWw",
            "kmmk",
            "....",
            "....",
        ]
    else:
        rows = [
            "wWWw",
            "WWWW",
            "WWWW",
            "wWWw",
            "vwwv",
            "vwwv",
            "wWWw",
            "wWWw",
            "wWWw",
            "kmmk",
            "n44n",
            "tsst",
        ]
    if outside:
        rows[8:10] = ["w44w", "k33k"]
    if w == 3:
        return [row[0] + row[1] + row[3] for row in rows]
    return rows


def skirt_and_shoes(face: str, outer: bool) -> list[str]:
    # Read from the outer seam to the inside of one leg.
    if face in ("front", "back"):
        if outer:
            return [
                ".hk.",
                "knkk",
                "WWwW",
                ".ww.",
                "....",
                "....",
                "....",
                "wWWv",
                "....",
                "Gkkn",
                "....",
                "....",
            ]
        return [
            "mhkm",
            "knkk",
            "WWwW",
            "vwwv",
            "DvvD",
            "wWWv",
            "wWWv",
            "wWWv",
            "vwwv",
            "Gkkn",
            "kmkn",
            "nnnn",
        ]
    # The strap meets the buckle at the toe. Minecraft unwraps opposite sides
    # in reverse directions, regardless of which leg the shoe belongs to.
    if outer:
        rows = [c * 4 for c in "mkww...w.k.."]
        rows[9] = "Gkkk"
    else:
        rows = [
            "mmkm",
            "kkkn",
            "wwww",
            "vvvv",
            "vvvv",
            "wwww",
            "wwww",
            "wwww",
            "vwwk",
            "Gkkk",
            "kkkk",
            "nnnn",
        ]
    return rows if face == "left" else [row[::-1] for row in rows]


def paint(name: str, face: str, w: int, h: int, outer: bool) -> list[str]:
    if name == "head":
        return hair(face, outer)
    arm = "arm" in name
    if face in ("top", "bottom"):
        if outer:
            color = "W" if arm and face == "top" else "."
        else:
            color = ("w" if arm else "k") if face == "top" else ("s" if arm else "n")
        return [color * w] * h
    if name == "body":
        return dress(face, outer)
    if arm:
        return sleeve(face == name.split("_")[0], w, outer)
    rows = skirt_and_shoes(face, outer)
    if (face == "front" and name == "left_leg") or (face == "back" and name == "right_leg"):
        return [row[::-1] for row in rows]
    return rows


if __name__ == "__main__":
    for kind in ("classic", "slim"):
        texture = sheet(kind)
        for folder in (ASSETS, ENTITY):
            folder.mkdir(parents=True, exist_ok=True)
            if not texture.save(str(folder / f"companion_{kind}.png")):
                raise OSError(folder)
    from PySide6.QtGui import QPainter

    from desktop.skin_panel import preview
    from desktop.skins import Skin

    views = QImage(1440, 1000, QImage.Format.Format_RGB32)
    views.fill(QColor("#E3E0E5"))
    with QPainter(views) as painter:
        for reverse in (False, True):
            painter.drawImage(-60 + 560 * reverse, 0, preview(Skin(), reverse, 1000))
    if not views.save(str(ASSETS / "preview.png")):
        raise OSError(ASSETS)
