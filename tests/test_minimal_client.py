"""Client-only regressions with a mock controller, synthetic state and isolated preferences."""

import json
from time import monotonic

import pytest

from companion.controller import ControllerStatus, LogEntry

pytest.importorskip("PySide6.QtSvg")


@pytest.fixture
def mock_window(monkeypatch, tmp_path):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from companion.mock_controller import MockController
    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    w = Window(MockController())
    try:
        w.show()
        app.processEvents()
        yield w
    finally:
        w.close()
        end = monotonic() + 4
        while not w.closed and monotonic() < end:
            QTest.qWait(20)
        assert w.closed


def test_optional_appearance_preferences_are_independent(mock_window, tmp_path):
    from desktop.appearance import preferences

    w = mock_window
    w.navigation.button(7).click()
    assert w.theme_combo.isVisible() and not w.save_profile_button.isVisible()
    assert preferences() == ("dark", False)
    dark = w.mark.pixmap().toImage()
    w.theme_combo.setCurrentIndex(w.theme_combo.findData("light"))
    assert w.mark.pixmap().toImage() != dark
    w.skin_combo.setCurrentIndex(1)
    assert preferences() == ("light", True)
    w.theme_combo.setCurrentIndex(w.theme_combo.findData("system"))
    path = tmp_path / "appearance.json"
    assert json.loads(path.read_text()) == {"theme": "system", "game_skin": True}
    assert not (tmp_path / "launcher-config.json").exists()
    for invalid in ("null", "{", '{"theme":"invalid","game_skin":"true"}'):
        path.write_text(invalid)
        assert preferences() == ("dark", False)


def test_overview_logs_keep_detail_and_chat_opt_in(mock_window):
    w = mock_window
    w.navigation.button(1).click()
    w._client_endpoint_text = "本机端口 12345"
    error = "connect ECONNREFUSED 127.0.0.1:12345\ntrace"
    w.render(
        ControllerStatus(simulated=True, lifecycle="error", error=error),
        [
            LogEntry("2026-01-01T00:00:00", "system", "开始连接"),
            LogEntry("2026-01-01T00:00:01", "chat", "你好", "Alex"),
            LogEntry("2026-01-01T00:00:02", "error", error),
        ],
    )
    events = w.output.toPlainText()
    assert not w.client_info_label.isVisible() and "12345" not in events
    assert "开始连接" in events and "你好" not in events and events.count("连接被拒绝") == 1
    w.diagnostics.click()
    assert w.client_info_label.isVisible() and w.output.toPlainText().count(error) == 1
    w.log_filter.setCurrentIndex(w.log_filter.findData("all"))
    assert "你好" in w.output.toPlainText()
    w.diagnostics.click()
    assert "trace" not in w.output.toPlainText()


def test_one_primary_action_during_start_and_stop(mock_window):
    w = mock_window
    for stage, action, enabled in (
        ("idle", "启动伙伴", True),
        ("starting", "取消启动", True),
        ("running", "停止伙伴", True),
        ("stopping", "停止伙伴", False),
    ):
        w.render(ControllerStatus(lifecycle=stage, simulated=True), [])
        buttons = (w.resolve, w.connect_button, w.disconnect_button)
        visible = [b for b in buttons if b.isVisible()]
        assert len(visible) == 1 and visible[0].text().strip() == action
        assert visible[0].isEnabled() == enabled


def test_kit_svg_and_png_use_the_same_line_mark():
    from PySide6.QtGui import QImage

    from desktop.brand import mark_svg, render_icon
    from desktop.discovery import ROOT

    for name, light, mono in (
        ("black", True, True),
        ("white", False, True),
        ("mark-on-dark", False, False),
        ("mark-on-light", True, False),
    ):
        path = ROOT / "brand" / name
        data = path.with_suffix(".svg").read_bytes()
        assert data == mark_svg(light=light, mono=mono)
        for feature in ("eyes", "clip", "fringe", "blush"):
            assert f'id="{feature}"'.encode() in data
        assert b'id="grass"' not in data and b"Gradient" not in data
        image = QImage(str(path.with_suffix(".png")))
        assert image.width() == image.height() == 1024 and image.hasAlphaChannel()
        # Both eyes must remain opaque against the unfilled face.
        foreground = "#000000" if light and mono else "#ffffff" if mono else None
        for x, y in ((262, 583), (393, 651)):
            pixel = image.pixelColor(x, y)
            assert pixel.alpha() == 255
            if foreground:
                assert pixel.name() == foreground
        assert image.pixelColor(327, 617).alpha() == 0
    assert mark_svg(compact=True) != mark_svg()
    for size in (16, 32):
        assert render_icon(size) == render_icon(size, compact=True)


