"""Explicit, isolated checks of the installed Qt client. No test server or game login."""

import json
import os
import stat
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication

from companion.model_store import State
from companion.paths import user_paths
from companion.providers import LOCAL_PROBE_TIMEOUT

from .app import Window
from .prism import digest, inspect_mod, install
from .profiles import load_profile, profile_path


def _require(condition: object, reason: str) -> None:
    if not condition:
        raise RuntimeError(reason)


def _mods(home: Path) -> None:
    # Use only fresh instance metadata and the two real installed JARs. Force a
    # filesystem failure on the second replacement, without mocking os.replace.
    with TemporaryDirectory(prefix="独立实例 ", dir=home) as temp:
        root = Path(temp).resolve()
        (root / "minecraft").mkdir()
        components = [
            {"uid": "net.minecraft", "version": "26.1"},
            {"uid": "net.fabricmc.fabric-loader", "version": "0.20.1"},
        ]
        (root / "mmc-pack.json").write_text(json.dumps({"components": components}), "utf-8")
        first = inspect_mod(root)
        _require(len(first.changes) == 2, "missing bundled JARs")
        install(first)
        _require(not inspect_mod(root).changes, "install verification failed")
        for change in first.changes:
            with change.target.open("ab") as stream:
                stream.write(b"acceptance fixture")
        repair = inspect_mod(root)
        _, second = repair.changes
        if os.name == "nt":
            second.target.chmod(stat.S_IREAD)
        else:
            os.chflags(second.target, stat.UF_IMMUTABLE)
        try:
            try:
                install(repair)
            except PermissionError:
                _require(inspect_mod(root) == repair, "rollback changed files")
            else:
                raise RuntimeError("expected second JAR write failure")
        finally:
            if os.name == "nt":
                second.target.chmod(stat.S_IREAD | stat.S_IWRITE)
            else:
                os.chflags(second.target, 0)
        backup = install(repair)
        _require(backup and not inspect_mod(root).changes, "repair failed")
        for change in repair.changes:
            _require(digest(backup.parent / change.target.name) == change.before, "bad backup")


def _wait(check: Callable[[], bool], timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() >= deadline:
            raise TimeoutError("installed UI check timed out")
        QApplication.processEvents()
        time.sleep(0.02)


def _online(window: Window) -> None:
    # A synthetic credential in the in-memory backend. Never click an online test.
    provider = window.provider_combo
    provider.setCurrentIndex(provider.findData("openai"))
    window.base_url_edit.setText("https://provider.invalid/v1")
    value = os.urandom(16).hex()
    window.api_key_edit.setText(value)
    _require(window._save_current_profile(), "online profile rejected")
    _require(value not in profile_path().read_text("utf-8"), "credential in profile")
    window.base_url_edit.setText("https://another.invalid/v1")
    _require(not window.api_key_edit.text(), "cross-service credential")
    window.base_url_edit.setText("https://provider.invalid/v1")
    window.base_url_edit.clearFocus()
    _require(window.api_key_edit.text() == value, "credential lookup failed")
    provider.setCurrentIndex(provider.findData("local"))
    _require(window._save_current_profile(), "local profile rejected")


def installed_ui(window: Window, stage: str) -> dict:
    """Two launches separated by real process exit, followed by offline reuse."""
    home = user_paths().data
    _require(os.getenv("MINECOMPANION_NO_KEYRING") == "1", "test keyring required")
    _require(home.name.startswith("MC-验收-"), "disposable test home required")
    window.navigation.button(2).click()
    panel = window.local_models
    store = panel.store
    _wait(lambda: panel.job is None)
    _require(store.directory.resolve() == home / "models", "unexpected test directory")
    result = {"stage": stage, "bytes": store.snapshot.completed}
    if stage == "begin":
        _require(store.snapshot.state == State.MISSING, "expected a clean model library")
        _online(window)
        for button in (panel.secondary, panel.primary):
            panel.primary.click()
            _wait(lambda: store.snapshot.completed >= 4_000_000 or panel.job is None)
            _require(panel.job is not None, "transfer did not start")
            button.click()
            _wait(lambda: panel.job is None)
            if button == panel.secondary:
                _require(not store.partial.exists(), "cancel left a partial file")
        _require(store.snapshot.state == State.PAUSED, "pause failed")
        result.update(cancelled=True, paused=store.partial.stat().st_size, credential=True)
    elif stage == "resume":
        _require(store.snapshot.state == State.PAUSED, "resume state missing")
        panel.primary.click()
        _wait(lambda: (panel.progress.value() > 0 and store.snapshot.speed > 0) or not panel.job)
        _require(store.snapshot.speed > 0, "real transfer rate missing")
        result["progress"] = panel.progress.value()
        _wait(lambda: panel.job is None, 1800)
        _require(panel.ready() and store.snapshot.managed, "download did not verify")
        _require(Path(load_profile().gguf_path) == store.target, "model was not selected")
        started = time.monotonic()
        window.test_model_button.click()
        _wait(lambda: window.model_check_future is None, LOCAL_PROBE_TIMEOUT + 20)
        result["probe_seconds"] = round(time.monotonic() - started, 2)
        message = window.test_result_label.text()
        if not message.startswith("[通过]"):
            categories = (
                "加载超时",
                "提前退出",
                "连接测试超时",
                "响应超时",
                "决策 JSON",
                "连接失败",
            )
            kind = next((name for name in categories if name in message), "other")
            # Persist only a category, without echoing a provider response or path.
            (home / "probe-status.json").write_text(
                json.dumps({"category": kind, "seconds": result["probe_seconds"]}), "utf-8"
            )
            raise RuntimeError("immediate inference failed")
        result.update(
            immediate_inference=True,
            total=store.target.stat().st_size,
            range_start=store.accepted_offset,
        )
    elif stage == "reuse":
        _require(panel.ready() and store.snapshot.managed, "model did not survive reinstall")
        result["reused"] = True
    elif stage == "mods":
        _mods(home)
        result["mods"] = "installed, verified, rolled back, repaired, backups verified"
    else:
        raise ValueError("unknown test stage")
    return result
