"""Offscreen Qt component inspection with a mock workbench and real worker thread."""

import threading
import time
from types import SimpleNamespace

import pytest

from companion.architect.agent import Project
from companion.architect.blueprint import Blueprint


@pytest.fixture
def panel(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from companion.architect import precision
    from desktop import architect_parts as parts
    from desktop.worker import ControllerWorker

    app = qt.QApplication.instance() or qt.QApplication([])
    work = qt.QWidget()
    work.status = qt.QLabel()
    work.future = work.project = None
    work.worker = ControllerWorker(None)
    work.agent = SimpleNamespace(patch=object(), revise_part=object())
    work.calls = []
    work.start = lambda *args: work.calls.append(args)
    work.view = object()
    work.bp = Blueprint("fixture", "mock", {(0, 0, 0): "stone"})
    work.opened = []
    work.ready = threading.Event()
    work.ready.set()
    blueprint, opened, ready = work.bp, work.opened, work.ready

    def mock_detail(bp, meta, key):
        assert threading.current_thread() != threading.main_thread()
        assert bp is blueprint
        opened.append(key)
        assert ready.wait(3)
        if key == "broken":
            raise ValueError("bad fixture")
        return Blueprint(key, "mock", {(0, 0, 0): "stone"})

    work.extract = precision.detail
    monkeypatch.setattr(precision, "detail", mock_detail)

    def wait(predicate):
        limit = time.monotonic() + 5
        while not predicate():
            app.processEvents()
            assert time.monotonic() < limit
            time.sleep(0.003)

    def show(meta):
        work.project = Project(work.bp, meta)
        parts.inspect_parts(work)
        return work.findChild(parts.PartDialog)

    try:
        yield work, wait, show
    finally:
        work.ready.set()
        for dialog in work.findChildren(parts.PartDialog):
            dialog.reject()
        work.close()
        work.worker.close()
        wait(lambda: not work.worker.thread.is_alive())
        app.processEvents()


def test_no_parts_or_busy_keeps_project(panel):
    work, _, show = panel
    assert not show({})
    assert "没有可选构件" in work.status.text()
    work.future = object()
    assert not show({"parts": {"pier": {}}})
    assert "完成" in work.status.text()
    assert not work.calls


def test_isolated_preview_coalesces_selection_and_saves_local_material(panel):
    work, wait, show = panel
    work.ready.clear()
    view = work.view
    part = {"label": "柱", "materials": {"stone": 1}, "bounds": [0] * 6}
    box = show({"parts": {"pier": part, "capital": part, "other": part}})
    wait(lambda: work.opened)
    box.choice.setCurrentIndex(1)
    box.choice.setCurrentIndex(2)
    assert not box.save.isEnabled() and not box.view.frame
    work.ready.set()
    wait(lambda: box.view.frame is not None)
    assert work.opened == ["pier", "other"]
    assert box.view.scene.bp.name == "other"
    box.angle.setCurrentText("正面")
    assert box.view.camera.yaw == 0 and box.view.camera.relief
    assert work.view is view and work.project.blueprint is work.bp
    box.save.click()
    assert "没有更换" in box.status.text() and not work.calls
    box.new.setCurrentText("bricks")
    box.save.click()
    assert work.calls == [(work.agent.revise_part, work.project, "other", "stone", "bricks")]


def test_patch_only_targets_selected_id_and_requires_change(panel):
    work, wait, show = panel
    spec = {"id": "arch", "material": "stone", "shape": "ogive"}
    box = show(
        {
            "recipe": {"parts": [spec]},
            "assembly": {"components": {"arch": {"shape": "ogive"}}},
        }
    )
    wait(lambda: box.view.frame is not None)
    assert "ogive" in box.editor.toPlainText()
    box.save.click()
    assert "没有修改" in box.status.text()
    for text in (
        "[]",
        "not json",
        '{"id":"roof","material":"bricks"}',
        '{"id":"roof","id":"arch","material":"bricks"}',
        '{"repeat":NaN}',
    ):
        box.editor.setPlainText(text)
        box.save.click()
        assert not work.calls and box.isVisible()
    box.editor.setPlainText('{"material":"bricks"}')
    box.save.click()
    assert work.calls == [(work.agent.patch, work.project, [{"id": "arch", "material": "bricks"}])]
    assert spec["material"] == "stone"


def test_failed_or_stale_detail_cannot_be_saved(panel):
    work, wait, show = panel
    part = {"label": "门", "materials": {"stone": 1}}
    box = show({"parts": {"broken": part, "door": part}})
    wait(lambda: "无法提取" in box.status.text())
    assert not box.save.isEnabled()
    box.choice.setCurrentIndex(1)
    wait(lambda: box.save.isEnabled())
    work.project = Project(work.bp, {})
    box.new.setCurrentText("bricks")
    box.save.click()
    assert "变化" in box.status.text() and not work.calls


@pytest.mark.parametrize("masonry", [True, False])
def test_real_masks_and_dsl_neighbourhoods(panel, monkeypatch, masonry):
    from companion.architect import precision
    from companion.architect.atelier import encode_runs
    from companion.architect.design import compile_assembly

    work, wait, show = panel
    monkeypatch.setattr(precision, "detail", work.extract)
    if masonry:
        work.bp = Blueprint("parts", "fixture", {(1, 2, 3): "stone", (2, 2, 3): "glass"})
        meta = {
            "parts": {
                "wall": {"count": 1, "materials": {"stone": 1}},
                "window": {"count": 1, "materials": {"glass": 1}},
            },
            "spans": encode_runs([[1, 3, 2, 2, 0], [2, 3, 2, 2, 1]]),
        }
    else:
        spec = {
            "parts": [
                dict(
                    id="wall",
                    shape="box",
                    material="stone",
                    at=[1, 2, 3],
                    size=[1, 1, 1],
                    repeat=2,
                    offset=[6, 0, 0],
                )
            ]
        }
        assembly = compile_assembly("fixture", spec)
        work.bp = assembly.blueprint
        meta = {"assembly": {"components": assembly.components}, "recipe": spec}
    box = show(meta)
    wait(lambda: box.view.frame is not None)
    assert box.view.scene.bp.blocks == {(0, 0, 0): "stone"}
    assert len(work.project.blueprint.blocks) == 2
    box.reject()
    assert not work.calls


def test_workbench_menu_routes_edit_to_local_archive(monkeypatch, tmp_path):
    """Use the real offline designer, menu, detail, patch, archive, and Qt worker."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from companion.mock_controller import MockController
    from desktop.architect import Workbench
    from desktop.architect_parts import PartDialog
    from desktop.worker import ControllerWorker

    app = qt.QApplication.instance() or qt.QApplication([])
    worker = ControllerWorker(MockController())
    work = Workbench(worker, lambda: None)

    def wait(predicate):
        limit = time.monotonic() + 10
        while not predicate():
            app.processEvents()
            assert time.monotonic() < limit, work.status.text()
            time.sleep(0.006)

    try:
        work.show()
        work.mode.setCurrentIndex(1)
        work.create.click()
        wait(lambda: not work.future and work.view.frame is not None)
        before = work.project
        assert before and not before.allowed and not work.build.isEnabled()
        action = next(item for item in work.more.menu().actions() if "构件" in item.text())
        action.trigger()
        box = work.findChild(PartDialog)
        assert box and box.isVisible()
        wait(lambda: box.view.frame is not None)
        assert work.project is before and work.view.scene.bp is before.blueprint
        box.editor.setPlainText('{"material":"gold_block"}')
        box.save.click()
        wait(lambda: not work.future and work.view.frame is not None)
        assert work.project.previous is before.blueprint
        assert "gold_block" in work.project.blueprint.materials
        assert work.project.plan is None and not work.build.isEnabled()
    finally:
        work.shutdown()
        work.view.timer.stop()
        work.checker.stop()
        work.close()
        worker.close()
        wait(lambda: not worker.thread.is_alive())


def test_empty_subtractive_crop_can_still_be_corrected(panel, monkeypatch):
    from companion.architect import precision
    from companion.architect.design import compile_overview

    work, wait, show = panel
    monkeypatch.setattr(precision, "detail", work.extract)
    block = dict(shape="box", material="stone", size=[2, 2, 2], at=[0, 0, 0])
    recipe = dict(
        parts=[
            dict(block, id="wall"),
            dict(block, id="opening", op="subtract"),
            dict(block, id="other", at=[7, 0, 0]),
        ]
    )
    work.bp, assembly = compile_overview("cut", recipe)
    box = show(dict(recipe=recipe, assembly=assembly))
    box.choice.setCurrentIndex(1)
    wait(lambda: box.save.isEnabled())
    assert "没有可见方块" in box.status.text() and not box.view.frame
    box.editor.setPlainText('{"size":[1,2,1]}')
    box.save.click()
    assert work.calls[0][-1] == [{"id": "opening", "size": [1, 2, 1]}]
