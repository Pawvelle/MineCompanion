"""Offline design, archive, structure format, and hostile input checks."""

import gzip
import struct
import zlib

import pytest

from companion.architect import formats
from companion.architect.agent import Architect
from companion.architect.archive import Archive
from companion.architect.blueprint import Blueprint, state
from companion.architect.design import brief, compile_recipe
from companion.mock_controller import MockController


def plan():
    return Blueprint(
        "test",
        "test",
        {
            (0, 0, 0): "minecraft:stone",
            (1, 1, 1): "air",
            (16, 3, 23): "oak_stairs[shape=inner_left,facing=west,waterlogged=false,half=top]",
        },
        (17, 4, 25),
    )


def test_rotation_and_sparse_states():
    bp = plan()
    assert bp.transform(1).size == (25, 4, 17)
    assert "facing=north" in bp.transform(1).blocks[1, 3, 16]
    mirrored = bp.transform(mirror=True)
    assert "inner_right" in mirrored.blocks[0, 3, 23]
    assert mirrored.transform(mirror=True).version == bp.version
    assert bp.transform(3).transform(1).version == bp.version
    assert Blueprint.unpack(bp.pack()).version == bp.version
    assert bp.diff(bp.transform(replace={"air": "glass"})) == {(1, 1, 1): ("air", "glass")}
    with pytest.raises(TypeError):
        bp.blocks[0, 0, 0] = "air"


@pytest.mark.parametrize(
    "raw",
    [
        "minecraft:fake_unknown",
        "stone[lit=true]",
        "oak_stairs[facing=east,facing=west]",
        "oak_stairs[half=middle]",
        "othermod:stone",
    ],
)
def test_registry(raw):
    with pytest.raises(ValueError):
        state(raw)


@pytest.mark.parametrize("sponge", [False, True])
def test_structure_roundtrip_preserves_absence_air_and_properties(sponge):
    bp = plan()
    compressed = formats.encode(bp, sponge)
    assert gzip.decompress(compressed)[:3] == b"\x0a\0\0"
    for raw in (
        compressed,
        gzip.decompress(compressed),
        zlib.compress(gzip.decompress(compressed)),
    ):
        restored = formats.decode(raw, "test")
        assert bp.size == restored.size and not bp.diff(restored)
        assert (0, 1, 0) not in restored.blocks and restored.blocks[1, 1, 1] == "air"
    for malformed in (compressed[:-1], compressed + compressed, b"\x0a\0\0\x07\0\0\xff" * 10):
        with pytest.raises(ValueError):
            formats.decode(malformed, "test")


def test_nbt_rejects_entities_bad_version_bombs_and_duplicate_tags(monkeypatch):
    raw = gzip.decompress(formats.encode(plan()))
    version = struct.pack(">i", 4786)
    for bad in (
        raw.replace(version, struct.pack(">i", 7000)),
        raw[:-1] + b"\x03\x00\x0bDataVersion" + version + b"\0",
        raw[:-1] + b"\x03\x00\x08Entities" + version + b"\0",
    ):
        with pytest.raises(ValueError):
            formats.decode(bad, "test")
    monkeypatch.setattr(formats, "RAW_LIMIT", 500)
    with pytest.raises(ValueError):
        formats.decode(gzip.compress(b"A" * 5000), "test")


def test_import_1218_iron_chain_rename():
    raw = gzip.decompress(formats.encode(Blueprint("x", "x", {(0, 0, 0): "iron_chain[axis=y]"})))
    raw = raw.replace(struct.pack(">i", 4786), struct.pack(">i", 4440))
    raw = raw.replace(b"\0\x14minecraft:iron_chain", b"\0\x0fminecraft:chain")
    assert formats.decode(raw, "test").blocks[0, 0, 0] == "iron_chain[axis=y]"


def part(**kw):
    return {"shape": "box", "material": "stone", "at": [0, 0, 0], "size": [4, 2, 2], **kw}


@pytest.mark.parametrize(
    "shape",
    [
        "box",
        "wall",
        "cylinder",
        "dome",
        "cone",
        "frustum",
        "pyramid",
        "arch",
        "stair",
        "lattice",
        "gable",
        "sphere",
    ],
)
def test_shapes(shape):
    spec = {"parts": [part(shape=shape, size=[7, 8, 9], hollow=True, turns=1, mirror=True)]}
    assert compile_recipe("x", spec).version == compile_recipe("x", spec).version


def test_repeat_boolean_and_conditional():
    bp = compile_recipe(
        "x",
        {
            "parts": [
                part(repeat=4, offset=[5, 0, 0], when="even"),
                part(op="subtract", size=[1, 2, 2]),
                part(op="intersect", size=[11, 2, 2]),
            ]
        },
    )
    assert len(bp.blocks) == 16 and bp.size == (11, 2, 2)


@pytest.mark.parametrize(
    "bad",
    [
        part(at=[True, 0, 0]),
        part(size=[512, 512, 512]),
        part(at=[-1, 0, 0]),
        part(repeat=99),
        part(op="exec"),
        part(shell="ls"),
        part(material="command_block"),
        part(shape="lambda"),
    ],
)
def test_untrusted_recipe_cannot_request_actions_or_exhaust_work(bad):
    with pytest.raises(ValueError):
        compile_recipe("x", {"parts": [bad]})


@pytest.mark.parametrize("text", ["现代博物馆", "在湖边设计一栋精致的日式别墅", "哥特教堂 19x9x25"])
async def test_local_design_save_revision_and_mock_boundary(tmp_path, text):
    designer = Architect(MockController(), Archive(tmp_path))
    p = await designer.prepare("design", text, 48)
    assert p.blueprint.version == compile_recipe(text, brief(text)).version
    assert not p.allowed and p.meta["structure"]["components"] == 1
    changed = await designer.revise(p, 1, True, {"glass": "blue_concrete"})
    assert p.blueprint.diff(changed.blueprint)
    loaded = await designer.reopen(changed.blueprint.version, p.blueprint.version)
    assert loaded.previous.version == p.blueprint.version and not loaded.allowed


async def test_same_design_retains_provenance(tmp_path):
    db = Archive(tmp_path)
    bp = plan()
    db.save(bp, {"source": "first"})
    db.save(bp, {"source": "second"})
    assert [
        event["meta"]["source"] for _, phase, event in db.events(bp.version) if phase == "source"
    ] == ["first", "second"]
    assert db.load(bp.version)[1]["source"] == "second"


async def test_revision_geometry_is_assessed_in_original_reference_axes(tmp_path):
    designer = Architect(MockController(), Archive(tmp_path))
    p = await designer.prepare("landmark", "比萨斜塔", 64, use_site=False)
    assert p.meta["review"]["passed"]
    a = await designer.revise(p, 1, False, {})
    b = await designer.revise(a, 2, True, {})
    assert b.meta["review"] == p.meta["review"]
    assert b.meta["orientation"] == [1, True]
    with pytest.raises(ValueError, match="没有变化"):
        await designer.revise(b, 0, False, {})
