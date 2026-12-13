"""Offscreen Qt tests for directional light, occlusion, and layer isolation."""

import math
from dataclasses import replace

import pytest

from companion.architect.blueprint import Blueprint


@pytest.fixture
def qt_view():
    pytest.importorskip("PySide6.QtGui")
    from desktop import architect_view

    return architect_view


def test_relief_projects_shadows_and_filters_removed_layers(qt_view):
    bp = Blueprint(
        "Projection",
        "fixture",
        {(2, 1, 2): "smooth_quartz", (1, 2, 1): "smooth_quartz"},
        (4, 4, 4),
    )
    original = bp.version
    scene = qt_view.Scene(bp)
    legacy = qt_view.Camera(yaw=0, pitch=0)
    assert not legacy.relief
    plain = scene.render(400, 400, legacy)
    cam = replace(legacy, relief=True)
    shadow = scene.render(400, 400, cam)
    clipped = scene.render(400, 400, replace(cam, layer=1))
    assert shadow.pixelColor(242, 242).lightness() < clipped.pixelColor(242, 242).lightness()
    assert shadow.pixelColor(158, 158) == clipped.pixelColor(242, 242)
    assert shadow != plain
    assert scene.render(400, 400, legacy) == plain
    assert bp.version == original


def test_relief_orders_occluders_from_both_ends_and_respects_cut(qt_view):
    cells = {(x, y, 3): "blue_concrete" for x in range(4) for y in range(4)}
    cells[2, 1, 0] = "red_concrete"
    scene = qt_view.Scene(Blueprint("Occlusion", "fixture", cells, (4, 4, 4)))
    cam = qt_view.Camera(yaw=0, pitch=0, relief=True)
    front = scene.render(400, 400, cam).pixelColor(242, 242)
    rear = scene.render(400, 400, replace(cam, yaw=math.pi)).pixelColor(158, 242)
    cut = scene.render(400, 400, replace(cam, cut=True)).pixelColor(242, 242)
    assert front.red() > front.blue()
    assert rear.blue() > rear.red()
    assert cut.blue() > cut.red()


@pytest.mark.parametrize("pitch", [-math.pi / 2, 0, math.pi / 2])
def test_relief_night_retains_lamps_at_horizontal_and_vertical_views(qt_view, pitch):
    cells = {(0, 0, 0): "sea_lantern", (1, 0, 0): "stone"}
    scene = qt_view.Scene(Blueprint("Lighting", "fixture", cells))
    cam = qt_view.Camera(yaw=0, pitch=pitch, relief=True)
    day = scene.render(400, 200, cam)
    night = scene.render(400, 200, replace(cam, night=True))
    assert night.pixelColor(116, 100) == day.pixelColor(116, 100)
    assert night.pixelColor(284, 100).lightness() < day.pixelColor(284, 100).lightness()


def test_relief_local_occlusion_and_changes_highlights(qt_view):
    cells = {(0, 0, 1): "quartz_block", (1, 0, 1): "quartz_block"}
    base = Blueprint("Wall", "fixture", cells, (3, 1, 2))
    cells[2, 0, 0] = "quartz_block"
    work = qt_view.Scene(Blueprint("Jamb", "fixture", cells), previous=base)
    cam = qt_view.Camera(yaw=0, pitch=0, relief=True)
    view = work.render(300, 100, cam)
    assert view.pixelColor(150, 50).lightness() < view.pixelColor(66, 50).lightness()
    for night in (True, False):
        changed = work.render(300, 100, replace(cam, changes=True, night=night))
        assert changed.pixelColor(234, 50).name() == "#20bf90"
