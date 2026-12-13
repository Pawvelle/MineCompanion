"""Small synthetic meshes only. No downloaded models, textures, or geometry libraries."""

import base64
import json
import struct

import pytest

from companion.architect import voxelizer
from companion.architect.voxelizer import voxelize

CUBE = b"""v -1 -1 -1
v  1 -1 -1
v  1  1 -1
v -1  1 -1
v -1 -1  1
v  1 -1  1
v  1  1  1
v -1  1  1
f 1 2 3 4
f -4 -3 -2 -1
f 1 4 8 5
f 2 3 7 6
f 1 2 6 5
f 3 4 8 7
"""

TRIANGLE = b"""v 0 0 0 1 0 0
v 2 0 0 1 0 0
v 0 1 0 1 0 0
f 1 2 3
"""


def test_analytic_cube_exact_shell_and_enclosed_fill():
    shell = voxelize(CUBE, "tiny.OBJ", 5)
    assert shell.size == (5, 5, 5)
    assert shell.blocks.keys() == {
        (x, y, z)
        for x in range(5)
        for y in range(5)
        for z in range(5)
        if {0, 4}.intersection((x, y, z))
    }
    assert shell.materials.keys() == {"stone_bricks", "smooth_sandstone"}
    solid = voxelize(CUBE, "tiny.OBJ", 5, solid=True)
    assert solid.size == shell.size
    assert len(solid.blocks) == 125 and solid.blocks[2, 2, 2] == "stone"
    assert all(solid.blocks[p] == b for p, b in shell.blocks.items())
    assert voxelize(CUBE, "tiny.OBJ", 5, solid=True).version == solid.version
    with pytest.raises(ValueError, match="封闭"):
        voxelize(TRIANGLE, "open.obj", 5, solid=True)


def test_sparse_triangle_xy_and_palette_variants():
    triangle = voxelize(TRIANGLE, "small.obj", 4)
    assert triangle.size == (7, 4, 1)
    assert triangle.materials.keys() == {"red_concrete"}
    assert (6, 3, 0) not in triangle.blocks
    assert (1, 2, 0) in triangle.blocks
    custom = voxelize(b"usemtl lapis_block\n" + TRIANGLE, "small.obj", 4)
    assert custom.materials.keys() == {"lapis_block"}
    assert custom.blocks.keys() == triangle.blocks.keys()


@pytest.mark.parametrize(
    "payload",
    [
        b"mtllib ../other.mtl\n" + CUBE,
        b"call file://test\n" + CUBE,
        b"usemtl command_block\n" + CUBE,
        b"v 0 0 0\nf 0 1 2\n",
        b"v NaN 0 1\n" + CUBE,
        CUBE + b"f 1 3 2 4\n",
        TRIANGLE.replace(b"v 2", b"v 5000"),
        b"v 0 1 0\nf 1 1 1\n",
    ],
)
def test_obj_refuses_external_files_bad_faces_and_resource_excess(payload):
    with pytest.raises(ValueError):
        voxelize(payload, "model.obj", 12)


def test_ascii_ply_colored_triangle_and_strict_header():
    data = b"""ply
format ascii 1.0
comment local
element vertex 3
property float x
property float y
property float z
property uchar red
property uchar green
property uchar blue
element face 1
property list uchar int vertex_indices
end_header
0 0 0 255 0 0
2 0 0 255 0 0
0 1 0 255 0 0
3 0 1 2
"""
    assert voxelize(data, "a.ply", 4).blocks == voxelize(TRIANGLE, "a.obj", 4).blocks
    with pytest.raises(ValueError):
        voxelize(data.replace(b"ascii", b"binary"), "bad.ply", 4)


def test_ascii_and_binary_stl_match_after_up_axis_normalization():
    ascii_mesh = b"""solid triangle
facet normal 0 -1 0
outer loop
vertex 0 0 0
vertex 2 0 0
vertex 0 0 1
endloop
endfacet
endsolid triangle
"""
    binary = b"solid".ljust(80, b" ") + struct.pack(
        "<I12fH", 1, 0, -1, 0, 0, 0, 0, 2, 0, 0, 0, 0, 1, 0
    )
    a = voxelize(ascii_mesh, "a.stl", 4)
    b = voxelize(binary, "b.stl", 4)
    assert a.blocks == b.blocks
    assert a.blocks.keys() == voxelize(TRIANGLE, "a.obj", 4).blocks.keys()
    with pytest.raises(ValueError):
        voxelize(binary, "wrong_axis.stl", 4, up="Y")
    with pytest.raises(ValueError):
        voxelize(binary[:-1], "short.stl", 4)


