"""One launch transition and sparse, independent idle blinks."""

import os
import random
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRectF, QSettings, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QShowEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QWidget

from .brand import mark_svg, render_icon

BLINK_MS = 188
ENTER_MS = 620
HOLD_MS = 550
FADE_MS = 470
OPENING_SIZE = 158
HOME_SIZE = 104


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


def _trace(*points: tuple[int, int]) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    return path


class Greeting:
    """Draw across the two faces in the coordinate space of companion.svg."""

    def __init__(self, light: bool) -> None:
        self.svg = mark_svg(light=light)
        self.pen = QPen(
            QColor("#392D38" if light else "#FFF9FB"),
            5.7,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        self.paths = [(_trace((90, 18), (x, 51), (x, 122), (90, 155)), 0, 446) for x in (25, 155)]
        for x in (25, 155):
            self.paths.append((_trace((x, 51), (90, 84)), 168, 362))
        self.paths.append((_trace((90, 84), (90, 155)), 322, 488))
        self.still = render_icon(OPENING_SIZE * 2, tile=False, light=light)

    def draw(self, painter: QPainter, box: QRectF, ms: int) -> None:
        if ms >= 860 + BLINK_MS:
            painter.drawImage(box, self.still)
            return
        painter.save()
        try:
            painter.translate(box.topLeft())
            painter.scale(box.width() / 180, box.height() / 180)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if ms < 488:
                painter.setPen(self.pen)
                painter.setOpacity(painter.opacity() * _ease(ms, 0, 106))
                for path, start, end in self.paths:
                    if ms > start:
                        painter.drawPath(path.trimmed(0, _ease(ms, start, end)))
                return
            # Use the original SVG geometry for the resting pose and every
            # facial expression. Each eye has its own centre of transformation.
            data = self.svg
            for name, start, end in (
                ("top", 488, 620),
                ("cap", 488, 620),
                ("fringe", 488, 620),
                ("clip", 544, 697),
                ("eyes", 575, 680),
                ("blush", 650, 793),
            ):
                if ms < end:
                    tag = f'id="{name}"'.encode()
                    data = data.replace(
                        tag, tag + f' opacity="{_ease(ms, start, end):.4f}"'.encode()
                    )
            opening = 0.16 + 0.84 * _ease(ms, 578, 742)
            height = opening * eye_scale(ms - 860)
            data = data.replace(b"scale(1 1)", f"scale(1 {height:.5f})".encode())
            QSvgRenderer(data).render(painter, QRectF(0, 0, 180, 180))
        finally:
            painter.restore()


class StartupOverlay(QWidget):
    """Cover the client area until the first controller/discovery refresh."""

    def __init__(self, parent: QWidget, target: QLabel | None = None):
        super().__init__(parent)
        self.target = target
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
        self.greeting = Greeting(light)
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
        side = min(OPENING_SIZE, self.width() * 0.6, self.height() * 0.62)
        box = QRectF(self.width() / 2 - side / 2, self.height() / 2 - side * 86.5 / 180, side, side)
        dock = self.target is not None and self.target.isVisible()
        if dock and elapsed > 0:
            end = self.target.mapTo(self.parentWidget(), QPoint(0, 0))
            t = _ease(elapsed, 0, 342)
            box = QRectF(
                box.x() + t * (end.x() - box.x()),
                box.y() + t * (end.y() - box.y()),
                side + t * (self.target.width() - side),
                side + t * (self.target.height() - side),
            )
        with QPainter(self) as painter:
            opacity = 1 - _ease(elapsed, 265 if dock else 155, FADE_MS)
            painter.setOpacity(opacity)
            painter.fillRect(self.rect(), self.background)
            painter.setOpacity(opacity if dock else 1 - _ease(elapsed, 0, 235))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self.greeting.draw(painter, box, self.enter.currentTime())


class WelcomeMark(QLabel):
    def __init__(self, home: QWidget):
        super().__init__(home)
        self.setAccessibleName("MineCompanion")
        self.setFixedSize(HOME_SIZE, HOME_SIZE)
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
