import os
from time import monotonic

import pytest


def test_mock_desktop_buttons_and_shutdown(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    window = Window(MockController())
    window.show()

    def await_ui(predicate):
        deadline = monotonic() + 4
        while not predicate() and monotonic() < deadline:
            app.processEvents()
            QTest.qWait(20)
        assert predicate()

    try:
        assert "模拟模式" in window.findChild(qt.QLabel, "mode").text()
        window.connect_button.click()
        await_ui(lambda: "任务 follow" in window.details.text())
        assert "生命 20" in window.details.text() and "饥饿 20" in window.details.text()
        window.cancel_button.click()
        await_ui(lambda: "任务 空闲" in window.details.text())
        assert "动作已停止" in window.output.toPlainText()
        window.disconnect_button.click()
        await_ui(lambda: window.status.text() == "未连接")
    finally:
        window.close()
        await_ui(lambda: window.closed and not window.worker.thread.is_alive())


def test_sidebar_and_contextual_fields(monkeypatch, tmp_path):
    """Offline UI only. Never start a model, join a game or update a Mod."""
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    window = Window(MockController())
    window.resize(750, 510)
    window.show()
    try:
        app.processEvents()
        assert window.navigation.checkedId() == 0
        assert window.connect_button.isVisible() and not window.tabs.isVisible()
        window.navigation.button(2).click()
        assert window.gguf_edit.isVisible() and not window.api_key_edit.isVisible()
        window.provider_combo.setCurrentIndex(window.provider_combo.findData("deepseek"))
        assert window.api_key_edit.isVisible() and not window.gguf_edit.isVisible()
        assert "费用" in window.cost_note.text()
        window.provider_combo.setCurrentIndex(window.provider_combo.findData("local"))
        assert window.llama_server_edit.isVisible() and not window.base_url_edit.isVisible()
        window.navigation.button(3).click()
        assert not window.mc_host_edit.isVisible()
        window.manual.click()
        assert window.mc_host_edit.isVisible() and window.owner_edit.isVisible()
        window.navigation.button(4).click()
        assert window.instances.isVisible() and not window.save_profile_button.isVisible()
        window.navigation.button(1).click()
        assert window.output.isVisible() and window.output.isReadOnly()
        window.pages.setCurrentIndex(0)
        assert window.navigation.checkedId() == 0
    finally:
        window.close()
        deadline = monotonic() + 4
        while window.worker.thread.is_alive() and monotonic() < deadline:
            app.processEvents()
            QTest.qWait(20)
        assert window.closed and not window.worker.thread.is_alive()
