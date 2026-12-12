"""Original companion pixel sheets. Run python -m scripts.build_skin."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from desktop.skins import ASSETS, parts

ENTITY = (
    ASSETS.parents[1] / "client-mod/src/main/resources/assets/minecompanion_client/textures/entity"
)
# Pearl bob, peach barrette, two ink eyes and a periwinkle sailor coat.
# The dot is transparent. Each row is in Minecraft UV order, viewed from outside.
INK = {
    "A": "#FFF3DD",
    "B": "#F5E1C8",
    "C": "#E5C6B4",
    "D": "#CBA6A2",
    "E": "#A67F85",
    "s": "#FFE4D5",
    "t": "#F4C3B0",
    "p": "#F49E9C",
    "x": "#312936",
    "o": "#584351",
    "0": "#44445F",
    "1": "#595B81",
    "2": "#797FA9",
    "3": "#989EC9",
    "4": "#B5BCE2",
    "5": "#CAD2EF",
    "W": "#FFFBF1",
    "w": "#EEE9E7",
    "v": "#CDC8D1",
    "r": "#CA6775",
    "R": "#F0898A",
    "P": "#FFB6A4",
    "Y": "#FFE1A2",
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
        return [
            "BBBBBCBB",
            "ABBBBBBA",
            "BAABBBAA",
            "BBBBBBBB",
            "BBBBBBBB",
            "BBBABBBB",
            "AABBAABB",
            "AABBBBAA",
        ]
    if face == "bottom":
        return ["........"] * 8 if outer else ["D" * 8] * 4 + ["DCttttCD"] * 4
    if face == "front":
        if outer:
            return [
                "AABBBBAA",
                "BBABAAAB",
                "CBAB.BBA",
                "BC...C.P",
                "B......B",
                "C......C",
                "C......C",
                "D......D",
            ]
        return [
            "BBBBBBBB",
            "ACBBBBBC",
            "BCDCDDCB",
            "CDtststC",
            "BsxssxsB",
            "CpossopC",
            "CDssssDC",
            "DEtsstED",
        ]
    if face == "back":
        if outer:
            return [
                "BBBBBBBB",
                "BBBAABBB",
                "AABAABAA",
                "BBBBBBBB",
                "BCBBBBCB",
                "BCCBBCCB",
                "CCBCCBCC",
                ".C.CC.C.",
            ]
        return [
            "BBBBBBBB",
            "BBBBBBBB",
            "CBBBBBBC",
            "CBCBBCBC",
            "DBCCCCBD",
            "DCCBBCCD",
            "DDCCBCDD",
            "EDDDDDEE",
        ]
    if outer:
        side = [
            "ABBBBBBB",
            "ABBBABBB",
            "BBABBAAA",
            "BBABBBBB",
            "B.BBCCBB",
            "C.CBCCBC",
            "C..CC.CC",
            "D..C..C.",
        ]
        if face == "left":
            side[2:5] = ["BPBPBAAA", "BRYRBBBB", "B.RRCCBB"]
    else:
        side = [
            "BBBBBBBB",
            "BBBBBBBB",
            "BCBBBBBB",
            "BCBBBCCB",
            "BDBBCBCB",
            "CDCBCBCC",
            "CDCCCCCD",
            "DECDDDDE",
        ]
    return side if face == "left" else [line[::-1] for line in side]


def coat(face: str, outer: bool) -> list[str]:
    if face == "front":
        if outer:
            return [
                "WW....WW",
                "wWW..WWw",
                "34WWWW43",
                "33PYYP33",
                "3rR..Rr3",
                "...43...",
                "...43...",
                ".2.43.2.",
                "33344333",
                "wwWWWWww",
                "........",
                "........",
            ]
        return [
            "43tsst34",
            "443WW344",
            "334ww433",
            "332rr233",
            "33rwwr33",
            "33344333",
            "33344333",
            "23344332",
            "22233222",
            "22222222",
            "11011011",
            "11011011",
        ]
    if face == "back":
        if outer:
            return [
                "CCCCCCCC",
                "DC.CC.CD",
                "wwwwwwww",
                "33444433",
                "wwwwwwww",
                "........",
                "........",
                "........",
                "33333333",
                "wwWWWWww",
                "........",
                "........",
            ]
        return [
            "33333333",
            "33444433",
            "33333333",
            "34444443",
            "23333332",
            "32222223",
            "33333333",
            "33333333",
            "33333333",
            "22222222",
            "11011011",
            "11011011",
        ]
    return [c * 4 for c in ("w443....3w.." if outer else "433333333211")]


def paint(name: str, face: str, w: int, h: int, outer: bool) -> list[str]:
    if name == "head":
        return hair(face, outer)
    arm = "arm" in name
    if face in ("top", "bottom"):
        if outer:
            color = "W" if arm and face == "top" else "."
        else:
            color = ("4" if arm else "1") if face == "top" else ("s" if arm else "0")
        return [color * w] * h
    if name == "body":
        return coat(face, outer)
    if arm:
        rows = [c * w for c in ("W443..34Ww.." if outer else "W44333334wts")]
        if face == name.split("_")[0] and outer:
            rows[1:5] = ["4554", "4444", "3333", "3..3"]
        if face == "front" and outer:
            rows[6] = "4" + "3" * (w - 1)
            rows[9] = "W" * w
            if name == "left_arm":
                rows = [row[::-1] for row in rows]
        return rows
    if outer:
        rows = [c * w for c in "11w.....w21."]
        if face == "front":
            rows[8:11] = ["WWWW", "2ww2", "1111"]
        if face == name.split("_")[0]:
            rows[8] = "wRPw"
    else:
        rows = [c * w for c in "110vwwwwv210"]
        if face in ("front", "back"):
            rows[0:3] = ["1101", "1101", "wwwv"]
            rows[3:8] = ["vvvv", "wwwv", "WWwv", "WWwv", "wwwv"]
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
    views.fill(QColor("#DADDE4"))
    with QPainter(views) as painter:
        for reverse in (False, True):
            painter.drawImage(-60 + 560 * reverse, 0, preview(Skin(), reverse, 1000))
    if not views.save(str(ASSETS / "preview.png")):
        raise OSError(ASSETS)
