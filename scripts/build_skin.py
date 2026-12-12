"""Original companion pixel sheets. Run python -m scripts.build_skin."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from desktop.skins import ASSETS, parts

ENTITY = (
    ASSETS.parents[1] / "client-mod/src/main/resources/assets/minecompanion_client/textures/entity"
)
# Milk-white bob, a single rose clip, porcelain face and a petal collar.
# Each row is in Minecraft UV order, viewed from outside. Dots leave the
# second layer transparent. The base is complete even with overlays disabled.
INK = {
    "A": "#FFFCF9",
    "B": "#F5EDEF",
    "C": "#E4D0D8",
    "D": "#D5B9C3",
    "s": "#FFEADC",
    "t": "#F8D6CB",
    "p": "#FFAFB9",
    "x": "#312936",
    "W": "#FFFCF8",
    "w": "#EFE6EE",
    "v": "#DCCBD8",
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
    if face == "top":
        return ["AAAAAAAA"] * 8
    if face == "bottom":
        return ["........"] * 8 if outer else ["CCCCCCCC"] * 5 + ["CCttttCC"] * 3
    if face == "front":
        if outer:
            return [
                "AAAAAAAA",
                "AAAAAAAA",
                "BBAAA..B",
                "B......B",
                "B......B",
                "B......B",
                "C......C",
                "C......C",
            ]
        return [
            "BBBBBBBB",
            "BBBBBBBB",
            "CCCCtttC",
            "BssssssB",
            "BsxssxsB",
            "BpxssxpB",
            "CssssssC",
            "CtsssstC",
        ]
    if face == "back":
        return ["A" * 8] * 2 + ["B" * 8] * 4 + ["C" * 8, ".CCCCCC." if outer else "D" * 8]
    # The barrette sits on the face visible to the right of the eyes in the logo.
    rows = [
        "AAAAAAAA",
        "AAAAAAAA",
        "BBBBBBBB",
        "BBBBBBBB",
        "BBBBBBBB",
        "BBBBBBBB",
        "CCCCCCCC",
        "C..CCCC." if outer else "CDDDDDDD",
    ]
    if face == "left":
        rows[2:5] = ["B3B3BBBB", "BB2BBBBB", "B3B3BBBB"]
    return rows


def dress(face: str, outer: bool) -> list[str]:
    if face == "front":
        if outer:
            return [
                "WW....WW",
                "WWW..WWW",
                "wW3WW3Ww",
                ".w4224w.",
                "..3..3..",
                "........",
                "........",
                "33333333",
                "45555554",
                "54555545",
                "54555545",
                "54555545",
            ]
        return [
            "WWwttwWW",
            "5WWwwWW5",
            "553ww355",
            "55422455",
            "55355355",
            "45555554",
            "45555554",
            "33333333",
            "45555554",
            "45555554",
            "54555545",
            "54555545",
        ]
    if face == "back":
        if outer:
            return [
                "WBBBBBBW",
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
                "........",
            ]
        return [
            "WCCCCCCW",
            "WWWWWWWW",
            "5wWWWWw5",
            "555ww555",
            "45555554",
            "45555554",
            "45555554",
            "33333333",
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
    if outer:
        rows = [c * w for c in "445w...w..1."]
        if face in ("front", "back"):
            rows[:4] = ["5455", "5455", "wwww", "..WW"]
        if (name == "left_leg") == (face == "front"):
            rows[:4] = [row[::-1] for row in rows[:4]]
        if face == "front":
            rows[7:11] = ["WWWW", "....", "....", "1111"]
    else:
        rows = [c * w for c in "445wvwWw1w10"]
        if face in ("front", "back"):
            rows[3:8] = ["wwwv", "vvvv", "wwwv", "WWwv", "wwwv"]
            if (name == "left_leg") == (face == "front"):
                rows = [row[::-1] for row in rows]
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
