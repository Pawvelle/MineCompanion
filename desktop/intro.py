"""One brief greeting in the live home page, driven by Qt's animation clock."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QVariantAnimation
from PySide6.QtGui import QHideEvent, QPainter, QPaintEvent, QPixmap, QShowEvent
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from .brand import render_icon

DURATION_MS = 780


def reduced_motion() -> bool:
    # The app wrapper asks NSWorkspace. Direct python -m desktop.app launches
    # can also read the macOS preference without spawning a defaults process.
    if os.getenv("MINECOMPANION_REDUCE_MOTION") == "1":
        return True
    if sys.platform == "darwin" and not os.getenv("MINECOMPANION_WRAPPER"):
        path = Path.home() / "Library/Preferences/com.apple.universalaccess.plist"
        return QSettings(str(path), QSettings.Format.NativeFormat).value(
            "reduceMotion", False, type=bool
        )
    return False


def _ease(ms: int, start: int, end: int) -> float:
    t = min(1.0, max(0.0, (ms - start) / (end - start)))
    return t * t * (3 - 2 * t)


def eye_scale(ms: int) -> float:
    """Close quickly, hold for a beat and reopen a little more slowly."""
    return 1.0 - 0.83 * (_ease(ms, 330, 410) - _ease(ms, 435, 565))


class WelcomeMark(QLabel):
    def __init__(self, home: QWidget):
        super().__init__(home)
        self.setAccessibleName("MineCompanion")
        self.setFixedSize(86, 86)
        self._played = False
        self._alpha = 1.0
        self._home_fade: QGraphicsOpacityEffect | None = None
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(DURATION_MS)
        self.animation.setStartValue(0)
        self.animation.setEndValue(DURATION_MS)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self._finish)

    def _render(self, scale: float) -> QPixmap:
        image = render_icon(self.width() * 2, tile=False, light=self._light, eye_scale=scale)
        mark = QPixmap.fromImage(image)
        mark.setDevicePixelRatio(2)
        return mark

    def set_theme(self, light: bool) -> None:
        self._light = light
        self._scale = 1.0
        self._still = self._render(1.0)
        self.setPixmap(self._still)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._played:
            return
        self._played = True
        if reduced_motion():
            return
        # QWidget owns the effect. Parenting it as well would mutate the home child
        # list during Qt’s recursive show and hide traversal.
        self._home_fade = QGraphicsOpacityEffect()
        self.parentWidget().setGraphicsEffect(self._home_fade)
        self._frame(0)
        self.animation.start()

    def _frame(self, ms: int) -> None:
        if self._home_fade is None:
            return
        # Keep the entire interface legible and interactive from the first frame.
        self._home_fade.setOpacity(0.89 + 0.11 * _ease(ms, 475, DURATION_MS))
        alpha = _ease(ms, 0, 300)
        if alpha != self._alpha:
            self._alpha = alpha
            self.update()
        scale = eye_scale(ms)
        if scale != self._scale:
            self._scale = scale
            self.setPixmap(self._still if scale == 1 else self._render(scale))

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._alpha == 1:
            super().paintEvent(event)
            return
        with QPainter(self) as painter:
            painter.setOpacity(self._alpha)
            painter.drawPixmap(0, 0, self.pixmap())

    def _finish(self) -> None:
        if self._home_fade is not None:
            self.animation.stop()
            self._alpha = 1.0
            self.setPixmap(self._still)
            self.parentWidget().setGraphicsEffect(None)
            self._home_fade = None
            self.update()

    def hideEvent(self, event: QHideEvent) -> None:
        # Navigating away or minimising ends the greeting. Returning never replays it.
        self._finish()
        super().hideEvent(event)
