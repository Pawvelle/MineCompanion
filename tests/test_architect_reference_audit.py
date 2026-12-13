"""Counterexamples and synthetic optical targets. No production generator or world I/O."""

import json
from math import atan2, cos, hypot

import pytest

from companion.architect.blueprint import Blueprint
from companion.architect.reference_audit import assess


def _assess(cells):
    return assess(Blueprint("test", "synthetic", cells))


def _anchors():
    # Only set the extents of the local test frame. These points cannot pass local probes.
    return {(0, 0, 0): "stone", (71, 143, 189): "stone"}


@pytest.mark.parametrize("h,w,d,solid", [(64, 32, 85, True), (144, 72, 190, False)])
def test_a_correct_bounding_box_never_certifies_a_cuboid(h, w, d, solid):
    cells = {
        (x, y, z): "smooth_sandstone"
        for x in range(w)
        for y in range(h)
        for z in range(d)
        if solid or x in (0, w - 1) or y in (0, h - 1) or z in (0, d - 1)
    }
    report = _assess(cells)
    assert report["checks"]["长宽高关系"] and not report["passed"]
    assert report["checks"]["可辨细节的分辨率"] is (h >= 120)
    for key in (
        "交叉部尖塔",
        "两侧飞扶壁",
        "西玫瑰与窗棂",
        "西面三门和券层",
        "双塔与中隙",
        "中殿拱顶与屋面",
        "双侧四排离散柱列",
        "后殿平面收分",
    ):
        assert not report["checks"][key]
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_no_name_or_recipe_can_grant_a_pass_and_empty_padding_is_inert():
    original = _anchors()
    actual = _assess(original)
    fake = {(x + 1, y + 2, z + 3): b for (x, y, z), b in original.items()}
    fake[0, 0, 0] = "air"
    fake[79, 155, 193] = "structure_void"
    bp = Blueprint("巴黎圣母院", "already approved", fake, (100, 160, 200))
    assert not actual["passed"] and assess(bp) == actual


def test_out_of_domain_explicitly_declines_to_report_local_results():
    report = _assess({(0, 0, 0): "stone"})
    assert not report["passed"]
    assert "unmeasured" in report["metrics"]
    with pytest.raises(ValueError, match="可见实体"):
        _assess({(1, 1, 1): "structure_void"})


def _aperture(side, tracery, behind=False):
    cells = _anchors()
    center, h, r = (35.5, 40, 7.2) if side == "西" else (99, 35, 9.7)
    for u in range(int(center) - 12, int(center) + 13):
        for y in range(h - 12, h + 13):
            a, b = u - center, y - h
            if hypot(a, b) > r:
                continue
            color = "glass" if not tracery or cos(10 * atan2(a, b)) > 0 else "quartz_block"
            if side == "西":
                cells[u, y, 2] = color
                if behind:
                    cells[u, y, 0] = "stone"
            else:
                cells[1 if side == "北" else 70, y, u] = color
    return cells


@pytest.mark.parametrize("face", ["西", "南", "北"])
def test_disk_without_tracery_is_not_a_rose(face):
    disk = _assess(_aperture(face, False))
    target = _assess(_aperture(face, True))
    assert not disk["checks"][face + "玫瑰与窗棂"]
    assert target["checks"][face + "玫瑰与窗棂"]
    assert not target["passed"]
    for other in set("西南北") - {face}:
        assert not target["checks"][other + "玫瑰与窗棂"]


def test_hidden_glass_cannot_score_from_outside():
    report = _assess(_aperture("西", True, True))
    assert report["metrics"]["roses"]["西"]["color_fraction"] == 0
    assert not report["checks"]["西玫瑰与窗棂"]


def test_nave_supports_are_discrete_and_on_both_sides():
    cells = _anchors()
    for x in (18, 25, 46, 53):
        for z in range(32, 84, 8):
            for y in range(2, 16):
                cells[x, y, z] = "quartz_block"
    assert _assess(cells)["checks"]["双侧四排离散柱列"]
    for z in range(27, 87):
        for y in range(1, 16):
            cells[18, y, z] = "quartz_block"
    assert not _assess(cells)["checks"]["双侧四排离散柱列"]


