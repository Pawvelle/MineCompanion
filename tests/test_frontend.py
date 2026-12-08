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
