"""Camera interaction and projection tests using fixture voxels, never a game or a model."""

import math
from concurrent.futures import Future
from dataclasses import replace

import pytest

from companion.architect.agent import Project
from companion.architect.atelier import encode_runs
from companion.architect.blueprint import Blueprint
from companion.architect.game import World
from companion.architect.site import Plan


@pytest.fixture
def scene():
    pytest.importorskip("PySide6.QtWidgets")
    from desktop import architect_view

    return architect_view


@pytest.fixture
def studio(scene, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from desktop.architect_camera import CameraBar

    class DeferredWorker:
        def __init__(self):
            self.calls = []

        def submit(self, run, render, *args):
            self.calls.append((render, args))
            return Future()

    app = QApplication.instance() or QApplication([])
    view = scene.Viewport(DeferredWorker())
    view.resize(400, 300)
    bar = CameraBar(view)
    bp = Blueprint("Fixture", "mock", {(0, 0, 0): "stone", (2, 3, 1): "stone"})
    view.show_scene(scene.Scene(bp))
    bar.bind(Project(bp, {}))
    try:
        yield view, bar, app
    finally:
        view.timer.stop()
        bar.close()
        view.close()


def test_compact_controls_and_camera_conventions(studio):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    view, bar, app = studio
    bar.resize(390, 36)
    bar.show()
    app.processEvents()
    assert not bar.inside.isVisible() and bar.fit.geometry().right() < bar.width()
    assert not bar.terrain.isEnabled()
    assert not bar.preset.model().item(6).isEnabled()
    bar.resize(590, 36)
    assert bar.inside.isVisible()
    bar.preset.setCurrentIndex(8)
    assert math.sin(view.camera.pitch) == pytest.approx(1 / math.sqrt(3))
    bar.preset.setCurrentIndex(4)
    bar.layer.setValue(2)
    assert view.camera.floor and view.camera.layer == 2
    bar.night.click()
    bar.bounds.trigger()
    assert view.camera.night and view.camera.bounds
    view.zoom(2, QPointF(300, 225))
    assert view.camera.zoom == 2 and view.camera.pan == (-0.25, -0.25)
    view.zoom(0.5, QPointF(300, 225))
    assert view.camera.pan == (0, 0)
    QTest.mouseDClick(view, Qt.MouseButton.LeftButton)
    assert bar.preset.currentIndex() == 0 and bar.layer.value() == 3
    assert not bar.night.isChecked() and not view.camera.bounds
    assert not view.camera.floor and view.camera.layer == -1
    bar.theme(True)
    assert not view.camera.dark


def test_stale_frames_error_reset_and_no_duplicate_submission(studio, scene):
    view, bar, _ = studio
    view.refresh()
    stale = view.job
    view.clear()
    bp = Blueprint("Replacement", "mock", {(0, 0, 0): "bricks"})
    view.show_scene(scene.Scene(bp))
    bar.bind(Project(bp, {}))
    stale.set_result(scene.QImage(10, 10, scene.QImage.Format.Format_RGB32))
    view.refresh()
    assert view.job is not stale and not view.frame and not view.ready
    view.job.set_exception(ValueError("invalid fixture"))
    view.refresh()
    assert view.failed and not view.ready and not view.timer.isActive()
    bar.fit.click()
    view.refresh()
    render, args = view.worker.calls[-1]
    view.job.set_result(render(*args))
    view.refresh()
    assert view.ready
    view.change()
    view.refresh()
    assert len(view.worker.calls) == 3 and view.ready
    view.change(pitch=1)
    view.refresh()
    view.change(pitch=0)
    view.job.cancel()
    view.refresh()
    assert len(view.worker.calls) == 5 and not view.ready
    assert view.worker.calls[-1][1][-1].pitch == 0


def test_in_place_selection_and_history_limits(studio, scene):
    view, bar, _ = studio
    bp = view.scene.bp
    old = Blueprint("Outer", "mock", {(4, 6, 0): "glass"})
    node = {"first": [[2, 3, 1], [2, 3, 1]]}
    nodes = {f"part{i}": node for i in range(28)}
    meta = {"assembly": {"components": nodes}}
    view.show_scene(scene.Scene(bp, previous=old))
    bar.bind(Project(bp, meta, previous=old))
    bar.group.actions()[-1].trigger()
    assert view.camera.focus == "part27"
    cells = dict(bp.blocks)
    view.scene._highlight(cells, view.camera)
    assert cells[2, 3, 1].startswith("#") and cells[0, 0, 0] == "stone"
    assert bp.blocks[2, 3, 1] == "stone"
    bar.preset.setCurrentIndex(6)
    assert bar.layer.maximum() == 6 and not bar.parts.isEnabled()
    assert view.scene.size(True) == (5, 7, 2)
    bar.preset.setCurrentIndex(3)
    assert bar.parts.isEnabled() and bar.layer.maximum() == 3


@pytest.mark.parametrize("turns", range(4))
def test_rotated_section_and_owned_part_mask_include_anchor_offset(scene, turns):
    bp = Blueprint("Fixture", "mock", {(0, 0, 0): "bricks", (1, 0, 2): "stone"})
    world = World("mock", "save", "mock", (0, 0, 0), -2, 20, False, frozenset())
    plan = Plan(bp, world, (8, 2, 5), {}, {}, "mock", turns=turns, approach={(7, 1, 4): "stone"})
    item = scene.Scene(plan.preview(), plan=plan, original=bp)
    item.meta = {
        "parts": {"front": {"count": 1}, "rear": {"count": 1}},
        "spans": encode_runs([[0, 0, 0, 0, 0], [1, 2, 0, 0, 1]]),
    }
    cam = scene.Camera(cut=True, focus="rear", relief=True)
    faces = item.surface(cam, (0, 1, 0))
    expected = next(p for p, name in item.bp.blocks.items() if name == "stone" and p[1] == 1)
    assert any(f[:3] == expected and f[6][0].startswith("#") for f in faces)
    assert all(f[6][0] != "bricks" for f in faces)


def test_orthogonal_depth_and_visible_geometry_reuse(scene):
    bp = Blueprint("Sample", "mock", {(1, 1, z): "stone" for z in (0, 2, 4)})
    model = scene.Scene(bp)
    cam = scene.Camera(yaw=0, pitch=0, relief=True)
    model.render(240, 240, cam)
    faces = model.ordered
    assert len(faces) == 1 and faces[0][2] == 0
    model.render(300, 200, replace(cam, pan=(0.1, 0.0), night=True, zoom=2))
    assert model.ordered is faces
    model.render(240, 240, replace(cam, cut=True))
    assert model.ordered is not faces and model.ordered[0][2] == 2
    model.render(240, 240, replace(cam, yaw=math.pi))
    assert len(model.ordered) == 1 and model.ordered[0][2] == 4


def test_pan_gesture_and_drag_quality_never_unlock_intermediate_frame(studio):
    from types import SimpleNamespace

    from PySide6.QtCore import QPointF, Qt

    view, _, _ = studio
    view.mousePressEvent(SimpleNamespace(position=lambda: QPointF(40, 30)))
    move = SimpleNamespace(
        position=lambda: QPointF(140, 90),
        buttons=lambda: Qt.MouseButton.LeftButton,
        modifiers=lambda: Qt.KeyboardModifier.ShiftModifier,
    )
    view.mouseMoveEvent(move)
    assert view.camera.pan == pytest.approx((0.25, 0.2)) and not view.rotating
    move.position = lambda: QPointF(150, 100)
    move.modifiers = lambda: Qt.KeyboardModifier.NoModifier
    view.mouseMoveEvent(move)
    assert view.rotating and not view.ready
    view.refresh()
    render, args = view.worker.calls[-1]
    view.job.set_result(render(*args))
    view.refresh()
    assert view.frame and not view.ready
    view.mouseReleaseEvent(None)
    view.refresh()
    assert view.ready


def test_state_color_mapping_and_legacy_archives(studio, scene):
    view, bar, _ = studio
    bp = view.scene.bp
    # Old diagnostic exports can contain the component summary without a selection mask.
    bar.bind(Project(bp, {"parts": {"front": {"count": 1}}}))
    assert not bar.parts.isEnabled()
    assert scene._color("dark_oak_slab[type=top]") == scene._color("dark_oak_planks")
    assert scene._color("blue_stained_glass_pane") == scene._color("blue_concrete")
    assert scene._color("quartz_stairs") != scene._color("smooth_quartz_stairs")
    assert scene._color("brick_wall") != scene._color("deepslate_brick_wall")
