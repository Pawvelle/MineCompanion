"""Reference geometry and startup behaviour. No world, model or real account required."""

from xml.etree import ElementTree

import pytest

pytest.importorskip("PySide6.QtSvg")


def test_reference_projection_is_the_same_at_all_sizes():
    from desktop.brand import mark_svg

    for compact in (True, False):
        for light in (True, False):
            svg = ElementTree.fromstring(mark_svg(compact=compact, light=light))
            paths = {node.get("id"): node.get("d") for node in svg.iter() if node.get("d")}
            assert svg.get("viewBox") == "0 0 180 180"
            assert paths["top"] == "M25 51 L90 18 L155 51 L90 84 Z"
            assert paths["outline"] == "M25 51 L90 18 L155 51 V122 L90 155 L25 122 Z"
            assert paths["planes"] == "M25 51 L90 84 L155 51 M90 84 V155"


@pytest.mark.parametrize("light", [True, False])
def test_blink_only_changes_the_eyes_and_preserves_each_centre(light):
    from desktop.brand import render_icon
    from desktop.intro import BLINK_MS, eye_scale

    assert 140 <= BLINK_MS <= 230
    values = [eye_scale(t) for t in range(BLINK_MS + 1)]
    lowest = values.index(min(values))
    assert values[0] == values[-1] == 1
    assert 0 < min(values) < 0.25
    assert values[:lowest] == sorted(values[:lowest], reverse=True)
    assert values[lowest:] == sorted(values[lowest:])

    images = [render_icon(360, tile=False, light=light, eye_scale=k) for k in (1, min(values))]
    for x, y in ((92, 205), (138, 229)):
        centres = []
        areas = []
        for image in images:
            region = image.copy(x - 11, y - 16, 22, 32)
            points = [
                (i + 0.5, j + 0.5, region.pixelColor(i, j).alpha())
                for j in range(region.height())
                for i in range(region.width())
            ]
            mass = sum(p[2] for p in points)
            areas.append(mass)
            centres.append([sum(p[d] * p[2] for p in points) / mass for d in (0, 1)])
            # Mask the eye windows so even a single changed cube pixel fails below.
            for i in range(x - 11, x + 11):
                for j in range(y - 16, y + 16):
                    image.setPixel(i, j, 0)
        assert areas[1] / areas[0] == pytest.approx(min(values), abs=0.01)
        assert centres[0] == pytest.approx(centres[1], abs=0.05)
        assert centres[0] == pytest.approx([11.12, 15.99], abs=0.1)
    assert images[0] == images[1]


@pytest.mark.parametrize("mode", ["play", "skip", "interrupt"])
def test_greeting_once_and_immediately_interactive(monkeypatch, mode):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_REDUCE_MOTION", "1" if mode == "skip" else "0")
    monkeypatch.setenv("MINECOMPANION_WRAPPER", "1")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication, QPushButton, QWidget

    from desktop.intro import StartupOverlay, WelcomeMark

    app = QApplication.instance() or QApplication([])
    home = QWidget()
    home.resize(320, 240)
    mark = WelcomeMark(home)
    mark.set_theme(light=False)
    normal = mark.pixmap().toImage()
    action = QPushButton("Start", home)
    action.move(115, 28)
    action.setCheckable(True)
    opening = StartupOverlay(home)
    opening.begin(False, "#1c1c1d", mark.enabled)
    try:
        home.show()
        app.processEvents()
        action.click()
        assert action.isChecked()
        if mode == "skip":
            assert opening.done and not mark.idle.isActive() and opening.enter.currentTime() == 0
        else:
            assert opening.isVisible() and opening.enter.loopCount() == 1
            assert opening.geometry() == home.rect()
            opening.enter.setCurrentTime(opening.enter.duration())
            image = home.grab().toImage()
            assert image.pixelColor(18, 18).name() == "#1c1c1d"
            assert image.pixelColor(136, 36).name() == "#1c1c1d"
            assert 4000 <= mark.idle.interval() <= 9000
            opening.ready()
            assert opening.leave.state() == QAbstractAnimation.State.Running
            if mode == "interrupt":
                opening.dismiss()
                home.hide()
            else:
                opening.leave.setCurrentTime(opening.leave.duration())
            mark.idle.stop()
            if mode == "play":
                mark._blink()
                mark.animation.setCurrentTime(73)
                assert mark.pixmap().toImage() != normal
                mark.animation.setCurrentTime(mark.animation.duration())
        assert opening.done and not opening.deadline.isActive()
        assert mark.animation.state() == QAbstractAnimation.State.Stopped
        assert home.graphicsEffect() is None and mark.pixmap().toImage() == normal
        home.hide()
        assert not mark.idle.isActive()
        mark.set_theme(light=True)
        home.show()
        app.processEvents()
        assert not opening.isVisible()
        assert mark.animation.state() == QAbstractAnimation.State.Stopped
        assert home.graphicsEffect() is None and mark.pixmap().toImage() != normal
    finally:
        home.close()