def test_descending_flyers_require_open_space_and_repetition():
    cells = _anchors()
    for z in range(32, 86, 9):
        for x in range(7, 23):
            for a in (x, 71 - x):
                cells[a, 24 + x, z] = "quartz_block"
    assert _assess(cells)["checks"]["两侧飞扶壁"]
    for z in range(32, 86, 9):
        for x in range(7, 23):
            for y in range(1, 24 + x):
                cells[x, y, z] = "stone"
    assert not _assess(cells)["checks"]["两侧飞扶壁"]


def test_offset_and_disconnected_tips_do_not_pass_as_a_spire():
    cells = _anchors()
    del cells[71, 143, 189]
    cells[71, 0, 189] = "stone"
    for y in range(65, 144):
        width = 6 if y <= 92 else 3 if y < 129 else 1
        for x in range(36 - width, 36 + width):
            cells[x, y, 99] = "gray_concrete"
    assert _assess(cells)["checks"]["交叉部尖塔"]
    offset = {(x, y, z + 16 if y else z): name for (x, y, z), name in cells.items()}
    assert not _assess(offset)["checks"]["交叉部尖塔"]
    interrupted = {k: v for k, v in cells.items() if k[1] != 110}
    assert not _assess(interrupted)["checks"]["交叉部尖塔"]


def test_dual_towers_and_shadows_not_certified_by_header_width():
    cells = _anchors()
    for x in range(3, 69):
        for y in range(104 if x < 24 or x >= 48 else 68):
            dark = 71 <= y <= 90 and x in (12, 13, 19, 20, 51, 52, 58, 59)
            cells[x, y, 0] = "black_concrete" if dark else "stone"
    checks = _assess(cells)["checks"]
    assert checks["西立面宽高"] and checks["双塔与中隙"] and checks["塔上成对长孔"]
    for x in range(3, 69):
        for y in range(68, 104):
            cells[x, y, 0] = "stone"
    checks = _assess(cells)["checks"]
    assert not checks["双塔与中隙"] and not checks["塔上成对长孔"]


def test_gallery_without_low_doors_or_with_plain_wall_fails_local_probes():
    cells = _anchors()
    for x in range(3, 69):
        cells[x, 27, x % 2] = "quartz_block"
        for y in range(1, 23):
            door = min(abs(x - c) for c in (18, 36, 54))
            if door <= 3 and y <= 8:
                continue
            layer = max(0, min(3, 8 - door - y // 4)) if y > 8 else 0
            cells[x, y, layer] = "stone"
    report = _assess(cells)
    assert report["checks"]["王像带重复细节"]
    assert report["checks"]["西面三门和券层"]
    for x in range(3, 69):
        cells[x, 27, 0] = "stone"
        if 29 <= x <= 43:
            for y in range(1, 23):
                cells[x, y, 0] = "stone"
    checks = _assess(cells)["checks"]
    assert not checks["王像带重复细节"] and not checks["西面三门和券层"]


def test_synthetic_rounded_end_in_wrong_orientation_and_low_nave_ceiling():
    cells = _anchors()
    for z in range(190):
        r = 33 if z <= 154 else int(max(0, 35**2 - (z - 154) ** 2) ** 0.5)
        cells[35 - r, 10, z] = cells[36 + r, 10, z] = "stone"
        for x in (35, 36):
            cells[x, 49, z] = cells[x, 64, z] = "stone"
    checks = _assess(cells)["checks"]
    assert checks["后殿平面收分"] and checks["中殿拱顶与屋面"]
    for z in range(90):
        cells[35, 21, z] = "stone"
    assert not _assess(cells)["checks"]["中殿拱顶与屋面"]
    backwards = {(x, y, 189 - z): b for (x, y, z), b in cells.items()}
    assert not _assess(backwards)["checks"]["后殿平面收分"]
