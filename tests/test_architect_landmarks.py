"""Deterministic design checks and explicitly mocked public reference services."""

import json
from dataclasses import asdict, replace

import httpx
import pytest

from companion.architect import research
from companion.architect.blueprint import PALETTE, Blueprint, registry
from companion.architect.geometry import Field, beam
from companion.architect.landmarks import CATALOGUE, identify, reconstruct
from companion.architect.quality import review


@pytest.mark.parametrize("ref", CATALOGUE, ids=lambda ref: ref.family + "-" + ref.name)
@pytest.mark.parametrize("height", [48, 64, 96])
def test_reference_geometry(ref, height):
    blocks = reconstruct(ref, height)
    bp = Blueprint(ref.name, "parametric", blocks)
    assert (
        min(x for x, _, _ in blocks),
        min(y for _, y, _ in blocks),
        min(z for _, _, z in blocks),
    ) == (0, 0, 0)
    assert bp.size[1] == height
    assert len(bp.materials) > 1 and bp.materials.keys() <= PALETTE.keys()
    assert not any(registry()[b] for b in bp.materials)
    assert ref.facts and ref.estimates and ref.sources
    assert all(link.startswith("https://") for link in ref.sources)
    report = review(ref, blocks)
    assert report["passed"], report
    if ref.family == "sails":
        assert report["metrics"]["symmetry"] is None
        assert report["metrics"]["roof_groups"] == 3
        assert min(report["metrics"]["silhouette_peaks"]) >= 3
    else:
        assert report["metrics"]["symmetry"] >= 0.985
    assert json.loads(json.dumps(asdict(ref)))["description"] == ref.description


def test_accurate_scale_and_pyramid_holdout():
    a = identify("帮我建造吉萨大金字塔")
    b = identify("Khafre")
    assert a.family == b.family
    assert a.width_m != b.width_m and a.height_m != b.height_m
    for ref in (a, b):
        projected = review(ref, reconstruct(ref, 64))["metrics"]
        assert projected["front_iou"] >= 0.925 and projected["side_iou"] >= 0.925
    # A shape not present in the catalogue exercises both independent axes.
    new = identify("自有模型 金字塔 30.5×32×42")
    check = review(new, reconstruct(new, 64))
    assert check["metrics"]["size"] == (61, 64, 84)
    assert "手工" in check["summary"] and not new.sources
    with pytest.raises(ValueError, match="多个"):
        identify("胡夫金字塔与卡夫拉金字塔")
    with pytest.raises(ValueError, match="未确定"):
        identify("金字塔")


@pytest.mark.parametrize("name", ["圆塔", "方塔", "穹顶"])
def test_custom_building(name):
    ref = identify(f"示意建筑 {name} 20x30x16")
    cells = reconstruct(ref, 60)
    assert cells == reconstruct(ref, 60)
    assert review(ref, cells)["passed"]


def test_full_scale_tower_and_damaged_deck():
    ref = identify("Eiffel Tower")
    cells = reconstruct(ref, 330)
    reviewed = review(ref, cells)
    assert reviewed["passed"]
    assert reviewed["metrics"]["size"] == (125, 330, 125)
    assert reviewed["metrics"]["deck_levels"] == (57, 115, 276)
    assert reviewed["metrics"]["foot_width"] == 25
    del cells[(62, 115, 62)]
    assert not review(ref, cells)["checks"]["三层平台"]
    assert not review(ref, reconstruct(ref, 36))["passed"]


def test_roof_and_lean_require_specific_landmark_features():
    ref = identify("祈年殿")
    blocks = reconstruct(ref, 48)
    assert review(ref, blocks)["metrics"]["eave_levels"] == [17, 25, 32]
    discolored = {p: "quartz_block" if b == "gold_block" else b for p, b in blocks.items()}
    assert not review(ref, discolored)["checks"]["金色宝顶"]
    pisa = identify("比萨斜塔")
    vertical = reconstruct(replace(pisa, tilt_deg=0), 64)
    assert not review(pisa, vertical)["checks"]["塔轴倾斜"]


@pytest.mark.parametrize("height", [True, None, 0, -1, 385, 1000, 24.1])
def test_sizing_and_identity_limits(height):
    with pytest.raises(ValueError):
        reconstruct(identify("胡夫金字塔"), height)


def test_limits_before_allocating_and_connected_beam():
    with pytest.raises(ValueError):
        reconstruct(identify("错误尺寸 方塔 9000x0.0001x100"), 64)
    with pytest.raises(ValueError):
        reconstruct(identify("祈年殿"), 192)
    with pytest.raises(ValueError):
        identify("错误尺寸 方塔 1x1x0")
    with pytest.raises(ValueError):
        review(identify("胡夫金字塔"), {(5, 5, 5): "smooth_sandstone"})
    path = list(beam((0, 0, 0), (10, -12, 31)))
    assert path[-1] == (10, -12, 31)
    assert all(
        sum(abs(x - y) for x, y in zip(a, b, strict=True)) == 1 for a, b in zip(path, path[1:])
    )
    field = Field()
    field.add(path, "quartz_block")
    assert len(field.blocks) == len(path)