def test_double_blink_stops_on_hide_and_user_opt_out(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_REDUCE_MOTION", "0")
    monkeypatch.setenv("MINECOMPANION_WRAPPER", "1")
    from PySide6.QtWidgets import QApplication, QWidget

    from desktop.intro import BLINK_MS, WelcomeMark

    app = QApplication.instance() or QApplication([])
    home = QWidget()
    mark = WelcomeMark(home)
    mark.set_theme(False)
    normal = mark.pixmap().toImage()
    monkeypatch.setattr("desktop.intro.random.random", lambda: 0.0)
    home.show()
    app.processEvents()
    try:
        for second in (True, False):
            mark.idle.stop()
            mark._blink()
            mark.animation.setCurrentTime(BLINK_MS)
            assert mark.second == second and mark.idle.isActive()
            assert (125 <= mark.idle.interval() <= 195) == second
        mark._blink()
        mark.animation.setCurrentTime(70)
        assert mark.pixmap().toImage() != normal
        home.hide()
        assert not mark.idle.isActive() and mark.pixmap().toImage() == normal
        home.show()
        assert 4000 <= mark.idle.interval() <= 9000
        mark.set_theme(False, False)
        assert not mark.idle.isActive() and mark.pixmap().toImage() == normal
    finally:
        home.close()


@pytest.mark.parametrize("discovery_ms", [0, 200, 1500, 1750])
def test_opening_keeps_logo_readable_without_replaying_slow_discovery(monkeypatch, discovery_ms):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QWidget

    from desktop.intro import ENTER_MS, FADE_MS, HOLD_MS, StartupOverlay

    app = QApplication.instance() or QApplication([])
    home = QWidget()
    opening = StartupOverlay(home)
    try:
        opening.begin(False, "#1c1c1d", True)
        home.show()
        app.processEvents()
        opening.enter.setCurrentTime(discovery_ms)
        opening.ready()
        duration = opening.leave.duration()
        assert HOLD_MS >= 650 and 2650 <= ENTER_MS + HOLD_MS + FADE_MS <= 2950
        assert duration == max(0, ENTER_MS + HOLD_MS - discovery_ms) + FADE_MS
        opening.leave.setCurrentTime(50)
        opening.ready()
        assert opening.leave.currentTime() == 50
        opening.leave.setCurrentTime(duration)
        assert opening.done and not opening.isVisible()
    finally:
        home.close()


def test_larger_dock_artwork_stays_inside_the_macos_tile():
    from desktop.brand import render_icon

    for size in (32, 128, 256):
        icon = render_icon(size)
        ink = [
            (x, y)
            for x in range(size)
            for y in range(size)
            if icon.pixelColor(x, y).alpha() > 200 and icon.pixelColor(x, y).green() < 171
        ]
        assert ink
        xs, ys = zip(*ink, strict=True)
        assert 0.61 < (max(xs) - min(xs) + 1) / size < 0.73
        assert min(ys) >= 0.12 * size and max(ys) < 0.88 * size
        assert abs((min(xs) + max(xs) + 1) / 2 - size / 2) < 1


@pytest.mark.parametrize("light", [False, True])
def test_opening_draws_the_outline_then_wakes_the_eyes(light):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter

    from desktop.intro import ENTER_MS, HOLD_MS, Greeting

    mark = Greeting(light)

    def frame(ms):
        surface = QImage(360, 360, QImage.Format.Format_ARGB32_Premultiplied)
        surface.fill(Qt.GlobalColor.transparent)
        with QPainter(surface) as painter:
            mark.draw(painter, QRectF(0, 0, 360, 360), ms)
        return surface

    early, middle, awake, closed, steady = map(frame, [350, 955, 1340, 1570, ENTER_MS + HOLD_MS])
    assert early.pixelColor(180, 36).alpha() == 255
    assert early.pixelColor(180, 310).alpha() == 0
    assert middle.pixelColor(180, 310).alpha() == 255
    assert middle.pixelColor(92, 205).alpha() == 0
    for x, y in [(92, 205), (138, 229)]:
        assert awake.pixelColor(x, y - 5).alpha() == 255
        assert closed.pixelColor(x, y - 5).alpha() == 0
        assert closed.pixelColor(x, y).alpha() > 150
        assert steady.pixelColor(x, y - 5).alpha() == 255
    assert awake.copy(200, 165, 50, 60) == closed.copy(200, 165, 50, 60)


def test_launch_glides_to_exactly_one_home_mark_and_can_skip(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from desktop.intro import ARRIVE_MS, FADE_MS, REVEAL_MS, StartupOverlay

    app = QApplication.instance() or QApplication([])
    home = QWidget()
    home.resize(500, 520)
    home.setStyleSheet("background: #333333")
    target = QLabel(home)
    target.setGeometry(198, 30, 104, 104)
    target.setStyleSheet("background: #ff0000")
    opening = StartupOverlay(home, target)
    opening.begin(False, "#191919", True)
    try:
        home.show()
        app.processEvents()
        opening.enter.setCurrentTime(opening.enter.duration())
        opening.ready()
        centres = []
        for t in (0, 50, 240, 350, 460, REVEAL_MS + 90, ARRIVE_MS, FADE_MS - 5):
            opening.leave.setCurrentTime(t)
            image = home.grab().toImage()
            scale = image.devicePixelRatio()
            ink = [
                y
                for y in range(image.height())
                if image.pixelColor(int(250 * scale), y).green() > 160
            ]
            centres.append((min(ink) + max(ink)) / 2 / scale)
            assert image.pixelColor(int(199 * scale), int(31 * scale)).name() == "#191919"
        assert centres == sorted(centres, reverse=True)
        assert centres[0] - centres[1] < 2
        assert centres[-1] == pytest.approx(80, abs=2)
        assert centres[-1] == centres[-2]
        QTest.mouseClick(opening, Qt.MouseButton.LeftButton)
        assert opening.done and not opening.isVisible()
    finally:
        home.close()
