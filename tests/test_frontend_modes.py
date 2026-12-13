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
    from desktop import i18n

    initial = "en" if i18n.is_english() else "zh"
    window = launcher_app.Window(ApplicationController())
    window.show()
    window.modes.button(9).click()
    try:
        _spin(app, lambda: window.world == beacon)
        yield window, lambda predicate: _spin(app, predicate)
    finally:
        window.close()
        _spin(app, lambda: window.closed and not window.worker.thread.is_alive())
        i18n.set_language(initial)


def test_shared_navigation_keeps_design_and_settings(launcher):
    window, wait = launcher
    work = window.workbench
    before = window.provider_combo.currentData()
    work.backend.setCurrentIndex(2)
    assert [work.mode.itemData(i) for i in range(work.mode.count())] == ["landmark", "design"]
    assert work.history_btn.isVisible() and work.import_btn.isVisible()
    work.history_btn.click()
    wait(lambda: not work.future)
    assert "暂无本地建筑档案" in work.status.text()
    assert work.backend.currentData() == "codex"  # Opening the library keeps the model.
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
    before = list(server.calls)
    window._navigate(7)
    window.language_combo.setCurrentIndex(1)
    window.navigation.button(0).click()
    assert "Paused" in work.status.text()
    assert work.undo.text() == "Roll back"
    assert before == server.calls and not work.future
    window._navigate(7)
    window.language_combo.setCurrentIndex(0)
    window.navigation.button(0).click()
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
    assert "目标方块已验证" not in work.info.toPlainText()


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


def test_switch_language_keeps_brief_and_inflight_work(launcher):
    window, wait = launcher
    work = window.workbench
    assert not work.preferences_box.isVisible() and not work.header.isVisible()
    assert work.create.isVisible() and work.import_btn.isVisible()
    assert work.history_btn.isVisible() and work.tasks_btn.isVisible()
    work.preferences_btn.click()
    assert work.height_box.isVisible() and work.online.isVisible()
    work.backend.setCurrentIndex(2)
    work.mode.setCurrentIndex(1)
    work.prompt.setEditText("保留入口 · Library")
    work.height_box.setValue(115)
    work.picture = b"mock-reference"
    work.start(asyncio.sleep, 0.4, callback=lambda _: work.status.setText("Mock"))
    job = work.future
    window._navigate(7)
    window.language_combo.setCurrentIndex(1)
    window.navigation.button(0).click()
    assert work.future is job and not work.create.isEnabled()
    assert work.mode.currentText() == "Custom"
    assert work.backend.currentData() == "codex"
    assert work.height_box.value() == 115
    assert work.prompt.currentText() == "保留入口 · Library" and work.picture == b"mock-reference"
    assert work.history_btn.text() == "Library" and work.options_btn.isVisible()
    assert work.photo.isVisible() and work.preferences_box.isVisible()
    wait(lambda: not work.future)
    assert work.status.text() == "Mock"
    window._navigate(7)
    window.language_combo.setCurrentIndex(0)
    window.navigation.button(0).click()
    assert work.mode.currentText() == "自由设计" and work.history_btn.text() == "建筑档案"
    assert work.prompt.currentText() == "保留入口 · Library"
    assert work.backend.itemText(0) == "离线设计"
    assert work.backend.itemText(1) == "经济 · API"


def test_bilingual_landmark_and_camera_do_not_rerun_design(launcher):
    window, wait = launcher
    work = window.workbench
    window._navigate(7)
    window.language_combo.setCurrentIndex(1)
    window.navigation.button(0).click()
    work.auto.setChecked(False)
    work.prompt.setCurrentIndex(work.prompt.findText("Notre-Dame de Paris"))
    assert work.height_box.value() == 144
    work.prompt.setCurrentIndex(work.prompt.findText("Great Pyramid of Giza"))
    work.height_box.setValue(32)
    work.create.click()
    wait(lambda: work.project and work.view.ready)
    assert "Great Pyramid" in work.subtitle.text()
    assert not any("\u4e00" <= c <= "\u9fff" for c in work.info.toPlainText())
    assert not work.import_btn.isVisible() and work.header.isVisible()
    work.preset.setCurrentIndex(4)
    work.layer.setValue(5)
    work.night.click()
    wait(lambda: work.view.ready)
    camera = work.view.camera
    project = work.project
    scene = work.view.scene
    window._navigate(7)
    window.language_combo.setCurrentIndex(0)
    window.navigation.button(0).click()
    assert work.project is project and work.view.scene is scene
    assert work.view.camera == camera and work.layer.value() == 5
    assert work.preset.currentText() == "楼层平面"
    assert work.subtitle.text() == "胡夫金字塔"
    assert not work.build.isEnabled() and not work.future
    work.new_btn.click()
    assert work.import_btn.isVisible() and not work.header.isVisible()
    assert work.backend.isVisible() and work.history_btn.isVisible()