def scene():
    data = struct.pack("<9f3H", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 2)
    doc = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"translation": [12, 5, -9], "children": [1]}, {"mesh": 0, "scale": [2, 1, 1]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [1, 0, 0, 1]}}],
        "accessors": [
            {"type": "VEC3", "componentType": 5126, "count": 3, "bufferView": 0},
            {"type": "SCALAR", "componentType": 5123, "count": 3, "bufferView": 1},
        ],
        "bufferViews": [
            {"buffer": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 6},
        ],
        "buffers": [{"byteLength": len(data)}],
    }
    return doc, data


def glb(doc, data):
    raw = json.dumps(doc).encode()
    raw += b" " * (-len(raw) % 4)
    data += b"\0" * (-len(data) % 4)
    return (
        struct.pack("<4sIII4s", b"glTF", 2, len(raw) + len(data) + 28, len(raw), b"JSON")
        + raw
        + (struct.pack("<I4s", len(data), b"BIN\0") + data)
    )


def test_glb_and_inline_gltf_node_composition_indices_and_linear_color():
    doc, data = scene()
    result = voxelize(glb(doc, data), "test.glb", 4)
    assert result.blocks == voxelize(TRIANGLE, "a.obj", 4).blocks
    prefix = "data:application/octet-stream;base64,"
    doc["buffers"][0]["uri"] = prefix + base64.b64encode(data).decode()
    assert voxelize(json.dumps(doc).encode(), "test.gltf", 4).blocks == result.blocks
    doc["buffers"][0]["uri"] = "file:///model.bin"
    with pytest.raises(ValueError):
        voxelize(json.dumps(doc).encode(), "no.gltf", 4)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(images=[{"uri": "https://example.invalid/a.png"}]),
        lambda d: d["nodes"][1].update(children=[0]),
        lambda d: d["nodes"][1].update(mesh=-1),
        lambda d: d["nodes"][0].update(scale=[1, float("inf"), 1]),
        lambda d: d["buffers"][0].update(uri="file:///tmp/a"),
        lambda d: d["accessors"][0].update(count=500000000),
        lambda d: d["bufferViews"][0].update(byteOffset=4),
        lambda d: d["accessors"][1].update(sparse={}),
        lambda d: d["meshes"][0]["primitives"][0].update(mode=0),
    ],
)
def test_glb_fails_closed_on_untrusted_or_invalid_input(mutate):
    doc, data = scene()
    mutate(doc)
    with pytest.raises(ValueError):
        voxelize(glb(doc, data), "bad.glb", 9)


def test_projection_and_file_budgets(monkeypatch):
    monkeypatch.setattr(voxelizer, "MAX_PROJECTIONS", 5)
    with pytest.raises(ValueError, match="计算预算"):
        voxelize(CUBE, "tower.obj", 40)
    with pytest.raises(ValueError, match="8 MiB"):
        voxelize(b" " * (voxelizer.MAX_BYTES + 1), "bad.obj", 5)
    with pytest.raises(ValueError):
        voxelize(CUBE, "wrong.zip", 5)


def test_normalized_glb_vertex_colors_and_invalid_indices():
    doc, data = scene()
    doc["materials"][0] = {}
    doc["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"] = 2
    doc["accessors"].append(
        {"componentType": 5121, "normalized": True, "type": "VEC4", "count": 3, "bufferView": 2}
    )
    doc["bufferViews"].append({"buffer": 0, "byteLength": 12, "byteOffset": 44})
    data += b"\0\0" + bytes([255, 0, 0, 255]) * 3
    doc["buffers"][0]["byteLength"] = len(data)
    assert voxelize(glb(doc, data), "red.glb", 4).materials.keys() == {"red_concrete"}
    with pytest.raises(ValueError):
        voxelize(glb(doc, data[:36] + bytes([3]) + data[37:]), "bad.glb", 4)


def test_duplicate_key_external_and_malformed_buffers_fail_closed():
    doc, data = scene()
    doc["buffers"][0]["uri"] = (
        "data:application/octet-stream;base64," + base64.b64encode(data).decode()
    )
    raw = json.dumps(doc).encode()
    for malformed in (
        raw.replace(b'"mesh": 0', b'"mesh": 0, "mesh": 1'),
        raw.replace(b'"mesh": 0', b'"mesh": 0, "uri": "https://example.invalid"'),
        raw.replace(b";base64,", b";base64,%"),
    ):
        with pytest.raises(ValueError):
            voxelize(malformed, "bad.gltf", 8)
