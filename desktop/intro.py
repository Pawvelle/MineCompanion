"""One launch transition and sparse, independent idle blinks."""

import os
import random
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSettings, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QHideEvent, QPainter, QPaintEvent, QPixmap, QShowEvent
from PySide6.QtWidgets import QLabel, QWidget

from .brand import render_icon

BLINK_MS = 188
ENTER_MS = 360
HOLD_MS = 580
FADE_MS = 500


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
    return 1.0 - 0.83 * (_ease(ms, 0, 65) - _ease(ms, 81, BLINK_MS))


class StartupOverlay(QWidget):
    """Cover the client area until the first controller/discovery refresh."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)
        self.enter = QVariantAnimation(self)
        self.leave = QVariantAnimation(self)
        for animation, duration in ((self.enter, ENTER_MS + HOLD_MS), (self.leave, FADE_MS)):
            animation.setDuration(duration)
            animation.setStartValue(0)
            animation.setEndValue(duration)
            animation.valueChanged.connect(self.update_frame)
        self.leave.finished.connect(self.dismiss)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.done = False
        self.remaining = 0

    def update_frame(self, _value) -> None:
        if self.leave.currentTime() >= self.remaining + 290:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.update()

    def mousePressEvent(self, event) -> None:
        # A click on the logo can skip the fade, never launch a hidden action.
        event.accept()
        self.dismiss()

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def begin(self, light: bool, color: str, enabled: bool) -> None:
        if not enabled:
            self.dismiss()
            return
        self.background = QColor(color)
        self.logo = render_icon(256, tile=False, light=light)
        self.raise_()
        self.enter.start()
        self.deadline.start(1800)

    def ready(self) -> None:
        if self.done or not self.deadline.isActive():
            return
        self.deadline.stop()
        # Count time already spent discovering the game towards the logo's screen time.
        self.remaining = self.enter.duration() - self.enter.currentTime()
        duration = self.remaining + FADE_MS
        self.leave.setDuration(duration)
        self.leave.setEndValue(duration)
        self.leave.start()

    def dismiss(self) -> None:
        if not self.done:
            self.done = True
            self.deadline.stop()
            self.enter.stop()
            self.leave.stop()
            self.hide()
            self.parentWidget().removeEventFilter(self)

    def paintEvent(self, event: QPaintEvent) -> None:
        elapsed = self.leave.currentTime() - self.remaining
        opacity = 1 - _ease(elapsed, 155, FADE_MS)
        ink = 0.25 + 0.75 * _ease(self.enter.currentTime(), 0, ENTER_MS)
        with QPainter(self) as painter:
            painter.setOpacity(opacity)
            painter.fillRect(self.rect(), self.background)
            painter.setOpacity(ink * (1 - _ease(elapsed, 0, 220)))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            # Optical centre of the source SVG is at y=86.5 in a 180-unit viewBox.
            rect = QRectF(self.width() / 2 - 64, self.height() / 2 - 128 * 86.5 / 180, 128, 128)
            painter.drawImage(rect, self.logo)


class WelcomeMark(QLabel):
    def __init__(self, home: QWidget):
        super().__init__(home)
        self.setAccessibleName("MineCompanion")
        self.setFixedSize(86, 86)
        self.enabled = False
        self.second = False
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.setTimerType(Qt.TimerType.PreciseTimer)
        self.idle.timeout.connect(self._blink)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(BLINK_MS)
        self.animation.setStartValue(0)
        self.animation.setEndValue(BLINK_MS)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self._finish)

    def _render(self, scale: float) -> QPixmap:
        image = render_icon(self.width() * 2, tile=False, light=self._light, eye_scale=scale)
        mark = QPixmap.fromImage(image)
        mark.setDevicePixelRatio(2)
        return mark

    def set_theme(self, light: bool, motion: bool = True) -> None:
        self._light = light
        self._still = self._render(1.0)
        self.enabled = motion and not reduced_motion()
        self.reschedule()

    def visible_home(self) -> bool:
        return self.enabled and self.isVisible() and not self.window().isMinimized()

    def reschedule(self) -> None:
        self._pause()
        if self.visible_home():
            self.idle.start(random.randint(4000, 9000))

    def _blink(self) -> None:
        if self.visible_home():
            self.animation.start()

    def _frame(self, ms: int) -> None:
        if not self.visible_home():
            self._pause()
        elif 0 < ms < BLINK_MS:
            self.setPixmap(self._render(eye_scale(ms)))

    def _finish(self) -> None:
        self.setPixmap(self._still)
        if not self.second and self.visible_home() and random.random() < 0.1:
            self.second = True
            self.idle.start(random.randint(125, 195))
        else:
            self.reschedule()

    def _pause(self) -> None:
        self.idle.stop()
        self.animation.stop()
        self.second = False
        self.setPixmap(self._still)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.reschedule()

    def hideEvent(self, event: QHideEvent) -> None:
        self._pause()
        super().hideEvent(event)
