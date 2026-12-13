"""Offline checks for the Notre-Dame experiment archive."""

import hashlib
import json

import pytest

from companion.architect import formats, landmarks
from companion.architect.blueprint import Blueprint


@pytest.fixture
def bench():
    pytest.importorskip("PySide6.QtGui")
    from scripts import benchmark_notre_dame

    return benchmark_notre_dame


def test_archived_inputs_keep_source_hash_and_reject_rebuild_drift(bench, tmp_path):
    bp = Blueprint("fixture", "fixture", {(0, 0, 0): "stone", (1, 1, 2): "lapis_block"})
    nbt = tmp_path / "workbench.nbt"
    nbt.write_bytes(formats.encode(bp))
    decoded, origin = bench._archived(nbt)
    assert decoded.blocks == bp.blocks
    assert origin == {"file": nbt.name, "sha256": hashlib.sha256(nbt.read_bytes()).hexdigest()}

    final = tmp_path / "final.json"
    assert not bench._verify(bp, final)
    final.write_text(json.dumps(bp.pack()), encoding="utf-8")
    assert bench._verify(bp, final)["verified_version"] == bp.version
    with pytest.raises(ValueError, match="版本不一致"):
        bench._verify(bp.transform(replace={"stone": "glass"}), final)


def test_legacy_design_and_review_ablations_are_independent(bench):
    ref = landmarks.identify("巴黎圣母院")
    bp = bench._legacy(ref, 64)
    original = bench._measure(ref, bp)
    assert original["legacy"]["passed"]
    assert not original["audit"]["passed"]
    variants = bench._ablations(ref, bp)
    assert all(row["base"] == "old64" for row in variants.values())
    assert variants["no_text_or_urls"]["changed_cells"] == 0
    assert variants["no_text_or_urls"]["version"] == original["version"]
    tower = variants["tower_minus_5m"]
    assert tower["changed_cells"] > 0
    assert not tower["legacy"]["checks"]["西面双塔"]
    stone = variants["stone_except_glass_and_lapis"]
    assert set(stone["materials"]) == {"stone", "glass", "lapis_block"}
    assert stone["legacy"]["checks"] == original["legacy"]["checks"]
    window = variants["west_lapis_to_glass"]
    assert window["changed_cells"] == sum(
        z == 0 and b == "lapis_block" for (_, _, z), b in bp.blocks.items()
    )
    assert window["legacy"]["checks"] == original["legacy"]["checks"]
    assert bp.version == original["version"]


def test_nave_section_preserves_cells_and_plan_follows_scale(bench):
    blocks = {
        (0, 0, 2): "stone",
        (3, 1, 3): "quartz_block",
        (1, 0, 0): "glass",
        (1, 4, 2): "glass",
        (4, 2, 2): "glass",
        (2, 1, 7): "glass",
    }
    bp = Blueprint("fixture", "fixture", blocks, (8, 8, 12))
    assert bench._section(bp).blocks == {(0, 0, 0): "stone", (3, 1, 1): "quartz_block"}
    assert bp.blocks == blocks
    assert all(view.camera().relief for view in bench.VIEWS.values())
    assert bench.VIEWS["plan"].camera(64).layer == 2
    assert bench.VIEWS["plan"].camera(144).layer == 4
    assert bench.VIEWS["plan"].camera().floor


def test_offscreen_archive_writes_matching_views_and_comparison(bench, monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert app is not None
    bp = bench._legacy(landmarks.identify("巴黎圣母院"), 64)
    views = bench._render(bp, "old64", tmp_path, 3)
    assert views.keys() == bench.VIEWS.keys()
    for key, name in views.items():
        image = bench.QImage(str(tmp_path / name))
        assert (image.width(), image.height()) == tuple(n // 3 for n in bench.VIEWS[key].pixels)
    row = dict(views=views, size=bp.size, blocks=len(bp.blocks))
    # Reuse a single fixture solely to test the panel's writer and caption layout.
    panel = bench._panel("west", dict.fromkeys(bench.PRIMARY, row), tmp_path, 3)
    assert panel == "compare-west.jpg"
    assert not bench.QImage(str(tmp_path / panel)).isNull()
