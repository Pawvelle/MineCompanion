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
    from desktop.intro import DURATION_MS, eye_scale

    assert 600 <= DURATION_MS <= 900
    values = [eye_scale(t) for t in range(DURATION_MS + 1)]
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

    from desktop.intro import WelcomeMark

    app = QApplication.instance() or QApplication([])
    home = QWidget()
    home.resize(230, 120)
    mark = WelcomeMark(home)
    mark.set_theme(light=False)
    normal = mark.pixmap().toImage()
    action = QPushButton("Start", home)
    action.move(115, 28)
    action.setCheckable(True)
    try:
        home.show()
        anim = mark.animation
        action.click()
        assert action.isChecked()
        if mode == "skip":
            assert home.graphicsEffect() is None and anim.currentTime() == 0
        else:
            assert anim.state() == QAbstractAnimation.State.Running and anim.loopCount() == 1
            anim.setCurrentTime(420)
            assert mark.pixmap().toImage() != normal
            if mode == "interrupt":
                home.hide()
            else:
                anim.setCurrentTime(anim.duration())
        assert anim.state() == QAbstractAnimation.State.Stopped
        assert home.graphicsEffect() is None and mark.pixmap().toImage() == normal
        home.hide()
        mark.set_theme(light=True)
        home.show()
        app.processEvents()
        assert anim.state() == QAbstractAnimation.State.Stopped
        assert home.graphicsEffect() is None and mark.pixmap().toImage() != normal
    finally:
        home.close()
