"""Explicit, isolated checks of the installed Qt client. No test server or game login."""

import asyncio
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


def measure_opening(window: Window) -> dict:
    """Measure the visible overlay separately from interpreter and window startup."""
    from .intro import OPENING_MS

    opening = window.opening
    if opening.done:
        return {"skipped": True}
    end = time.monotonic() + 6
    while not opening.done:
        _require(time.monotonic() < end, "opening did not finish")
        QApplication.processEvents()
        time.sleep(0.001)
    _require(opening.clock.isValid(), "opening was skipped before first paint")
    return {
        "target_ms": OPENING_MS,
        "elapsed_ms": opening.clock.elapsed(),
        "theme": "light" if window.light else "dark",
        "language": window.language_combo.currentData(),
    }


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
    if stage == "language":
        return {"stage": stage, **_architect(window, home, world=False, bilingual=True)}
    if stage in ("architect", "architect-world"):
        return {"stage": stage, **_architect(window, home, world=stage == "architect-world")}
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


def _architect(window: Window, home: Path, *, world: bool, bilingual: bool = False) -> dict:
    """Opt-in native UI QA. Only read an existing NBT, a disposable world and CLI status."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QDialog

    from companion.architect.backends import DeterministicBackend, Request

    from .architect_codex import CodexDialog
    from .architect_records import ApprovalDialog, ArchiveDialog
    from .architect_site import SiteDialog, heightmap

    fixture = home / "observatory.nbt"
    _require(
        fixture.is_file()
        and not fixture.is_symlink()
        and fixture.stat().st_size < 32_768
        and digest(fixture) == "44e6327285a6170e0c5736af10db97e2cb0b2a7e16512ac4af576ef93533f98a",
        "provide the approved offline fixture",
    )
    out = home / "cache" / "screens"
    out.mkdir(parents=True, exist_ok=True)

    def capture(name: str, widget=window) -> None:
        until = time.monotonic() + 0.24
        _wait(lambda: time.monotonic() >= until)
        _require(
            widget.isVisible() and widget.grab().save(str(out / (name + ".png"))),
            "could not capture the visible window",
        )

    def close_dialog(dialog: QDialog) -> None:
        dialog.reject()
        dialog.deleteLater()

    window.opening.dismiss()
    window.resize(830, 628)
    window.modes.button(0).click()
    _require(window.home.isVisible() and window.modes.checkedId() == 0, "survival mode")
    capture("companion")
    mark = QRect(window.mark.mapTo(window, QPoint()), window.mark.size())
    window.navigation.button(7).click()
    initial = window.language_combo.currentData()
    capture("settings")
    window.navigation.button(0).click()
    window.modes.button(9).click()
    panel = window.workbench
    _require(panel.isVisible() and panel.backend.currentData() == "offline", "mode switch failed")
    capture("entry")
    _require(
        panel.emblem.isVisible()
        and QRect(panel.emblem.mapTo(window, QPoint()), panel.emblem.size()) == mark,
        "home mascot moved during mode switch",
    )
    window.resize(1050, 710)
    panel.auto.setChecked(False)
    panel.start(
        panel.harness.design, DeterministicBackend(), Request("import", str(fixture), 96, False)
    )
    _wait(lambda: panel.future is None)
    _require(panel.project and len(panel.project.blueprint.blocks) == 4368, "NBT import failed")
    _wait(lambda: panel.view.ready)
    _require(not panel.build.isEnabled(), "unexpected permission")
    project = panel.project
    capture("preview")
    window.modes.button(0).click()
    window.modes.button(9).click()
    _require(window.workbench is panel and panel.project is project, "design lost")
    rows = panel.worker.submit(asyncio.to_thread, panel.agent.archive.entries)
    _wait(rows.done)
    archive = ArchiveDialog(panel, panel.worker, panel.agent.archive, rows.result(), 0)
    archive.show()
    _wait(lambda: bool(archive.summary.text()))
    capture("archive", archive)
    close_dialog(archive)
    result = dict(
        platform=QApplication.platformName(),
        pixel_ratio=window.devicePixelRatioF(),
        blocks=len(project.blueprint.blocks),
        preview=project.blueprint.version,
        world_survey=False,
        review_shown=False,
    )
    if bilingual:
        # Intentionally stop before the CLI and real-world probes.
        next_code = "en" if initial == "zh" else "zh"
        window.navigation.button(7).click()
        window.language_combo.setCurrentIndex(window.language_combo.findData(next_code))
        _require(window.language_combo.currentData() == next_code, "language save failed")
        window.navigation.button(0).click()
        expected = "Local import" if next_code == "en" else "本地导入"
        _require(
            panel.project is project
            and panel.version.text().startswith(expected)
            and not panel.build.isEnabled()
            and not panel.future,
            "language switch lost the current preview",
        )
        capture("translated")
        return dict(result, initial=initial, selected=next_code, mascot=mark.getRect())
    if world:
        panel.scan.click()
        _wait(lambda: panel.future is None)
        project = panel.project
        _require(project.survey, "world survey failed")
        _require(not project.activity, "unexpected world operation")
        result.update(
            world_survey=True, columns=len(project.survey.columns), candidates=len(project.choices)
        )
        _wait(lambda: panel.view.ready)
        capture("terrain")
        image = panel.worker.submit(asyncio.to_thread, heightmap, project.survey, project.choices)
        _wait(image.done)
        sites = SiteDialog(panel, project, image.result())
        sites.show()
        capture("sites", sites)
        close_dialog(sites)
        if project.allowed:
            review = ApprovalDialog(panel, project, False)
            review.show()
            _require(not review.approve.isEnabled(), "world consent must be explicit")
            capture("review", review)
            result["review_shown"] = True
            close_dialog(review)
        _require(not project.activity and not panel.controls, "world operation started")
    # No login, logout, turn/start, tool request or account identifiers in the report.
    dialog = CodexDialog(panel, panel.worker, panel.codex)
    dialog.show()
    _wait(lambda: dialog.job is None)
    _require(dialog.detected is not None, "official Codex check failed")
    result.update(
        codex=dialog.detected["version"],
        logged_in=dialog.detected["logged_in"],
        models=dialog.model.count(),
        login_action=dialog.actions[1].isVisible(),
    )
    _require(result["login_action"] != result["logged_in"], "incorrect login action")
    if result["logged_in"]:
        _require(result["models"] > 0, "no selectable models")
    capture("codex", dialog)
    close_dialog(dialog)
    return result
