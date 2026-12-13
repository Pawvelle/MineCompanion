"""Native Qt interactions in Mock mode. No model, external pictures or live game."""

import time

import pytest


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    window = Window(MockController())
    window.resize(750, 510)
    window.show()

    def wait(predicate):
        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.008)
        assert predicate()

    def click(button):
        assert button.isEnabled()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

    try:
        app.processEvents()
        click(
            next(
                b for b in window.findChildren(qt.QPushButton) if b.accessibleName() == "建筑工作台"
            )
        )
        app.processEvents()
        yield window.workbench, wait, click
    finally:
        window.close()
        wait(lambda: window.closed and not window.worker.thread.is_alive())


def test_native_architect_offline_history_and_views(desktop):
    from PySide6.QtCore import QTimer

    from desktop.architect_records import ArchiveDialog

    work, wait, click = desktop
    assert work.isVisible() and work.simulated
    assert not work.auto.isEnabled() and not work.online.isChecked()
    assert work.backend.currentData() == "offline"
    assert work.mode.currentData() == "landmark"
    work.prompt.setCurrentText("胡夫金字塔")
    work.height_box.setValue(32)
    click(work.create)
    wait(lambda: work.future is None and work.view.frame is not None)
    original = work.project.blueprint
    assert work.project.meta["review"]["passed"]
    assert work.project.meta["guides"] and original.size[1] == 32
    assert not work.undo.isEnabled() and not work.build.isEnabled()
    assert work.view.frame.width() >= 200
    work.preset.setCurrentIndex(4)
    work.layer.setValue(9)
    click(work.night)
    wait(lambda: not work.view.dirty and not work.view.job)
    camera = work.view.camera
    assert camera.floor and camera.night and camera.layer == 9
    work.preset.setCurrentIndex(5)
    assert work.view.camera.cut
    work.height_box.setValue(33)
    assert not work.project and not work.view.frame and not work.build.isEnabled()
    # Exercise the real archive, including its asynchronous thumbnail.
    summaries = []

    def choose():
        box = work.findChild(ArchiveDialog)
        if not box or not box.summary.text():
            QTimer.singleShot(30, choose)
            return
        summaries.append(box.summary.text())
        box.open_btn.click()

    QTimer.singleShot(30, choose)
    click(work.history_btn)
    wait(lambda: not work.future and work.view.frame is not None)
    assert summaries and "32" in summaries[0]
    assert work.project.blueprint.version == original.version
    work.mode.setCurrentIndex(1)
    assert not work.project and not work.build.isEnabled()
    work.backend.setCurrentIndex(1)
    click(work.create)
    assert work.future is None and "不允许" in work.status.text()
    work.backend.setCurrentIndex(0)
    click(work.create)
    wait(lambda: not work.future and work.view.frame is not None)
    assert work.project.meta["recipe"] and not work.project.meta["usage"]


def test_model_settings_keep_key_separate(desktop, monkeypatch):
    from companion.paths import user_paths
    from desktop import secrets
    from desktop.architect_settings import ModelDialog, key_for, preferences

    monkeypatch.setattr(secrets, "_MEMORY_FALLBACK", {})
    work, wait, click = desktop
    dialog = ModelDialog(work, work.worker, preferences())
    dialog.show()
    dialog.key.setText("mock-temporary")
    dialog.base.setText("https://example.org/api")
    assert not dialog.key.text()
    dialog.base.setText("https://api.deepseek.com")
    dialog.key.setText("mock-architect")
    click(dialog.save)
    wait(lambda: not dialog.isVisible())
    values = preferences()
    assert values["model"] == "deepseek-flash" and values["budget_usd"] == 0
    assert key_for(values) == "mock-architect"
    assert not key_for(dict(values, base_url="https://example.org/api"))
    assert not secrets.load_api_key("deepseek", values["base_url"])
    assert b"mock-architect" not in (user_paths().config / "architect-model.json").read_bytes()


def test_model_image_strips_text_and_rejects_invalid_files(tmp_path):
    gui = pytest.importorskip("PySide6.QtGui")
    from desktop.architect import _reference_image

    image = gui.QImage(800, 200, gui.QImage.Format.Format_RGB32)
    image.fill(0xFFAA5533)
    image.setText("Author", "mock-source-identity")
    path = tmp_path / "drawing.png"
    assert image.save(str(path), "PNG")
    data = _reference_image(path)
    assert data.startswith(b"\xff\xd8") and b"mock-source-identity" not in data
    output = gui.QImage.fromData(data)
    assert (output.width(), output.height()) == (768, 192)
    assert not output.text("Author")
    path.write_bytes(b"<svg/>")
    with pytest.raises(ValueError):
        _reference_image(path)


