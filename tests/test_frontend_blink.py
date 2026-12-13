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


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("language", ["zh", "en"])
def test_opening_preserves_time_across_theme_and_language(
    qt_app, monkeypatch, tmp_path, theme, language
):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop import appearance, i18n
    from desktop.app import Window
    from desktop.intro import OPENING_MS

    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    previous = "en" if i18n.is_english() else "zh"
    i18n.save_language(language)
    appearance.save_preferences(theme, False)
    window = Window(MockController())
    overlay = window.opening
    try:
        assert not overlay.deadline.isActive() and not overlay.clock.isValid()
        window.show()
        qt_app.processEvents()
        assert window.light == (theme == "light")
        assert window.language_combo.currentData() == language
        assert overlay.deadline.interval() == OPENING_MS == 2800
        assert overlay.deadline.timerType() == Qt.TimerType.PreciseTimer
        overlay.ready()
        overlay.leave.setCurrentTime(600)
        timer_id = overlay.deadline.timerId()
        window.theme_combo.setCurrentIndex(
            window.theme_combo.findData("light" if theme == "dark" else "dark")
        )
        window.language_combo.setCurrentIndex(int(language == "zh"))
        assert window.light == (theme == "dark")
        assert window.language_combo.currentData() != language
        assert not overlay.done and overlay.isVisible()
        assert overlay.deadline.isActive() and overlay.deadline.timerId() == timer_id
        assert overlay.leave.currentTime() == 600 and overlay.leave.endValue() == OPENING_MS
        overlay.leave.setCurrentTime(overlay.leave.duration())
        assert overlay.done and not overlay.deadline.isActive()
    finally:
        window.close()
        for _ in range(200):
            if window.closed:
                break
            QTest.qWait(20)
        i18n.set_language(previous)
        assert window.closed


def test_slow_scan_cannot_shorten_or_restart_the_opening(qt_app):
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QWidget

    from desktop.intro import ENTER_MS, FADE_MS, HOLD_MS, OPENING_MS, StartupOverlay

    window = QWidget()
    overlay = StartupOverlay(window)
    overlay.begin(False, "#1c1c1d", True)
    try:
        window.show()
        qt_app.processEvents()
        overlay.enter.setCurrentTime(ENTER_MS + HOLD_MS)
        assert not overlay.loaded and not overlay.done
        assert overlay.leave.state() == QAbstractAnimation.State.Running
        assert overlay.leave.duration() == FADE_MS
        assert overlay.leave.endValue() == OPENING_MS
        overlay.leave.setCurrentTime(200)
        overlay.ready()
        assert overlay.leave.currentTime() == 200
        overlay.deadline.timeout.emit()
        assert overlay.done and not overlay.isVisible()
    finally:
        window.close()
