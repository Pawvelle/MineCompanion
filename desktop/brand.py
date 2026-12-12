"""MineCompanion artwork. The same vector paths feed Qt, Fabric and the ICNS."""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColorSpace, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).parent / "assets"
MARK = ASSETS / "companion.svg"
COMPACT = ASSETS / "companion-small.svg"


def mark_svg(*, light: bool = False, mono: bool = False, compact: bool = False) -> bytes:
    """Light refers to the background. The source is drawn for dark surfaces."""
    source = (COMPACT if compact else MARK).read_bytes()
    if mono:
        line = b"#000000" if light else b"#FFFFFF"
        return source.replace(b"#F5F5F4", line).replace(b"#97B392", line)
    if light:
        return source.replace(b"#F5F5F4", b"#202021").replace(b"#97B392", b"#537755")
    return source


def render_icon(
    size: int,
    *,
    tile: bool = True,
    light: bool = False,
    mono: bool = False,
    compact: bool | None = None,
) -> QImage:
    """Render in sRGB. Small sizes get wider strokes and one step on the grass line."""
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
            box = QRectF(134, 138, 756, 756) if compact else QRectF(192, 196, 640, 640)
        data = mark_svg(light=light and not tile, mono=mono, compact=compact)
        QSvgRenderer(data).render(painter, box)
    finally:
        painter.end()
    return image.scaledToWidth(size, Qt.TransformationMode.SmoothTransformation)
