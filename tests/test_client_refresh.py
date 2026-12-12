"""Offline launcher checks. Synthetic snapshots, no model requests or game login."""

from time import monotonic

import pytest

from companion.controller import ControllerStatus, LogEntry
from companion.schemas import State
from desktop.discovery import World
from desktop.launch_view import overview
from desktop.profiles import LauncherProfile


def preview(status=ControllerStatus(), world=World(""), files_ok=True, profile=None):
    return overview(
        status,
        world,
        profile or LauncherProfile(),
        files_ok=files_ok,
        preset=False,
        issue="",
        bridge_error="",
    )


def test_home_prioritizes_specific_remedy_and_actual_connection():
    assert preview(files_ok=False).page == 2
    assert preview(world=World("", reason="manual")).page == 3
    assert "Esc" in preview(world=World("", "Alex", reason="lan")).hint
    assert preview(profile=LauncherProfile(manual=True)).page == 3
    assert "加载" in preview(ControllerStatus(lifecycle="starting", model="loading")).title
    assert "重新连接" in preview(ControllerStatus(lifecycle="running", auth="connected")).title
    game = State(connected=True, username="Buddy", version="26.1")
    assert "按 G" in preview(ControllerStatus(lifecycle="running", game=game)).hint
    assert "日志" in preview(ControllerStatus(lifecycle="error", error="x" * 300)).hint
    assert (
        "费用"
        in preview(
            world=World("LAN", "Alex", 34567), profile=LauncherProfile(provider="deepseek")
        ).hint
    )


def test_brand_is_rasterized_from_the_same_artwork():
    pytest.importorskip("PySide6.QtSvg")
    from PySide6.QtGui import QImage

    from desktop.brand import render_icon
    from desktop.discovery import ROOT

    logo = ROOT / "client-mod/src/main/resources/assets/minecompanion_client/icon.png"
    fabric = QImage(str(logo))
    reference = render_icon(128)
    assert fabric.size() == reference.size()
    for x, y in ((0, 0), (24, 64), (64, 64), (80, 30), (64, 117)):
        assert fabric.pixelColor(x, y) == reference.pixelColor(x, y)
    for size in (16, 32, 128, 1024):
        image = render_icon(size)
        assert image.pixelColor(size // 2, size // 2).alpha() == 255
        assert image.pixelColor(0, 0).alpha() == 0


def test_compact_launch_navigation_and_filtered_logs(monkeypatch, tmp_path):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    w = Window(MockController())
    try:
        w.resize(750, 510)
        w.show()
        app.processEvents()
        assert not w.sidebar.isVisible() and w.status.height() >= w.status.fontMetrics().height()
        assert w.connect_button.height() >= 44
        assert abs(w.summary.geometry().center().x() - w.home.width() // 2) < 3
        for dest, field in ((5, w.persona_combo), (6, w.max_steps_spin), (1, w.output)):
            w.navigation.button(dest).click()
            assert w.sidebar.isVisible() and field.isVisible()
        entries = [
            LogEntry("2026-01-01T10:10:10", "system", "等待世界"),
            LogEntry("2026-01-01T10:10:11", "chat", "你好", "Alex"),
            LogEntry("2026-01-01T10:10:12", "error", "连接中断"),
        ]
        w.render(ControllerStatus(simulated=True), entries)
        w.log_filter.setCurrentIndex(w.log_filter.findData("chat"))
        assert "Alex" in w.output.toPlainText() and "中断" not in w.output.toPlainText()
        w.log_search.setText("等待")
        assert not w.output.toPlainText()
        w.log_filter.setCurrentIndex(0)
        assert "10:10:10" in w.output.toPlainText()
        w.navigation.button(0).click()
        assert not w.sidebar.isVisible()

        w._navigate(3)
        w.manual.setChecked(True)
        assert w.owner_edit.isVisible() and w.mc_port_spin.isVisible()
        w.manual.setChecked(False)
        assert not w.owner_edit.isVisible() and not w.mc_port_spin.isVisible()

        # Only save a synthetic profile. Never run the connection test.
        monkeypatch.setattr("desktop.app.store_api_key", lambda *_: False)
        w._navigate(2)
        w.provider_combo.setCurrentIndex(w.provider_combo.findData("deepseek"))
        assert not w.gguf_edit.isVisible() and "费用" in w.cost_note.text()
        w.api_key_edit.setText("test-only")
        w.save_profile_button.click()
        assert "钥匙串" in w.statusBar().currentMessage()
        assert not w.sidebar.isVisible()
        assert "test-only" not in (tmp_path / "launcher-config.json").read_text()
    finally:
        w.close()
        end = monotonic() + 4
        while not w.closed and monotonic() < end:
            QTest.qWait(20)
        assert w.closed
