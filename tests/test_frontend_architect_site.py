"""Offline Qt checks with a synthetic terrain snapshot. No game or model requests."""

from dataclasses import replace

import pytest

from companion.architect.agent import Project
from companion.architect.blueprint import Blueprint
from companion.architect.game import World
from companion.architect.site import Surface, Survey
from companion.architect.terrain import candidates


@pytest.fixture
def site_dialog(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from desktop.architect_site import SiteDialog, heightmap

    app = qt.QApplication.instance() or qt.QApplication([])
    windows = []

    def show(project):
        dialog = SiteDialog(None, project, heightmap(project.survey, project.choices))
        windows.append(dialog)
        dialog.show()
        app.processEvents()
        return dialog

    yield show
    for dialog in windows:
        dialog.close()
    app.processEvents()


def sample(**filters) -> Project:
    world = World(
        "synthetic",
        "mock",
        "overworld",
        (0, 68, 0),
        -64,
        319,
        True,
        frozenset({"stone"}),
        terrain=2,
    )
    surface = Surface(64, "dirt", "plains", False, ground_state="dirt", below="stone")
    columns = {(x, z): surface for x in range(-20, 21) for z in range(-20, 21)}
    columns[-20, -20] = replace(surface, guarded=True)
    columns[-19, -20] = replace(surface, water_y=70)
    columns[-18, -20] = replace(surface, canopy_y=73)
    del columns[-17, -20]
    site = Survey(world, columns, 20)
    blocks = {(x, 0, z): "stone" for x in range(6) for z in range(6) if (x, z) != (3, 3)}
    bp = Blueprint("测试轮廓", "synthetic", blocks)
    plans = tuple(candidates(bp, site, **filters))
    return Project(bp, {}, plan=plans[0], survey=site, choices=plans)


def test_site_map_uses_projected_cells_not_bounding_box_and_switches_without_authority(site_dialog):
    project = sample(rotations=(0,))
    dialog = site_dialog(project)
    assert len({dialog.base.pixel(x, 0) for x in range(4)}) == 4
    assert dialog.choices.currentIndex() == 0
    x, _, z = project.plan.origin
    left, top, *_ = project.survey.bounds
    i, j = x - left, z - top
    overlay = dialog.map.image
    assert overlay.pixel(i, j) != dialog.base.pixel(i, j)
    assert overlay.pixel(i + 3, j + 3) == dialog.base.pixel(i + 3, j + 3)
    dialog.choices.setCurrentIndex(1)
    assert dialog.map.plan is project.choices[1]
    assert project.plan is project.choices[0]
    dialog.zoom.click()
    dialog.breakdown.click()
    assert dialog.map.zoom and dialog.penalties.isVisible()
    assert not dialog.grab().isNull()
    assert not dialog.preferences() and "授权" in dialog.hint.text()


def test_filter_reset_preserves_existing_scope_until_fresh_survey(site_dialog):
    project = sample(rotations=(270,), max_relief=8, allow_cut=False)
    dialog = site_dialog(project)
    assert dialog.rotation.currentIndex() == 4
    assert dialog.level.currentIndex() == 2 and dialog.no_cut.isChecked()
    assert not dialog.preferences()
    dialog.rotation.setCurrentIndex(0)
    assert dialog.preferences() == {"max_relief": 8, "allow_cut": False}
    dialog.level.setCurrentIndex(0)
    dialog.no_cut.click()
    assert dialog.preferences() == {"rotations": (0, 90, 180, 270)}
    assert dialog.apply.text() == "重新勘测"
    old = site_dialog(replace(project, activity={"intent"}))
    assert not old.apply.isEnabled() and not old.no_cut.isEnabled()


def test_failed_search_shows_real_explanation_and_rescan_action(site_dialog):
    project = replace(sample(), plan=None, choices=(), message="存在未知列，请重新勘测")
    dialog = site_dialog(project)
    assert dialog.choices.currentIndex() == -1
    assert not dialog.zoom.isEnabled() and not dialog.breakdown.isVisible()
    assert dialog.details.text() == project.message
    assert dialog.apply.text() == "重新勘测"
