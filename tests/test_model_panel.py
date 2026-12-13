"""Qt tests with a synthetic GGUF and MockTransport. No external service or login."""

import hashlib
import struct
from pathlib import Path
from time import monotonic

import httpx
import pytest

from companion.model_store import ModelSpec, ModelStore, State

pytest.importorskip("PySide6.QtWidgets")


def test_no_implicit_download_and_immediate_use(monkeypatch, tmp_path):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox

    from companion.controller import ApplicationController
    from desktop.app import Window
    from desktop.profiles import load_profile

    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    payload = struct.pack("<4sIQQ", b"GGUF", 3, 1, 2) + bytes(4096)
    spec = ModelSpec(
        "owner/test",
        "mock.gguf",
        "a" * 40,
        len(payload),
        hashlib.sha256(payload).hexdigest(),
        "Apache-2.0",
    )
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(200, stream=httpx.ByteStream(payload))

    store = ModelStore(tmp_path / "models", spec=spec, transport=httpx.MockTransport(reply))
    monkeypatch.setattr("desktop.model_panel.ModelStore", lambda folder: store)
    app = QApplication.instance() or QApplication([])
    window = Window(ApplicationController())
    window.show()
    panel = window.local_models

    def wait_for(predicate):
        until = monotonic() + 5
        while not predicate() and monotonic() < until:
            app.processEvents()
            QTest.qWait(20)
        assert predicate()

    try:
        window.navigation.button(2).click()
        wait_for(lambda: not panel.job)
        assert store.snapshot.state == State.MISSING and not requests
        window.gguf_edit.setText(str(tmp_path / "none.gguf"))
        assert window._save_current_profile()
        panel.primary.click()
        wait_for(lambda: not panel.job)
        assert len(requests) == 1 and panel.ready()
        assert Path(load_profile().gguf_path) == store.target
        assert window.gguf_edit.text() == str(store.target)
        assert panel.remove.isEnabled()
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
        panel.remove.click()
        assert store.target.is_file() and not panel.job
        original = tmp_path / "custom.gguf"
        original.write_bytes(payload)
        panel.start("import_model", original)
        wait_for(lambda: not panel.job)
        assert Path(load_profile().gguf_path) == original
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
        panel.remove.click()
        wait_for(lambda: not panel.job)
        assert original.read_bytes() == payload and not store.target.exists()
    finally:
        window.close()
        wait_for(lambda: window.closed and not window.worker.thread.is_alive())


def test_external_removal_and_failed_resume_controls(monkeypatch, tmp_path):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from companion.controller import ApplicationController
    from desktop.model_panel import ModelPanel
    from desktop.worker import ControllerWorker

    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    payload = struct.pack("<4sIQQ", b"GGUF", 3, 1, 2) + bytes(4096)
    spec = ModelSpec(
        "owner/test",
        "mock.gguf",
        "a" * 40,
        len(payload),
        hashlib.sha256(payload).hexdigest(),
        "Apache-2.0",
    )
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(404)

    store = ModelStore(tmp_path, spec=spec, transport=httpx.MockTransport(reply))
    store.target.write_bytes(payload)
    monkeypatch.setattr("desktop.model_panel.ModelStore", lambda folder: store)
    app = QApplication.instance() or QApplication([])
    worker = ControllerWorker(ApplicationController())
    panel = ModelPanel(worker, str(tmp_path))
    selections = []
    panel.selected.connect(selections.append)
    panel.show()

    def wait_for(predicate):
        until = monotonic() + 5
        while not predicate() and monotonic() < until:
            app.processEvents()
            panel.refresh(False)
            QTest.qWait(20)
        assert predicate()

    try:
        wait_for(lambda: not panel.job)
        assert panel.ready()
        store.target.unlink()
        panel.primary.click()
        wait_for(lambda: not panel.job)
        assert not selections and not requests and store.snapshot.state == State.MISSING
        store.target.write_bytes(payload)
        panel.start("scan")
        wait_for(lambda: not panel.job)
        assert panel.ready()
        store.target.unlink()
        wait_for(lambda: not panel.job and store.snapshot.state == State.MISSING)
        assert not requests and not panel.ready()
        store.partial.write_bytes(payload[:17])
        panel.primary.click()
        wait_for(lambda: not panel.job)
        assert len(requests) == 1 and store.snapshot.error == "response"
        assert panel.secondary.isVisible() and panel.secondary.isEnabled()
        panel.secondary.click()
        wait_for(lambda: not panel.job)
        assert not store.partial.exists() and store.snapshot.state == State.MISSING
    finally:
        panel.shutdown()
        panel.close()
        worker.close()
        worker.thread.join(2)
        assert not worker.thread.is_alive()
