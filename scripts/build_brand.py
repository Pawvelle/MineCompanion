"""Export the brand kit and Fabric textures from the editable desktop SVGs."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "brand"
FABRIC = ROOT / "client-mod/src/main/resources/assets/minecompanion_client"


def controls(textures: Path) -> None:
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    from desktop.appearance import line_svg

    # Column order matches UiDraw.Glyph. Minecraft tints the white paths per theme.
    sheet = QImage(384, 64, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(Qt.GlobalColor.transparent)
    painter = QPainter(sheet)
    try:
        for column, name in enumerate(("close", "settings", "details", "stop", "play", "send")):
            renderer = QSvgRenderer(line_svg(name, "#ffffff"))
            renderer.render(painter, QRectF(column * 64, 0, 64, 64))
    finally:
        painter.end()
    if not sheet.save(str(textures / "controls.png")):
        raise OSError(textures)
    (textures / "controls.png.mcmeta").write_text('{"texture":{"blur":true,"clamp":true}}\n')


def main() -> None:
    from desktop.brand import mark_svg, render_icon

    textures = FABRIC / "textures/gui"
    for directory in (KIT, textures):
        directory.mkdir(exist_ok=True, parents=True)
    for dest, size in ((KIT / "MineCompanion.png", 1024), (FABRIC / "icon.png", 128)):
        if not render_icon(size).save(str(dest)):
            raise OSError(dest)
    for background in ("dark", "light"):
        light = background == "light"
        for mono in (False, True):
            name = f"mark-on-{background}" if not mono else ("black" if light else "white")
            (KIT / f"{name}.svg").write_bytes(mark_svg(light=light, mono=mono))
            mark = render_icon(1024, tile=False, light=light, mono=mono)
            if not mark.save(str(KIT / f"{name}.png")):
                raise OSError(name)
        for compact, size in ((False, 128), (True, 64)):
            suffix = "_small" if compact else ""
            path = textures / f"companion_{background}{suffix}.png"
            if not render_icon(size, tile=False, light=light, compact=compact).save(str(path)):
                raise OSError(path)
            path.with_suffix(".png.mcmeta").write_text('{"texture":{"blur":true,"clamp":true}}\n')
    controls(textures)
    if sys.platform == "darwin":
        from scripts.build_app import icon

        icon(KIT)
    print(KIT)


if __name__ == "__main__":
    main()
