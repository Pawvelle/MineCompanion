"""One launch transition, idle blinks and a single blink on click."""

import os
import random
import sys
from pathlib import Path

from PySide6.QtCore import (
    QElapsedTimer,
    QEvent,
    QPoint,
    QRectF,
    QSettings,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QMouseEvent,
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
ENTER_MS = 1260
HOLD_MS = 700
FADE_MS = 840
OPENING_MS = ENTER_MS + HOLD_MS + FADE_MS
TRACE_MS = 940
WINK_MS = 1500
ARRIVE_MS = 695
REVEAL_MS = 472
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
        self.paths = [(_trace((90, 18), (x, 51), (x, 122), (90, 155)), 0, 898) for x in (25, 155)]
        for x in (25, 155):
            self.paths.append((_trace((x, 51), (90, 84)), 319, 689))
        self.paths.append((_trace((90, 84), (90, 155)), 611, TRACE_MS))
        # A single vector source throughout the opening, including the glide.
        self.art = QSvgRenderer(self.svg)

    def draw(self, painter: QPainter, box: QRectF, ms: int) -> None:
        painter.save()
        try:
            painter.translate(box.topLeft())
            painter.scale(box.width() / 180, box.height() / 180)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if ms < TRACE_MS:
                painter.setPen(self.pen)
                painter.setOpacity(painter.opacity() * _ease(ms, 0, 230))
                for path, start, end in self.paths:
                    if ms > start:
                        painter.drawPath(path.trimmed(0, _ease(ms, start, end)))
                return
            # Use the original SVG geometry for the resting pose and every
            # facial expression. Each eye has its own centre of transformation.
            bounds = QRectF(0, 0, 180, 180)
            if ms >= WINK_MS + BLINK_MS or ENTER_MS <= ms <= WINK_MS:
                self.art.render(painter, bounds)
                return
            data = self.svg
            for name, start, end in (
                ("top", TRACE_MS, 1190),
                ("cap", TRACE_MS, 1190),
                ("fringe", TRACE_MS, 1190),
                ("clip", 968, 1215),
                ("eyes", 995, 1165),
                ("blush", 1060, ENTER_MS),
            ):
                if ms < end:
                    tag = f'id="{name}"'.encode()
                    data = data.replace(
                        tag, tag + f' opacity="{_ease(ms, start, end):.4f}"'.encode()
                    )
            opening = 0.16 + 0.84 * _ease(ms, 995, 1230)
            height = opening * eye_scale(ms - WINK_MS)
            data = data.replace(b"scale(1 1)", f"scale(1 {height:.5f})".encode())
            QSvgRenderer(data).render(painter, bounds)
        finally:
            painter.restore()


class StartupOverlay(QWidget):
    """Play one fixed-length opening from the first painted frame."""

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
        self.enter.finished.connect(self._start_leave)
        self.leave.finished.connect(self.dismiss)
        self.clock = QElapsedTimer()
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.setTimerType(Qt.TimerType.PreciseTimer)
        self.deadline.timeout.connect(self.dismiss)
        self.done = False
        self.loaded = False

    def _position(self) -> int:
        # Qt may deliver its first animation tick late while macOS presents the window.
        # Always sample the same elapsed time for the drawing, wink and glide.
        return max(self.clock.elapsed(), self.enter.currentTime(), self.leave.currentValue())

    def update_frame(self, _value) -> None:
        if self._position() >= ENTER_MS + HOLD_MS + ARRIVE_MS:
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
        self.set_theme(light, color)
        self.raise_()

    def set_theme(self, light: bool, color: str) -> None:
        if self.done:
            return
        self.background = QColor(color)
        self.greeting = Greeting(light)
        self.update()

    def ready(self) -> None:
        if self.done or self.loaded:
            return
        self.loaded = True
        if self.clock.isValid():
            self._start_leave()

    def _start_leave(self) -> None:
        # A slow world scan must not delay or cut short the transition.
        if self.done or self.leave.state() == QVariantAnimation.State.Running:
            return
        position = self.enter.currentTime()
        self.enter.stop()
        self.leave.setStartValue(position)
        self.leave.setEndValue(OPENING_MS)
        self.leave.setDuration(OPENING_MS - position)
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
        if not self.clock.isValid():
            self.clock.start()
            self.deadline.start(OPENING_MS)
            if self.loaded:
                self._start_leave()
            else:
                self.enter.start()
        position = self._position()
        elapsed = position - ENTER_MS - HOLD_MS
        side = min(OPENING_SIZE, self.width() * 0.6, self.height() * 0.62)
        box = QRectF(self.width() / 2 - side / 2, self.height() / 2 - side * 86.5 / 180, side, side)
        dock = self.target is not None and self.target.isVisible()
        if dock and elapsed > 0:
            end = self.target.mapTo(self.parentWidget(), QPoint(0, 0))
            # Continuous velocity and acceleration at both ends of the glide.
            u = min(elapsed / ARRIVE_MS, 1.0)
            t = u**3 * (10 + u * (-15 + 6 * u))
            box = QRectF(
                box.x() + t * (end.x() - box.x()),
                box.y() + t * (end.y() - box.y()),
                side + t * (self.target.width() - side),
                side + t * (self.target.height() - side),
            )
        with QPainter(self) as painter:
            opacity = 1 - _ease(elapsed, REVEAL_MS if dock else 212, FADE_MS)
            painter.setOpacity(opacity)
            painter.fillRect(self.rect(), self.background)
            if dock:
                # Keep the home logo covered until the outlines match exactly.
                # The rest of the interface can fade in around the moving mark.
                painter.setOpacity(1.0)
                origin = self.target.mapTo(self.parentWidget(), QPoint())
                painter.fillRect(self.target.rect().translated(origin), self.background)
            else:
                painter.setOpacity(1 - _ease(elapsed, 0, 434))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self.greeting.draw(painter, box, position)


class WelcomeMark(QLabel):
    def __init__(self, parent: QWidget | None = None, size: int = HOME_SIZE) -> None:
        super().__init__(parent)
        self.setAccessibleName("MineCompanion")
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._still = QPixmap()
        self._light = False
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
        self.set_theme(light=False)

    def _render(self, scale: float) -> QPixmap:
        image = render_icon(self.width() * 2, tile=False, light=self._light, eye_scale=scale)
        mark = QPixmap.fromImage(image)
        mark.setDevicePixelRatio(2)
        return mark

    def set_theme(self, light: bool, motion: bool | None = None) -> None:
        if self._still.isNull() or self._light != light:
            self._light = light
            self._still = self._render(1.0)
        self.enabled = not reduced_motion() if motion is None else motion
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

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self.visible_home():
            super().mousePressEvent(event)
            return
        # A click supersedes an idle blink, including a pending second blink.
        self._pause()
        self._manual = True
        self.animation.start()
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self.mousePressEvent(event)

    def _frame(self, ms: int) -> None:
        if not self.visible_home():
            self._pause()
        elif 0 < ms < BLINK_MS:
            self.setPixmap(self._render(eye_scale(ms)))

    def _finish(self) -> None:
        self.setPixmap(self._still)
        if not self._manual and not self.second and self.visible_home() and random.random() < 0.1:
            self.second = True
            self.idle.start(random.randint(125, 195))
        else:
            self.reschedule()

    def _pause(self) -> None:
        self.idle.stop()
        self.animation.stop()
        self._manual = False
        self.second = False
        self.setPixmap(self._still)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.reschedule()

    def hideEvent(self, event: QHideEvent) -> None:
        self._pause()
        super().hideEvent(event)
