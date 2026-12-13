"""MineCompanion artwork. The same vector paths feed Qt, Fabric and the ICNS."""

import tomllib
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColorSpace, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as metadata:
    APP_VERSION = tomllib.load(metadata)["project"]["version"]

ASSETS = Path(__file__).parent / "assets"
MARK = ASSETS / "companion.svg"
COMPACT = ASSETS / "companion-small.svg"


@lru_cache(maxsize=8)
def mark_svg(
    *, light: bool = False, mono: bool = False, compact: bool = False, tile: bool = False
) -> bytes:
    """Light refers to the background. The source is drawn for dark surfaces."""
    source = (COMPACT if compact else MARK).read_bytes()
    if mono:
        line = b"#000000" if light else b"#FFFFFF"
        return source.replace(b"#FFF9FB", line).replace(b"#FFADC7", line)
    if tile or light:
        # The tile always has a pale surface. Small translucent marks use
        # deeper rose for contrast against the light interface.
        pink = b"#CE527C" if tile else b"#B04770"
        return source.replace(b"#FFF9FB", b"#392D38").replace(b"#FFADC7", pink)
    return source


def render_icon(
    size: int,
    *,
    tile: bool = True,
    light: bool = False,
    mono: bool = False,
    compact: bool | None = None,
    eye_scale: float = 1.0,
) -> QImage:
    """Rasterize the vector at its original aspect ratio, with optical sizing for small icons."""
    if compact is None:
        compact = size <= (32 if tile else 22)
    scale = 4 if size <= 256 else 2
    image = QImage(size * scale, size * scale, QImage.Format.Format_ARGB32_Premultiplied)
    image.setColorSpace(QColorSpace.NamedColorSpace.SRgb)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size * scale / 1024, size * scale / 1024)
        box = QRectF(0, 0, 1024, 1024)
        if tile:
            QSvgRenderer(str(ASSETS / "app-tile.svg")).render(painter, box)
            # The supplied block's vertical centre is 86.5 on a 180-unit canvas.
            side = 908 if compact else 866
            box = QRectF(512 - side / 2, 512 - side * 86.5 / 180, side, side)
        data = mark_svg(light=light, mono=mono, compact=compact, tile=tile)
        if eye_scale != 1.0:
            # Each SVG rect has its own local origin at the centre of the eye.
            data = data.replace(b"scale(1 1)", f"scale(1 {eye_scale:.5f})".encode())
        QSvgRenderer(data).render(painter, box)
    finally:
        painter.end()
    return image.scaledToWidth(size, Qt.TransformationMode.SmoothTransformation)