@pytest.mark.parametrize(
    "language,theme,width,height",
    [
        ("en", "dark", 750, 510),
        ("zh", "light", 830, 628),
        ("zh", "dark", 750, 510),
        ("en", "light", 1050, 710),
    ],
)
def test_stable_header_and_interactive_marks(launcher, language, theme, width, height):
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    window, _ = launcher
    work = window.workbench
    window._navigate(7)
    window.language_combo.setCurrentIndex(window.language_combo.findData(language))
    window.theme_combo.setCurrentIndex(window.theme_combo.findData(theme))
    window.resize(width, height)
    assert not work.emblem.idle.isActive() and not window.mark.idle.isActive()
    window._navigate(9)
    QApplication.processEvents()
    anchor = QRect(work.emblem.mapTo(window, QPoint()), work.emblem.size())
    assert anchor.width() == anchor.height() == 104
    work.preferences_btn.click()
    companion, architect = window.modes.button(0), window.modes.button(9)
    previous = None
    for page, mark, hidden in ((9, work.emblem, window.mark), (0, window.mark, work.emblem)):
        window.modes.button(page).click()
        QApplication.processEvents()
        assert companion.size() == architect.size()
        assert companion.iconSize() == architect.iconSize()
        bounds = [button.mapTo(window, QPoint()) for button in (companion, architect)]
        assert previous is None or previous == bounds
        assert abs(bounds[0].x() + bounds[1].x() + architect.width() - window.width()) <= 2
        previous = bounds
        assert mark.isVisible() and mark.idle.isActive() and not hidden.idle.isActive()
        assert QRect(mark.mapTo(window, QPoint()), mark.size()) == anchor
        still = mark.pixmap().toImage()
        QTest.mouseClick(mark, Qt.MouseButton.LeftButton)
        mark.animation.setCurrentTime(73)
        assert mark.pixmap().toImage() != still
        mark.animation.setCurrentTime(mark.animation.duration())
        assert mark.pixmap().toImage() == still and mark.idle.isActive()
    architect.click()
    window.showMinimized()
    QApplication.processEvents()
    assert not work.emblem.idle.isActive()
    window.showNormal()
    QApplication.processEvents()
    assert work.emblem.idle.isActive() and not window.mark.idle.isActive()


@pytest.mark.parametrize("choice", ["mode", "backend"])
def test_selector_popup_spacing_and_mouse_vs_keyboard_focus(launcher, choice):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionComboBox

    window, _ = launcher
    work = window.workbench
    window.language_combo.setCurrentIndex(1)
    window.activateWindow()
    QApplication.processEvents()
    assert work.mode.width() == work.backend.width()
    assert work.mode.mapTo(window, QPoint()).x() == work.backend.mapTo(window, QPoint()).x()
    box = getattr(work, choice)
    view = box.view()

    def ring():
        option = QStyleOptionComboBox()
        box.initStyleOption(option)
        return bool(option.state & QStyle.StateFlag.State_HasFocus)

    work.prompt.setFocus()
    box.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    assert ring()
    QTest.mouseClick(box, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert view.isVisible()
    popup = view.window().geometry()
    assert popup.width() >= box.width()
    screen = box.screen().availableGeometry()
    origin = box.mapToGlobal(QPoint())
    assert screen.contains(popup) and popup.left() == origin.x()
    below = origin.y() + box.height() + 4
    if below + popup.height() <= screen.bottom() + 1:
        assert popup.top() == below
    else:
        assert popup.bottom() + 1 == origin.y() - 4
    for i in range(box.count()):
        rect = view.visualRect(box.model().index(i, 0))
        assert rect.height() >= 28
        assert rect.width() >= view.fontMetrics().horizontalAdvance(box.itemText(i)) + 40
    # Use an actual pointer move before the release, just as in a menu.
    pos = view.visualRect(box.model().index(1, 0)).center()
    QTest.mouseMove(view.viewport(), pos)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pos)

    # The offscreen platform can leave its hidden popup as the active window.
    def check_closed():
        _spin(QApplication.instance(), lambda: not view.isVisible(), timeout=1)
        window.activateWindow()
        QApplication.processEvents()
        assert box.hasFocus() and box.currentIndex() == 1 and not ring()

    check_closed()
    QTest.mouseClick(box, Qt.MouseButton.LeftButton)
    QTest.keyClick(view, Qt.Key.Key_Escape)
    check_closed()
    QTest.keyClick(box, Qt.Key.Key_Up)
    assert ring() and box.currentIndex() == 0