def test_dock_identity_links_only_to_the_requested_runtime(tmp_path):
    import os
    import plistlib
    import shlex
    import sys

    from scripts.build_app import dock_identity

    if sys.platform != "darwin":
        pytest.skip("macOS development bundle")
    root = tmp_path.resolve() / "test project's files"
    app = root / "MineCompanion.app"
    icon = app / "Contents/Resources/Companion.icns"
    icon.parent.mkdir(parents=True)
    icon.write_bytes(b"test")
    contents = root / ".local/qt.noindex/MineCompanion.app/Contents"
    for name in ("first", "second"):
        python = root / name
        python.touch()
        dock_identity(app, python)
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        assert info["CFBundleName"] == "MineCompanion"
        assert (contents / "MacOS/MineCompanion").resolve() == python
        assert (contents / "Resources/Companion.icns").samefile(icon)
        opener = contents / "MacOS" / info["CFBundleExecutable"]
        assert os.access(opener, os.X_OK)
        assert shlex.split(opener.read_text().splitlines()[1]) == [
            "exec",
            "/usr/bin/open",
            str(app),
        ]
    unrelated = plistlib.dumps(dict(CFBundleIdentifier="example.unrelated"))
    (contents / "Info.plist").write_bytes(unrelated)
    with pytest.raises(ValueError, match="Quick Launch"):
        dock_identity(app, python)
    assert (contents / "Info.plist").read_bytes() == unrelated


def test_prism_checks_wait_for_settings(monkeypatch, tmp_path):
    from unittest.mock import Mock

    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from companion.controller import ApplicationController
    from desktop.app import Window

    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    review = Mock(return_value=("模拟检查", None))
    inventory = Mock(return_value=[])
    monkeypatch.setattr("desktop.app.review", review)
    monkeypatch.setattr("desktop.app.inventory", inventory)
    app = QApplication.instance() or QApplication([])
    w = Window(ApplicationController())
    try:
        w.show()
        app.processEvents()
        w._navigate(1)
        assert w.update_job is None and w.inventory_job is None
        w._navigate(2)
        w._navigate(4)
        end = monotonic() + 3
        while (w.update_job or w.inventory_job) and monotonic() < end:
            QTest.qWait(20)
        assert w.mod_status.text() == "模拟检查"
        review.assert_called_once_with()
        inventory.assert_called_once_with()
    finally:
        w.close()
        end = monotonic() + 4
        while not w.closed and monotonic() < end:
            QTest.qWait(20)
        assert w.closed


def test_rose_marks_and_themed_state_dots_stay_in_sync():
    from desktop.appearance import DARK, LIGHT
    from desktop.brand import mark_svg, render_icon

    for light, theme in ((False, DARK), (True, LIGHT)):
        for compact in (True, False):
            data = mark_svg(light=light, compact=compact)
            assert theme["accent"].upper().encode() in data
            assert b'id="clip"' in data and b'id="grass"' not in data
            assert (b'id="blush"' in data) != compact
            assert (b'id="fringe"' in data) != compact
            assert data.count(b"scale(1 1)") == 2
        assert theme["accent"] != theme["text"]
    for size in (16, 32, 64, 128, 256):
        tile = render_icon(size)
        assert tile == render_icon(size, light=True)
        assert tile.pixelColor(0, 0).alpha() == 0
        assert tile.pixelColor(size // 2, size // 2).alpha() == 255
