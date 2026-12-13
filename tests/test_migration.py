"""Memory imports using isolated old and new data directories."""

import json
import os
import threading
from time import monotonic

import pytest

from companion import migration
from companion.memory import Memory


@pytest.fixture
def layout(tmp_path, monkeypatch):
    project = tmp_path / "旧 项目"
    data = tmp_path / "新 数据"
    monkeypatch.setenv("MINECOMPANION_HOME", str(data))
    local = project / ".local"
    local.mkdir(parents=True)
    return project, local, data


def test_memory_reopens_scoped_and_skips_existing(layout):
    project, local, data = layout
    path = local / "memory.json"
    Memory(path).set_preference("Steve", "owner_title", "小桃")
    session = Memory.for_session(path, "Steve", "Bot", "a" * 64)
    session.set_preference("Steve", "favorite", "云杉木")
    session.set_note("Steve", "猫", "奶盖")
    (local / "private.json").write_text("unrelated")
    session.path.with_name("secrets.json").write_text("unrelated")
    assert migration.import_memory(project) == (3, 0)
    assert not list(data.rglob("private.json")) and not list(data.rglob("secrets.json"))
    restored = Memory.for_session(data / "memory.json", "Steve", "Bot", "a" * 64)
    assert restored.snapshot_for("Steve") == session.snapshot_for("Steve")
    restored.set_preference("Steve", "favorite", "橡木")
    assert migration.import_memory(project) == (0, 3)
    assert restored.get_preferences("Steve")["favorite"] == "橡木"
    assert session.get_preferences("Steve")["favorite"] == "云杉木"
    assert Memory.for_session(data / "memory.json", "Steve", "Bot", "b" * 64).notes == {}
    if os.name == "posix":
        assert not any(p.stat().st_mode & 0o077 for p in data.rglob("*.json"))


@pytest.mark.parametrize(
    "payload",
    [
        b"{}",
        b"not json",
        b'{"version":4,"notes":{}}',
        b'{"version":3,"notes":{},"api_key":"mock"}',
        b'{"version":3,"notes":false}',
        pytest.param(b"[]" + b" " * migration.MAX_BYTES, id="oversized-memory"),
    ],
)
def test_invalid_source_never_publishes_partial_data(layout, payload):
    project, local, data = layout
    (local / "memory.json").write_text("[]")
    scoped = local / "memory.json.d" / ("0" * 64)
    scoped.mkdir(parents=True)
    (scoped / "profile.json").write_bytes(payload)
    with pytest.raises(ValueError):
        migration.import_memory(project)
    assert not list(data.rglob("*.json"))
    assert not list(data.glob(".memory-import-*"))


def test_concurrent_write_kept_and_previous_import_rolled_back(layout, monkeypatch):
    project, local, data = layout
    original = local / "memory.json"
    original.write_text(json.dumps([{"player": "Steve", "text": "hello", "reply": "hi"}]))
    Memory.for_session(original, "Steve", "Bot", "a" * 64).set_note("Steve", "猫", "奶盖")
    link = os.link

    def race(pending, target):
        if target.name != "memory.json":
            assert (data / "memory.json").is_file()
            target.write_bytes(b"concurrent file")
        link(pending, target)

    monkeypatch.setattr(os, "link", race)
    with pytest.raises(FileExistsError):
        migration.import_memory(project)
    assert not (data / "memory.json").exists() and original.exists()
    assert [p.read_bytes() for p in data.rglob("*.json")] == [b"concurrent file"]


@pytest.mark.skipif(os.name == "nt", reason="Symlink creation may require additional rights")
@pytest.mark.parametrize("side", ["source", "destination"])
def test_linked_memory_folder_refused(layout, tmp_path, side):
    project, local, data = layout
    Memory.for_session(local / "memory.json", "Steve", "Bot", "a" * 64).set_note(
        "Steve", "猫", "奶盖"
    )
    data.mkdir()
    external = tmp_path / "external"
    if side == "source":
        (local / "memory.json.d").rename(external)
        (local / "memory.json.d").symlink_to(external, target_is_directory=True)
    else:
        external.mkdir()
        (data / "memory.json.d").symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError):
        migration.import_memory(project)


def test_frozen_ui_requires_confirmation_and_waits_on_close(layout, monkeypatch):
    project, local, data = layout
    (local / "memory.json").write_text("[]")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.controller import ApplicationController
    from desktop import app

    monkeypatch.setattr(app, "frozen", lambda: True)
    monkeypatch.setattr(app, "inventory", lambda: [])
    monkeypatch.setattr(app, "review", lambda: ("mock", None))
    monkeypatch.setattr(qt.QFileDialog, "getExistingDirectory", lambda *a, **kw: str(project))
    choices = iter([qt.QMessageBox.StandardButton.No, qt.QMessageBox.StandardButton.Yes])
    monkeypatch.setattr(qt.QMessageBox, "question", lambda *a: next(choices))
    original = migration.import_memory
    started = threading.Event()
    release = threading.Event()

    def slow_import(source):
        started.set()
        assert release.wait(5)
        return original(source)

    monkeypatch.setattr(migration, "import_memory", slow_import)
    application = qt.QApplication.instance() or qt.QApplication([])
    controller = ApplicationController()
    window = app.Window(controller)

    def wait_until(predicate):
        end = monotonic() + 5
        while not predicate() and monotonic() < end:
            application.processEvents()
            QTest.qWait(20)
        assert predicate()

    try:
        window.show()
        window._navigate(6)
        window.memory_import.click()
        assert not window.migration_job and not (data / "memory.json").exists()
        window.memory_import.click()
        wait_until(started.is_set)
        assert not window.memory_import.isEnabled() and not window.connect_button.isEnabled()
        window.close()
        QTest.qWait(200)
        assert not window.closed
    finally:
        release.set()
        window.close()
        wait_until(lambda: window.closed)
    assert (data / "memory.json").read_bytes() == b"[]"
