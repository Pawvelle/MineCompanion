"""Local mesh primitives, model-visible projections and reference feedback (no API)."""

import json

import pytest

from companion.architect import model
from companion.architect.design import compile_assembly, compile_recipe, projection
from companion.architect.inspection import components
from companion.architect.landmarks import identify

CORNERS = [[0, 0, 0], [16, 8, 0], [16, 0, 16], [0, 8, 16]]


def patch(**fields):
    return (
        dict(
            id="shell",
            shape="surface",
            at=[0, 0, 0],
            size=[17, 9, 17],
            points=CORNERS,
            material="stone",
        )
        | fields
    )


def test_twisted_surface_passes_through_saddle_point_and_all_four_corners():
    bp = compile_recipe("patch", dict(parts=[patch()]))
    assert all(tuple(p) in bp.blocks for p in CORNERS)
    assert (8, 4, 8) in bp.blocks and (8, 0, 8) not in bp.blocks
    assert len({(x, z) for x, y, z in bp.blocks}) == 17 * 17
    assert components(set(bp.blocks)) == (1, 0)
    assert set(bp.materials) == {"stone"}


def test_triangles_share_edges_and_follow_group_transform():
    group = dict(
        id="roof",
        shape="group",
        at=[0, 0, 0],
        size=[17, 9, 17],
        turns=1,
        repeat=2,
        offset=[17, 0, 0],
    )
    parts = [
        group,
        patch(parent="roof", points=CORNERS[:3]),
        patch(parent="roof", id="other", points=[CORNERS[i] for i in (0, 2, 3)]),
    ]
    bp = compile_recipe("triangles", dict(parts=parts))
    assert (8, 0, 8) in bp.blocks and (25, 0, 8) in bp.blocks
    assert (8, 4, 8) not in bp.blocks
    assert bp.size == (34, 9, 17)


@pytest.mark.parametrize(
    "item",
    [
        patch(points=[CORNERS[i] for i in (0, 2, 1, 3)]),
        patch(points=[[0, 0, 0], [1, 1, 1], [2, 2, 2]]),
        patch(points=CORNERS[:2]),
        patch(hollow=True),
        patch(size=[16, 9, 17]),
        patch(size=[512, 1, 512], points=[[0, 0, 0], [511, 0, 0], [0, 0, 511]]),
    ],
)
def test_untrusted_surface_must_be_valid_and_bounded(item):
    with pytest.raises(ValueError):
        compile_recipe("invalid", dict(parts=[item]))


def test_first_visible_face_matches_qt_axes():
    spec = {
        "parts": [
            dict(shape="box", at=[i % 2, 0, i // 2], size=[1, 1, 1], material=b)
            for i, b in enumerate(("glass", "gold_block", "sea_lantern", "stone"))
        ]
    }
    plan = compile_assembly("axes", spec)
    assert projection(plan, "side")["rows"] == ["##"]
    assert projection(plan, "top")["rows"] == ["*#", "G#"]


async def test_local_model_tool_receives_reference_diagnostics_without_an_api():
    meter = model._Meter(model.ModelConfig())
    meter.prepare("只测一个构件", identify("巴黎圣母院"), None)
    result = json.loads(await model._tool("measure", json.dumps(dict(parts=[patch()])), meter))
    feedback = result["whole_if_full"]
    assert "可辨细节的分辨率" in feedback["unmet_probes"]
    assert "unmeasured" in feedback
    assert meter.calls == 0
