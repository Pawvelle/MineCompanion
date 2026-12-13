"""Synthetic Bridge pipe, no Microsoft sign-in or real credentials."""

import asyncio
from time import monotonic
from types import SimpleNamespace

import pytest

from companion.controller import ApplicationController
from companion.processes import drain


async def test_device_code_is_transient_and_not_in_logs(capsys):
    pipe = asyncio.StreamReader()
    pipe.feed_data(b"MC_DEVICE TEST1234\nMC_DEVICE https://example.invalid\nprivate\n")
    pipe.feed_eof()
    controller = ApplicationController()
    shown = []
    controller.device_prompt = shown.append
    await drain(SimpleNamespace(stdout=pipe), controller._device_login)
    assert shown == ["TEST1234"]
    assert controller.get_status().auth == "device_login"
    assert "TEST1234" not in repr((controller.get_status(), controller.get_logs()))
    assert not capsys.readouterr().err


def test_queued_device_code_survives_stale_refresh(monkeypatch, tmp_path):
    """A controller snapshot can predate delivery of the one-shot Qt signal."""
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    controller = ApplicationController()
    window = Window(controller)
    window.timer.stop()
    window.show()
    try:
        controller.update(lifecycle="starting", auth="connecting")
        stale = controller.get_status()
        window.worker.submit(controller._device_login, "TEST1234").result(timeout=3)
        app.processEvents()
        assert "TEST1234" in window.sign_in.text()
        window.render(stale, [])
        waiting = controller.get_status()
        window.render(waiting, [])
        assert not window.sign_in.isHidden() and "TEST1234" in window.sign_in.text()

        controller.update(auth="connected")
        window.render(waiting, [])
        assert window.sign_in.isHidden() and not window.sign_in.text()
    finally:
        controller.update(lifecycle="idle", auth="idle")
        window.timer.start()
        window.close()
        deadline = monotonic() + 5
        while window.worker.thread.is_alive() and monotonic() < deadline:
            QTest.qWait(20)
        assert window.closed and not window.worker.thread.is_alive()
