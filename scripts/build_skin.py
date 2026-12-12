"""Original companion pixel sheets. Run python -m scripts.build_skin."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from desktop.skins import ASSETS, parts

ENTITY = (
    ASSETS.parents[1] / "client-mod/src/main/resources/assets/minecompanion_client/textures/entity"
)
# Petal-pink bob, rose clips, porcelain face and a petal collar.
# Each row is in Minecraft UV order, viewed from outside. Dots leave the
# second layer transparent. The base is complete even with overlays disabled.
INK = {
    "A": "#FFF4F6",
    "B": "#FFE1E8",
    "C": "#FFCAD9",
    "D": "#F3ADC3",
    "E": "#DC92A8",
    "F": "#BF7692",
    "R": "#CE527C",
    "s": "#FFEADC",
    "t": "#F8D6CB",
    "p": "#FFAFB9",
    "x": "#312936",
    "W": "#FFFCF8",
    "w": "#EFE6EE",
    "v": "#DCCBD8",
    "h": "#D3BFD1",
    "u": "#C7B4C8",
    "0": "#524153",
    "1": "#7F5768",
    "2": "#B96A85",
    "3": "#E182A3",
    "4": "#F0A8BF",
    "5": "#FFCBDA",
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
    # The crown wraps over the front edge. Run a shallow, off-centre part
    # towards the gap in the fringe so the two sweeps read even from above.
    if face == "top":
        rows = [
            "DCCDDCCD",
            "CCCDCCBC",
            "CBBDCCBC",
            "CBBDDBBC",
            "CCBCDDBB",
            "CCCBDDCB",
            "CBBCDCCB",
            "DBBCDCBC",
        ]
        if outer:
            rows[2:6] = ["CBB.CCBC", "CBB.DBBC", "CCBC..BB", "CCCB.DCB"]
        return rows
    if face == "bottom":
        if outer:
            return ["........"] * 8
        return ["EFFFFFFE"] * 2 + ["EFttttFE"] * 4 + ["EtsssstE", "DtsssstD"]
    if face == "front":
        rows = [
            "DBBCDCBC",
            "CABCDBBC",
            "BBCDtCAB",
            "BCttstCB",
            "CsxssxsC",
            "CpxssxpC",
            "DtsssstD",
            "CtsssstC",
        ]
        if outer:
            rows[2:] = ["BBCD.CAB", "BC....CB", "B......B", "B......B", "A......A", "B......."]
        return rows
    if face == "back":
        rows = [
            "DCCDDCCD",
            "CCCDCCBC",
            "CBCBCBBC",
            "BABBCBAC",
            "BBCCBBCB",
            "CBCCBCDC",
            "CCDDCCED",
            "DDEEDDDE",
        ]
        if outer:
            rows[4:] = ["BB.CBB.B", "CB.CBC.C", "CC..CC..", "....D..."]
        return rows
    # Work from the temple towards the nape, then mirror the complete lock and clip.
    rows = [
        "CBBBCCCD",
        "CBBCBCCC",
        "BAAACBBC",
        "BAAABBAC",
        "BAAABBBC",
        "BBBCCBCD",
        "ABDDCCDD",
        "BCDEDEED",
    ]
    if outer:
        rows[5:] = ["BBBCCBC.", "AB...C..", "........"]
    for y, clip in enumerate(("RAR", "ARA", "RAR"), start=2):
        rows[y] = rows[y][0] + clip + rows[y][4:]
    return rows if face == "left" else [row[::-1] for row in rows]


def dress(face: str, outer: bool) -> list[str]:
    if face == "front":
        if outer:
            return [
                "WW....WW",
                "WWW..WWW",
                "wW3WW3Ww",
                ".w4114w.",
                "..3..3..",
                "........",
                "........",
                "23333332",
                "45555554",
                "54555545",
                "54555545",
                "54555545",
            ]
        return [
            "WWwttwWW",
            "5WWwwWW5",
            "553ww355",
            "55411455",
            "55355355",
            "45555554",
            "45555554",
            "23333332",
            "45555554",
            "45555554",
            "54555545",
            "54555545",
        ]
    if face == "back":
        if outer:
            return [
                "WwwwwwwW",
                "WWWWWWWW",
                ".wWWWWw.",
                "...ww...",
                "........",
                "........",
                ".33..33.",
                "33244233",
                "..3..3..",
                "..3..3..",
                "........",
                "54555545",
            ]
        return [
            "WvvvvvvW",
            "WWWWWWWW",
            "5wWWWWw5",
            "555ww555",
            "45555554",
            "45555554",
            "45555554",
            "23333332",
            "45555554",
            "45555554",
            "54555545",
            "54555545",
        ]
    return [c * 4 for c in ("WWw....34555" if outer else "WW5555434555")]


def paint(name: str, face: str, w: int, h: int, outer: bool) -> list[str]:
    if name == "head":
        return hair(face, outer)
    arm = "arm" in name
    if face in ("top", "bottom"):
        if outer:
            color = "W" if arm and face == "top" else "."
        else:
            color = ("w" if arm else "4") if face == "top" else ("s" if arm else "0")
        return [color * w] * h
    if name == "body":
        return dress(face, outer)
    if arm:
        # A soft sleeve with a pink cuff and a small notch on the outside.
        rows = [c * w for c in ("WWWw..wWW4w." if outer else "WWWwwwvww4wt")]
        if face == name.split("_")[0] and outer:
            rows[7:10] = ["WWWW", "W44W", "4334"]
        return rows
    # The shadow sits directly below the two pink rows on both layers.
    rows = [c * w for c in ("44hw...w..1." if outer else "44hwvwWw1w10")]
    if face in ("front", "back"):
        # One darker pixel under each fold, mirrored with the pleat.
        rows[:3] = ["5455", "5455", "huhh"]
        if outer:
            rows[3] = "..WW"
            if face == "front":
                rows[7:11] = ["WWWW", "....", "....", "1111"]
        else:
            rows[3:8] = ["wwwv", "vvvv", "wwwv", "WWwv", "wwwv"]
    if (name == "left_leg" and face == "front") or (name == "right_leg" and face == "back"):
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
