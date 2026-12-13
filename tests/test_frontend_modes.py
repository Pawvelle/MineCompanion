"""Dual-mode regression with a deterministic in-memory Fabric transport. No real session."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic, sleep

import httpx
import pytest

from companion.architect import agent
from companion.architect.game import FabricGame
from companion.architect.site import locate, survey
from companion.controller import ApplicationController


def _spin(app, predicate, timeout=12):
    end = monotonic() + timeout
    while not predicate():
        assert monotonic() < end
        app.processEvents()
        sleep(0.007)


@pytest.fixture
def launcher(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from desktop import app as launcher_app
    from desktop.discovery import World

    app = qt.QApplication.instance() or qt.QApplication([])
    beacon = World("Mock Fabric", "Tester", identity="123/test")
    monkeypatch.setattr(launcher_app, "discover_world", lambda: beacon)
    window = launcher_app.Window(ApplicationController())
    window.show()
    window.modes.button(9).click()
    try:
        _spin(app, lambda: window.world == beacon)
        yield window, lambda predicate: _spin(app, predicate)
    finally:
        window.close()
        _spin(app, lambda: window.closed and not window.worker.thread.is_alive())


def test_shared_navigation_keeps_design_and_settings(launcher):
    window, wait = launcher
    work = window.workbench
    before = window.provider_combo.currentData()
    work.backend.setCurrentIndex(2)
    work.mode.setCurrentIndex(3)
    assert work.mode.currentData() == "history" and work.create.text() == "打开档案"
    work.mode.setCurrentIndex(2)
    assert work.backend.currentData() == "offline"
    work.mode.setCurrentIndex(1)
    work.prompt.setCurrentText("保留这份未提交的设计")
    window._navigate(2)
    window.navigation.button(0).click()
    assert work.isVisible() and window.modes.checkedId() == 9
    assert window.provider_combo.currentData() == before
    work.start(asyncio.sleep, 0.18, callback=lambda _: work.status.setText("Mock 结束"))
    job = work.future
    window.modes.button(0).click()
    window.modes.button(9).click()
    assert window.workbench is work and work.future is job and not work.create.isEnabled()
    wait(lambda: not work.future)
    assert work.status.text() == "Mock 结束"
    assert work.prompt.currentText() == "保留这份未提交的设计"


@pytest.mark.parametrize("failure", [False, True])
def test_settings_dismiss_after_failed_save(launcher, monkeypatch, failure):
    from desktop.architect_settings import ModelDialog

    window, wait = launcher
    work = window.workbench

    async def store(*_args):
        if failure:
            raise OSError("mock save error")
        return False

    monkeypatch.setattr(ModelDialog, "request", staticmethod(store))
    dialog = ModelDialog(work, work.worker, work.settings)
    dialog.show()
    dialog.save.click()
    wait(lambda: dialog.job is None)
    assert dialog.isVisible() and dialog.save.isEnabled()
    dialog.reject()
    assert not dialog.isVisible()


def test_mock_fabric_approval_recheck_progress_and_rollback(launcher, monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from test_architect_execution import MockServer

    from desktop.architect_records import ApprovalDialog, describe_source
    from desktop.discovery import World

    window, wait = launcher
    work = window.workbench
    server = MockServer()
    path = Path(__file__).resolve().parents[1] / "docs/architect/showcase/observatory.nbt"
    bp, _ = agent.imported(path, 96, False)
    assert describe_source({"backend": "codex", "revision": {"mirror": True}}, bp) == "本地修订"

    async def respond(request):
        if request.url.path == "/apply":
            await asyncio.sleep(0.025)
        response = server(request)
        if request.url.path == "/info":
            return httpx.Response(200, json={**response.json(), "materials": list(bp.materials)})
        return response

    @asynccontextmanager
    async def connect():
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1", transport=httpx.MockTransport(respond)
        ) as client:
            yield FabricGame(client, "test")

    monkeypatch.setattr(agent, "connect", connect)

    async def prepare():
        async with connect() as game:
            site = await survey(game, 44)
        plan = locate(bp, site)
        p = agent.Project(
            bp,
            dict(mode="import", source="Mock Fabric"),
            plan=plan,
            survey=site,
            choices=(plan,),
            preview=plan.preview(),
        )
        return await work.agent.save(p)

    work.start(prepare)
    wait(lambda: work.build.isEnabled())
    assert not server.blocks and "/authorize" not in server.calls
    beacon = window.world
    work.world_state(True, beacon)
    assert not work.build.isEnabled()
    work.world_state(False, beacon)
    checks = []

    def review(stale):
        box = QApplication.activeModalWidget()
        if not isinstance(box, ApprovalDialog):
            return
        checks.append(
            not box.approve.isEnabled()
            and all(f.height() >= f.heightForWidth(f.width()) for f in box.fields)
        )
        if stale:
            work.world_state(False, World("disconnected"))
            work.world_state(False, beacon)
        box.check.click()
        box.approve.click()

    QTimer.singleShot(60, lambda: review(True))
    work.build.click()
    assert checks == [True] and not work.future and not server.blocks
    QTimer.singleShot(60, lambda: review(False))
    work.build.click()
    assert work.controls, (checks, work.status.text(), work.view.ready)
    wait(lambda: not work.controls or work.controls.batches > 0)
    assert work.controls, work.status.text()
    work.pause.click()
    wait(lambda: not work.future)
    assert "暂停" in work.status.text() and work.undo.isEnabled()
    assert 0 < len(server.blocks) < len(bp.blocks)
    wait(lambda: work.build.isEnabled() and work.view.ready)
    QTimer.singleShot(60, lambda: review(False))
    work.build.click()
    assert work.controls, (checks, work.status.text(), work.view.ready)
    wait(lambda: not work.controls or work.controls.batches > 0)
    assert work.controls, work.status.text()
    window.modes.button(0).click()
    window._on_connect_clicked()
    assert not window.command
    window.modes.button(9).click()
    wait(lambda: not work.future)
    assert "verified" in work.project.activity and not work.build.isEnabled()
    assert len(server.blocks) == len(bp.blocks)
    wait(lambda: work.undo.isEnabled() and work.view.ready)
    QTimer.singleShot(60, lambda: review(False))
    work.undo.click()
    wait(lambda: not work.future)
    assert checks == [True] * 4 and not work.undo.isEnabled()
    assert "reverted" in work.project.activity and set(server.blocks.values()) == {"air"}
    assert "自然变化" in work.info.toPlainText()


@pytest.mark.parametrize("stage", ["architect", "architect-world"])
def test_installed_stage_evidence(tmp_path, monkeypatch, stage):
    pytest.importorskip("PySide6.QtWidgets")
    from desktop import acceptance

    home = tmp_path / "MC-验收-临时"
    home.mkdir()
    monkeypatch.setenv("MINECOMPANION_HOME", str(home))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setattr(acceptance, "_architect", lambda *a, world: {"world_survey": world})
    assert acceptance.installed_ui(None, stage) == {
        "stage": stage,
        "world_survey": stage == "architect-world",
    }