def test_mock_wikidata_multi_value_units_and_cache(monkeypatch):
    requests = []

    def mock_read(url, media_type, limit):
        requests.append(url)
        assert url.startswith("https://www.wikidata.org/w/api.php?")
        assert media_type == "application/json" and limit <= 2_000_000
        if len(requests) == 1:
            return b'{"search":[{"id":"Q123","label":"Tower","url":"file:///ignored"}]}'

        def quantity(value, unit="Q11573", rank="normal"):
            return {
                "rank": rank,
                "mainsnak": {
                    "snaktype": "value",
                    "datavalue": {
                        "type": "quantity",
                        "value": {
                            "unit": "http://www.wikidata.org/entity/" + unit,
                            "amount": value,
                        },
                    },
                },
            }

        claims = {
            "P2048": [
                quantity("+42"),
                quantity("43"),
                quantity("43"),
                quantity("+50", rank="deprecated"),
                quantity("+33", "Q12345"),
            ]
        }
        return json.dumps({"entities": {"Q123": {"claims": claims}}}).encode()

    monkeypatch.setattr(research, "_read", mock_read)
    research._search.cache_clear()
    try:
        first = research.lookup("Example tower")
        assert first["candidates"] == [
            {
                "id": "Q123",
                "label": "Tower",
                "source": "https://www.wikidata.org/wiki/Q123",
                "height_m": [42.0, 43.0],
            }
        ]
        first["candidates"].clear()
        assert research.lookup("Example tower")["candidates"]
        assert len(requests) == 2
    finally:
        research._search.cache_clear()


@pytest.mark.parametrize("query", ["https://localhost", "file:///untrusted", "A\nB", "a" * 81])
def test_no_untrusted_addresses(query):
    with pytest.raises(ValueError):
        research.lookup(query)
    with pytest.raises(ValueError):
        research._read(query, "application/json", 1024)


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "text/html"},
        {"Content-Type": "image/jpeg", "Content-Encoding": "gzip"},
        {"Content-Type": "image/jpeg"},
    ],
)
def test_mock_corrupt_media_rejected(monkeypatch, headers):
    def mock_stream(method, url, **kwargs):
        assert not kwargs["follow_redirects"] and not kwargs["trust_env"]
        assert url.startswith("https://upload.wikimedia.org/wikipedia/commons/thumb/")

        class Stream:
            def __enter__(self):
                return httpx.Response(200, headers=headers, stream=httpx.ByteStream(b"bad"))

            def __exit__(self, *args):
                return False

        return Stream()

    monkeypatch.setattr(httpx, "stream", mock_stream)
    ref = identify("祈年殿")
    research._thumbnail.cache_clear()
    with pytest.raises(ValueError):
        research.fetch_photo(ref)
    with pytest.raises(ValueError):
        research.fetch_photo(replace(ref, photo="file:///private"))
    with pytest.raises(ValueError):
        research._read("https://upload.wikimedia.org/wikipedia/commons/thumb/a", "image/jpeg", 2)


@pytest.mark.parametrize(
    ("name", "material", "criterion"),
    [
        ("大本钟", "sea_lantern", "四面表盘"),
        ("Taj Mahal", "gold_block", "鎏金尖顶"),
        ("巴黎圣母院", "lapis_block", "西玫瑰窗"),
        ("悉尼歌剧院", "glass", "玻璃幕墙"),
    ],
)
def test_landmark_features_fail_when_removed(name, material, criterion):
    ref = identify(name)
    blocks = reconstruct(ref, 64)
    recolored = {
        p: ("stone" if b in (material, "lapis_block", "glass") else b) for p, b in blocks.items()
    }
    assert not review(ref, recolored)["checks"][criterion]


def test_arena_opening_and_shell_separation():
    ref = identify("Colosseum")
    bp = Blueprint(ref.name, "parametric", reconstruct(ref, 36))
    width, height, depth = bp.size
    enclosed = dict(bp.blocks)
    enclosed[(width // 2, height - 1, depth // 2)] = "stone"
    assert not review(ref, enclosed)["checks"]["露天场心"]
    ref = identify("Sydney Opera House")
    assert review(ref, reconstruct(ref, 49))["metrics"]["roof_groups"] == 3


def test_catalogue_is_complete_and_pins_are_scoped():
    for record in CATALOGUE:
        assert len(research._PINS[record.name][1]) == 64
        assert record.photo.startswith("https://commons.wikimedia.org/wiki/File:")
        assert "creativecommons.org/" in record.credit
        for alias in (record.name, *record.aliases):
            assert identify(alias) == record
    with pytest.raises(ValueError):
        reconstruct(replace(identify("Big Ben"), levels=()), 96)