def test_never_reattach_hidden_image(desktop, monkeypatch, tmp_path):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog

    work, wait, click = desktop
    work.mode.setCurrentIndex(1)
    pic = QImage(16, 16, QImage.Format.Format_RGB32)
    pic.fill(0xFF123456)
    path = tmp_path / "ref.png"
    assert pic.save(str(path))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))
    click(work.photo)
    wait(lambda: not work.future)
    assert work.picture and work.thumbnail.isVisible()
    work.prompt.setCurrentText("现代博物馆")
    assert work.picture is None and not work.thumbnail.isVisible()
    click(work.photo)
    wait(lambda: not work.future)
    click(work.photo)
    assert work.picture is None and not work.thumbnail.isVisible()


def test_reference_comparison_rejects_same_file_and_preserves_blueprint(
    desktop, monkeypatch, tmp_path
):
    from PySide6.QtWidgets import QFileDialog, QInputDialog

    from companion.architect.blueprint import Blueprint
    from companion.architect.formats import encode

    work, wait, click = desktop
    path = tmp_path / "candidate.nbt"
    path.write_bytes(encode(Blueprint("mock", "mock", {(0, 0, 0): "stone"})))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))
    monkeypatch.setattr(QInputDialog, "getInt", lambda *args: (0, True))
    assert work.import_btn.isVisible()
    click(work.import_btn)
    wait(lambda: work.future is None and work.view.frame is not None)
    candidate = work.project.blueprint
    work.compare()
    wait(lambda: work.future is None)
    assert "相同输入" in work.status.text()
    assert "comparison" not in work.project.meta
    path = tmp_path / "independent.nbt"
    path.write_bytes(
        encode(Blueprint("reference", "mock", {(0, 0, 0): "stone", (1, 0, 0): "stone"}))
    )
    work.compare()
    wait(lambda: work.future is None)
    assert work.project.meta["comparison"]["metrics"]["voxel_iou"] == 0.5
    assert work.project.blueprint is candidate and not work.build.isEnabled()
    assert "comparison" in work.agent.archive.summary(candidate.version)


def test_metric_height_and_model_reauthorization_in_mock(desktop):
    work, wait, click = desktop
    work.prompt.setCurrentText("巴黎圣母院")
    assert work.height_box.value() == 144
    click(work.create)
    wait(lambda: work.future is None and work.view.frame is not None)
    assert work.project.meta["review"]["passed"]
    work.preset.setCurrentIndex(7)
    assert work.view.camera.yaw > 3 and work.view.camera.relief
    work.continue_design()
    assert not work.future and "不允许" in work.status.text()
    assert not work.build.isEnabled()


async def test_no_change_after_mock_inference_preserves_usage(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from companion.architect import model
    from companion.architect.agent import Architect
    from companion.architect.archive import Archive
    from companion.mock_controller import MockController

    pytest.importorskip("PySide6.QtWidgets")
    from desktop import architect

    agent = Architect(MockController(), Archive(tmp_path))
    p = await agent.prepare("design", "现代博物馆", 64, use_site=False)

    async def mock_generate(*args, **kwargs):
        return kwargs["prior"], {"calls": 1}

    monkeypatch.setattr(model, "generate", mock_generate)
    monkeypatch.setattr(architect, "key_for", lambda _: "mock")
    with pytest.raises(model.DesignError) as err:
        await architect.Workbench.generate_revision(SimpleNamespace(agent=agent), p, "mock", {})
    assert err.value.stats == {"calls": 1}


def test_backend_buttons_task_recovery_and_mock_guard(desktop):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialogButtonBox

    from companion.architect.tasks import Task
    from desktop.choice import ChoiceBox

    work, wait, click = desktop
    assert [work.backend.itemData(i) for i in range(3)] == ["offline", "economy", "codex"]
    work.backend.setCurrentIndex(2)
    click(work.create)
    assert work.future is None and "模拟模式" in work.status.text()
    work.backend.setCurrentIndex(0)
    work.prompt.setCurrentText("胡夫金字塔")
    work.height_box.setValue(32)
    click(work.create)
    wait(lambda: work.project and work.view.frame is not None)
    key = work.project.meta["task_id"]
    work.prompt.setCurrentText("巴黎圣母院")
    checks = []

    def select_task():
        dialog = QApplication.activeModalWidget()
        if not dialog:
            QTimer.singleShot(30, select_task)
            return
        choice = dialog.findChild(ChoiceBox)
        buttons = dialog.findChild(QDialogButtonBox)
        if not choice or not buttons:
            dialog.reject()
            return
        accept = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        checks.append((choice.currentIndex(), accept.text(), cancel.text()))
        accept.click()

    QTimer.singleShot(30, select_task)
    click(work.tasks_btn)
    wait(lambda: not work.future and work.project and work.view.frame is not None)
    assert checks == [(0, "确定", "取消")]
    assert work.project.meta["task_id"] == key and work.prompt.currentText() == "胡夫金字塔"
    assert not work.build.isEnabled() and not work.sites_btn.isEnabled()

    # A failed import can have the very same height as the active preview.
    missing = Task("mock.nbt", "offline", "import", work.height_box.value(), status="failed")
    QTimer.singleShot(30, select_task)
    work.choose_task([missing])
    assert not work.project and not work.view.frame and not work.future
    assert work.import_btn.isVisible() and "重新导入" in work.status.text()
