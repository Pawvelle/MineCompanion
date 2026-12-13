"""Home mark interaction in Qt, with no model or game session."""

import pytest


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_WRAPPER", "1")
    monkeypatch.setenv("MINECOMPANION_REDUCE_MOTION", "0")
    qt = pytest.importorskip("PySide6.QtWidgets")
    return qt.QApplication.instance() or qt.QApplication([])


@pytest.mark.parametrize(("size", "light"), [(104, False), (86, True)])
def test_click_blinks_once_and_restarts_idle(qt_app, monkeypatch, size, light):
    from PySide6.QtCore import QAbstractAnimation, Qt
    from PySide6.QtTest import QTest

    from desktop.intro import BLINK_MS, WelcomeMark

    monkeypatch.setenv("MINECOMPANION_REDUCE_MOTION", "1")
    monkeypatch.setattr("desktop.intro.random.random", lambda: 0.0)
    mark = WelcomeMark(size=size)
    mark.set_theme(light, motion=True)
    mark.show()
    try:
        qt_app.processEvents()
        normal = mark.pixmap().toImage()
        assert normal.width() == normal.height() == size * normal.devicePixelRatio()
        assert mark.idle.isActive()
        QTest.mouseClick(mark, Qt.MouseButton.RightButton)
        assert mark.animation.state() == QAbstractAnimation.State.Stopped

        # Force the next automatic blink to be a double, then click between blinks.
        mark.idle.stop()
        mark.idle.timeout.emit()
        mark.animation.setCurrentTime(BLINK_MS)
        assert mark.second and mark.idle.isActive()
        QTest.mouseClick(mark, Qt.MouseButton.LeftButton)
        assert mark.animation.state() == QAbstractAnimation.State.Running
        assert not mark.idle.isActive() and not mark.second
        mark.animation.setCurrentTime(73)
        assert mark.pixmap().toImage() != normal
        mark.animation.setCurrentTime(BLINK_MS)
        assert mark.pixmap().toImage() == normal
        assert mark.idle.isActive() and 4000 <= mark.idle.interval() <= 9000
        assert not mark.second
    finally:
        mark.close()


def test_rapid_click_restarts_and_hiding_resets_mark(qt_app):
    from PySide6.QtCore import QAbstractAnimation, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QWidget

    from desktop.intro import WelcomeMark

    home = QWidget()
    mark = WelcomeMark(home)
    home.show()
    try:
        qt_app.processEvents()
        normal = mark.pixmap().toImage()
        assert not normal.isNull() and mark.idle.isActive()
        QTest.mouseClick(mark, Qt.MouseButton.LeftButton)
        mark.animation.setCurrentTime(70)
        QTest.mouseDClick(mark, Qt.MouseButton.LeftButton)
        assert mark.animation.currentTime() < 70 and not mark.idle.isActive()
        mark.animation.setCurrentTime(70)
        assert mark.pixmap().toImage() != normal
        home.hide()
        assert not mark.idle.isActive() and mark.pixmap().toImage() == normal
        assert mark.animation.state() == QAbstractAnimation.State.Stopped
        home.show()
        qt_app.processEvents()
        assert mark.idle.isActive()
        assert mark.animation.state() == QAbstractAnimation.State.Stopped
    finally:
        home.close()
