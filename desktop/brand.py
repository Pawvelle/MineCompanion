"""Original vector artwork shared by Qt, the macOS bundle and Fabric metadata."""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from PySide6.QtSvg import QSvgRenderer

MARK = Path(__file__).parent / "assets" / "companion.svg"


def render_icon(size: int, *, tile: bool = True) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 128, size / 128)
    box = QRectF(0, 0, 128, 128)
    if tile:
        painter.setPen(Qt.PenStyle.NoPen)
        surface = QLinearGradient(0, 9, 0, 120)
        surface.setColorAt(0, QColor("#32463f"))
        surface.setColorAt(1, QColor("#101d1b"))
        painter.setBrush(surface)
        painter.drawRoundedRect(QRectF(6, 6, 116, 116), 26, 26)
        box = QRectF(16, 14, 96, 96)
    QSvgRenderer(str(MARK)).render(painter, box)
    painter.end()
    return image


def clearing() -> QImage:
    """Render the landscape once at 2× for the launcher's Retina header."""
    image = QImage(1080, 312, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.scale(2, 2)
    QSvgRenderer(str(MARK.with_name("clearing.svg"))).render(painter, QRectF(0, 0, 540, 156))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#172520"))
    painter.drawEllipse(QRectF(239, 121, 62, 6))
    QSvgRenderer(str(MARK)).render(painter, QRectF(223, 21, 94, 94))
    painter.end()
    image.setDevicePixelRatio(2)
    return image
