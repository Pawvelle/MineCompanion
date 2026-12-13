"""Local mesh readers and conservative surface rasterization. No file or resource resolution."""

import base64
import io
import json
import math
import struct
from collections import Counter
from collections.abc import Callable, Iterator
from functools import lru_cache

from ..world import Cell
from .blueprint import MAX_CELLS, PALETTE, Blueprint, check_size

type Point = tuple[float, float, float]
type Face = tuple[Point, Point, Point, str | None]
type Matrix = tuple[tuple[float, ...], ...]

MAX_BYTES = 8 << 20
MAX_FACES = 60_000
MAX_PROJECTIONS = 1_500_000
_COLORS = {name: tuple(bytes.fromhex(color)) for name, color in PALETTE.items()}


def _check(condition: bool, reason: str = "模型格式有误或超出支持范围") -> None:
    if not condition:
        raise ValueError(reason)


def _numbers(values: list | tuple, n: int) -> tuple:
    _check(len(values) == n and all(type(v) in (int, float) and abs(v) <= 1e10 for v in values))
    return tuple(values)


def _point(vector: list[str]) -> Point:
    return _numbers(tuple(map(float, vector)), 3)


@lru_cache(maxsize=4096)
def _closest(rgb: tuple[int, ...]) -> str:
    r, g, b = rgb

    def distance(name: str) -> int:
        x, y, z = _COLORS[name]
        return 2 * (r - x) ** 2 + 4 * (g - y) ** 2 + 3 * (b - z) ** 2

    return min(_COLORS, key=distance)


def _lines(data: bytes) -> Iterator[list[str]]:
    with io.BytesIO(data) as stream:
        for i, raw in enumerate(stream):
            _check(i < 500_000 and len(raw) <= 4096 and b"\0" not in raw)
            fields = raw.partition(b"#")[0].decode("utf-8").split()
            if fields:
                yield fields


def _facets(
    vertices: list[Point],
    colors: list[Point | None],
    indices: list[int],
    material: str | None = None,
) -> Iterator[Face]:
    _check(len(indices) in (3, 4) and all(0 <= i < len(vertices) for i in indices))
    if len(indices) == 4:
        pts = [vertices[i] for i in indices]
        normals = [_normal(pts[i - 2], pts[i - 1], pts[i]) for i in range(4)]
        axis = max(range(3), key=lambda k: abs(normals[0][k]))
        _check(all(n[axis] * normals[0][axis] > 0 for n in normals), "仅支持凸四边形")
    for j in range(1, len(indices) - 1):
        ids = (indices[0], indices[j], indices[j + 1])
        block = material
        if not block and all(colors[i] is not None for i in ids):
            block = _closest(tuple(round(85 * sum(colors[i][c] for i in ids)) for c in range(3)))
        yield vertices[ids[0]], vertices[ids[1]], vertices[ids[2]], block


def _ply(data: bytes) -> Iterator[Face]:
    """ASCII PLY with XYZ, optional normals and optional uchar RGB."""
    rows = (row for row in _lines(data) if row[0] != "comment")
    _check(next(rows, []) == ["ply"] and next(rows, []) == ["format", "ascii", "1.0"])
    header = next(rows, [])
    _check(header[:2] == ["element", "vertex"])
    count = int(header[2])
    _check(3 <= count <= MAX_FACES * 3)
    names = []
    header = next(rows, [])
    while header[:1] == ["property"]:
        _check(len(header) == 3 and header[2] not in names and len(names) < 9)
        if header[2] in ("red", "green", "blue"):
            _check(header[1] in ("uchar", "uint8"))
        else:
            _check(
                header[2] in ("x", "y", "z", "nx", "ny", "nz")
                and header[1] in ("float", "double", "float32", "float64")
            )
        names.append(header[2])
        header = next(rows, [])
    _check(header[:2] == ["element", "face"])
    faces = int(header[2])
    _check(1 <= faces <= MAX_FACES)
    row = next(rows, [])
    _check(
        len(row) == 5
        and row[:2] == ["property", "list"]
        and row[4] in ("vertex_indices", "vertex_index")
    )
    _check(next(rows, []) == ["end_header"])
    vertices, colors = [], []
    for _ in range(count):
        values = dict(zip(names, next(rows, []), strict=True))
        vertices.append(_point([values[k] for k in ("x", "y", "z")]))
        rgb = None
        if {"red", "green", "blue"}.intersection(values):
            rgb = tuple(int(values[k]) / 255 for k in ("red", "green", "blue"))
            _check(all(0 <= v <= 1 for v in rgb))
        colors.append(rgb)
    for _ in range(faces):
        fields = next(rows, [])
        _check(len(fields) in (4, 5) and int(fields[0]) == len(fields) - 1)
        yield from _facets(vertices, colors, list(map(int, fields[1:])))
    _check(next(rows, None) is None)


def _obj(data: bytes) -> Iterator[Face]:
    vertices = []
    colors = []
    material = None
    for kind, *args in _lines(data):
        if kind == "v":
            _check(len(vertices) < MAX_FACES * 3 and len(args) in (3, 6))
            vertices.append(_point(args[:3]))
            rgb = _point(args[3:]) if len(args) > 3 else None
            if rgb is not None:
                _check(all(0 <= v <= 1 for v in rgb))
            colors.append(rgb)
        elif kind == "usemtl":
            _check(len(args) == 1 and args[0] in PALETTE, "材质名需是建筑调色板的方块名")
            material = args[0]
        elif kind == "f":
            _check(3 <= len(args) <= 4, "OBJ 仅支持三角面与凸四边面")
            indices = []
            for value in args:
                raw = int(value.partition("/")[0])
                idx = raw - 1 if raw > 0 else len(vertices) + raw
                _check(0 <= idx < len(vertices))
                indices.append(idx)
            yield from _facets(vertices, colors, indices, material)
        elif kind not in {"o", "g", "s", "vt", "vn"}:
            raise ValueError("拒绝外部材质、脚本或未知 OBJ 指令")


def _stl(data: bytes) -> Iterator[Face]:
    if len(data) >= 84:
        (count,) = struct.unpack_from("<I", data, 80)
        if len(data) == 84 + count * 50:
            _check(count <= MAX_FACES)
            for row in struct.iter_unpack("<12fH", data[84:]):
                _check(row[-1] == 0, "不支持 STL 附加属性")
                values = _numbers(row[:-1], 12)
                yield values[3:6], values[6:9], values[9:12], None
            return
    rows = _lines(data)
    _check(next(rows, [])[:1] == ["solid"])
    for header in rows:
        if header[0] == "endsolid":
            _check(next(rows, None) is None)
            return
        _check(header[:2] == ["facet", "normal"] and next(rows, None) == ["outer", "loop"])
        _point(header[2:])
        triangle = []
        for _ in range(3):
            line = next(rows, [])
            _check(line[:1] == ["vertex"])
            triangle.append(_point(line[1:]))
        _check(next(rows, None) == ["endloop"] and next(rows, None) == ["endfacet"])
        yield triangle[0], triangle[1], triangle[2], None
    raise ValueError("STL 结构不完整")


def _matrix(node: dict) -> Matrix:
    """glTF column-major matrix or T * R * S, returned as rows."""
    if "matrix" in node:
        _check(not {"rotation", "translation", "scale"}.intersection(node))
        m = _numbers(node["matrix"], 16)
        _check(m[3::4] == (0, 0, 0, 1))
        return tuple(m[i::4] for i in range(4))
    tx, ty, tz = _numbers(node.get("translation", [0, 0, 0]), 3)
    sx, sy, sz = _numbers(node.get("scale", [1, 1, 1]), 3)
    x, y, z, w = _numbers(node.get("rotation", [0, 0, 0, 1]), 4)
    _check(abs(x * x + y * y + z * z + w * w - 1) < 1e-5)
    return (
        ((1 - 2 * (y * y + z * z)) * sx, 2 * (x * y - z * w) * sy, 2 * (x * z + y * w) * sz, tx),
        (2 * (x * y + z * w) * sx, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z - x * w) * sz, ty),
        (2 * (x * z - y * w) * sx, 2 * (y * z + x * w) * sy, (1 - 2 * (x * x + y * y)) * sz, tz),
        (0, 0, 0, 1),
    )


def _index(seq: list, i: int):
    _check(isinstance(seq, list) and type(i) is int and 0 <= i < len(seq))
    return seq[i]


def _uint(i: int) -> int:
    _check(type(i) is int and 0 <= i <= MAX_BYTES)
    return i


def _accessor(
    doc: dict, data: memoryview, index: int, field: str
) -> tuple[int, Callable[[int], tuple]]:
    acc = _index(doc["accessors"], index)
    view = _index(doc["bufferViews"], acc["bufferView"])
    _check(_uint(view["buffer"]) == 0 and "sparse" not in acc)
    count = _uint(acc["count"])
    _check(0 < count <= MAX_FACES * 3)
    component = _uint(acc["componentType"])
    normalized = acc.get("normalized", False)
    divisor = 1
    if field == "POSITION":
        _check(acc["type"] == "VEC3" and component == 5126 and normalized is False)
        item = struct.Struct("<3f")
    elif field == "COLOR_0":
        channels = {"VEC3": 3, "VEC4": 4}[acc["type"]]
        fmt, divisor = {5121: ("B", 255), 5123: ("H", 65535), 5126: ("f", 1)}[component]
        _check(normalized is (divisor != 1))
        item = struct.Struct("<" + str(channels) + fmt)
    else:
        _check(acc["type"] == "SCALAR" and normalized is False)
        item = struct.Struct({5121: "<B", 5123: "<H", 5125: "<I"}[component])
    stride = _uint(view.get("byteStride", item.size))
    align = {5121: 1, 5123: 2, 5125: 4, 5126: 4}[component]
    start = _uint(view.get("byteOffset", 0))
    length = _uint(view["byteLength"])
    offset = _uint(acc.get("byteOffset", 0))
    _check(item.size <= stride <= 252 and stride % align == 0)
    _check(start % align == offset % align == 0 and start + length <= len(data))
    _check(offset + (count - 1) * stride + item.size <= length)

    def read(i: int) -> tuple:
        _check(0 <= i < count)
        value = item.unpack_from(data, start + offset + stride * i)
        return value if divisor == 1 else tuple(v / divisor for v in value)

    return count, read


def _display(c: float) -> int:
    # glTF stores linear-light factors. The palette stores display (sRGB) bytes.
    return round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))


def _opaque(values: tuple | list) -> Point:
    _check(len(values) in (3, 4) and all(type(v) in (float, int) and 0 <= v <= 1 for v in values))
    _check(len(values) == 3 or values[3] == 1, "不支持半透明材质")
    return tuple(values[:3])


def _glb_faces(doc: dict, data: memoryview, primitive: dict, matrix: Matrix) -> Iterator[Face]:
    _check(primitive.get("mode", 4) == 4 and "targets" not in primitive)
    attrs = primitive["attributes"]
    count, vertices = _accessor(doc, data, attrs["POSITION"], "POSITION")
    colors = None
    if "COLOR_0" in attrs:
        n, colors = _accessor(doc, data, attrs["COLOR_0"], "COLOR_0")
        _check(n == count)
    indices = None
    if "indices" in primitive:
        count, indices = _accessor(doc, data, primitive["indices"], "indices")
    _check(count % 3 == 0)

    def point(i: int) -> Point:
        xyz = _numbers(vertices(i), 3)
        result = tuple(a * xyz[0] + b * xyz[1] + c * xyz[2] + d for a, b, c, d in matrix[:3])
        return _numbers(result, 3)

    block = None
    factor = (1, 1, 1)
    if "material" in primitive:
        material = _index(doc["materials"], primitive["material"])
        pbr = material.get("pbrMetallicRoughness", {})
        _check("baseColorTexture" not in pbr)
        factor = _opaque(_numbers(pbr.get("baseColorFactor", [1, 1, 1, 1]), 4))
        block = _closest(tuple(map(_display, factor)))
    for i in range(0, count, 3):
        ids = [indices(j)[0] if indices else j for j in (i, i + 1, i + 2)]
        if colors:
            samples = [_opaque(colors(j)) for j in ids]
            block = _closest(
                tuple(_display(factor[k] * sum(c[k] for c in samples) / 3) for k in range(3))
            )
        yield point(ids[0]), point(ids[1]), point(ids[2]), block


def _json_object(items: list[tuple]) -> dict:
    obj = dict(items)
    _check(
        len(obj) == len(items) and not {"uri", "extensions", "extras"}.intersection(obj),
        "拒绝外部引用、扩展、附加数据或重复键",
    )
    return obj


def _gltf(raw: bytes) -> Iterator[Face]:
    prefix = b'"data:application/octet-stream;base64,'
    before, sep, rest = raw.partition(prefix)
    payload, quote, after = rest.partition(b'"')
    _check(sep and quote and len(before) + len(after) <= 1 << 20, "只读取内嵌的二进制缓冲区")
    binary = base64.b64decode(payload, validate=True)
    # Keep the original string, so only buffers[0].uri can name the encoded content.
    uri = (prefix[1:] + payload).decode("ascii")
    found = False

    def parse(items: list[tuple]) -> dict:
        nonlocal found
        if any(key == "uri" for key, _ in items):
            _check(not found and len(items) == 2 and {k for k, _ in items} == {"byteLength", "uri"})
            found = True
            return dict(items)
        return _json_object(items)

    doc = json.loads(raw.decode(), object_pairs_hook=parse)
    buffer = doc["buffers"][0]
    _check(found and buffer["uri"] == uri and _uint(buffer["byteLength"]) == len(binary))
    yield from _scene(doc, memoryview(binary))


def _glb(raw: bytes) -> Iterator[Face]:
    magic, version, length, meta, tag = struct.unpack_from("<4sIII4s", raw)
    _check(magic == b"glTF" and version == 2 and length == len(raw) and tag == b"JSON")
    _check(meta % 4 == 0 and 0 < meta <= 1 << 20)
    size, tag = struct.unpack_from("<I4s", raw, 20 + meta)
    _check(tag == b"BIN\0" and size % 4 == 0 and size + 28 + meta == length)
    doc = json.loads(raw[20 : 20 + meta].decode(), object_pairs_hook=_json_object)
    n = _uint(doc["buffers"][0]["byteLength"])
    _check(n <= size <= n + 3)
    yield from _scene(doc, memoryview(raw)[28 + meta : 28 + meta + n])


def _scene(doc: dict, data: memoryview) -> Iterator[Face]:
    _check(doc["asset"]["version"] == "2.0" and len(doc["buffers"]) == 1)
    _check(
        not any(
            doc.get(key)
            for key in (
                "images",
                "textures",
                "animations",
                "skins",
                "extensionsRequired",
                "extensionsUsed",
            )
        ),
        "仅支持无外链、无纹理的静态 glTF 2.0",
    )
    roots = _index(doc["scenes"], doc.get("scene", 0))["nodes"]
    nodes = doc["nodes"]
    _check(
        isinstance(nodes, list)
        and isinstance(roots, list)
        and len(nodes) <= 4096
        and len(roots) <= len(nodes)
    )
    seen = set()
    stack = [(i, _matrix({})) for i in roots]
    while stack:
        index, parent = stack.pop()
        node = _index(nodes, index)
        _check(index not in seen and "skin" not in node and "weights" not in node)
        seen.add(index)
        local = _matrix(node)
        matrix = tuple(
            _numbers(tuple(sum(row[k] * col[k] for k in range(4)) for col in zip(*local)), 4)
            for row in parent
        )
        if "mesh" in node:
            for primitive in _index(doc["meshes"], node["mesh"])["primitives"]:
                yield from _glb_faces(doc, data, primitive, matrix)
        children = node.get("children", [])
        _check(isinstance(children, list) and len(children) + len(stack) + len(seen) <= len(nodes))
        for child in children:
            stack.append((child, matrix))


def _normal(a: Point, b: Point, c: Point) -> Point:
    x, y, z = (b[i] - a[i] for i in range(3))
    u, v, w = (c[i] - a[i] for i in range(3))
    return y * w - z * v, z * u - x * w, x * v - y * u


def _clip(poly: list[Point], axis: int, edge: float, sign: int) -> list[Point]:
    """Clip a triangle or its remainder against one voxel side plane."""
    if not poly:
        return []
    out = []
    a = poly[-1]
    inside = (a[axis] - edge) * sign >= 0
    for b in poly:
        keep = (b[axis] - edge) * sign >= 0
        if keep != inside:
            t = (edge - a[axis]) / (b[axis] - a[axis])
            out.append(tuple(a[i] + t * (b[i] - a[i]) for i in range(3)))
        if keep:
            out.append(b)
        a, inside = b, keep
    return out


def _slab(poly: list[Point], axis: int, centre: int) -> list[Point]:
    return _clip(_clip(poly, axis, centre - 0.5, 1), axis, centre + 0.5, -1)


def _span(poly: list[Point], axis: int) -> range:
    lo = min(p[axis] for p in poly)
    hi = max(p[axis] for p in poly)
    return range(math.ceil(lo - 0.5), math.floor(hi + 0.5) + 1)


def _shell(faces: list[Face], origin: Point, scale: float) -> dict[Cell, str]:
    """Rasterize on each triangle's dominant plane and keep every intersected voxel."""
    blocks = {}
    budget = MAX_PROJECTIONS
    for a, b, c, material in faces:
        normal = _normal(a, b, c)
        k = max(range(3), key=lambda i: abs(normal[i]))
        i, j = (k + 1) % 3, (k + 2) % 3
        triangle = [tuple((p[t] - origin[t]) * scale for t in range(3)) for p in (a, b, c)]
        block = material or ("stone_bricks" if k == 1 else "smooth_sandstone")
        for x in _span(triangle, i):
            strip = _slab(triangle, i, x)
            if not strip:
                continue
            columns = _span(strip, j)
            budget -= len(columns) + 1
            _check(budget >= 0, "网格细节超出计算预算，请缩小或简化模型")
            for y in columns:
                region = _slab(strip, j, y)
                if region:
                    for z in _span(region, k):
                        pos = [0, 0, 0]
                        pos[i], pos[j], pos[k] = x, y, z
                        blocks[tuple(pos)] = block
                        _check(len(blocks) <= MAX_CELLS, "模型超过 250000 格")
    return blocks


def _fill(blocks: dict[Cell, str], size: Cell) -> None:
    """Flood the exterior through a one-cell halo. Fill enclosed cavities only."""
    w, h, d = (v + 2 for v in size)
    _check(w * h * d <= 1_000_000, "实心计算范围过大，请缩小比例或选择表面")
    space = bytearray(w * h * d)

    def index(x: int, y: int, z: int) -> int:
        return (y * d + z) * w + x

    for x, y, z in blocks:
        space[index(x + 1, y + 1, z + 1)] = 1
    space[0] = 1
    stack = [(0, 0, 0)]
    while stack:
        x, y, z = stack.pop()
        for rx, ry, rz in (
            (x + 1, y, z),
            (x - 1, y, z),
            (x, y + 1, z),
            (x, y - 1, z),
            (x, y, z + 1),
            (x, y, z - 1),
        ):
            if 0 <= rx < w and 0 <= ry < h and 0 <= rz < d and not space[p := index(rx, ry, rz)]:
                space[p] = 1
                stack.append((rx, ry, rz))
    _check(space.count(0) + len(blocks) <= MAX_CELLS, "实心模型超过 250000 格")
    for y in range(1, h - 1):
        for z in range(1, d - 1):
            for x in range(1, w - 1):
                if not space[index(x, y, z)]:
                    blocks[x - 1, y - 1, z - 1] = "stone"


def voxelize(
    data: bytes, name: str, height: int, *, solid: bool = False, up: str | None = None
) -> Blueprint:
    """Scale to a target Y span in blocks. No paths are opened, including material files."""
    _check(isinstance(data, bytes) and 0 < len(data) <= MAX_BYTES, "三维模型需小于等于 8 MiB")
    _check(type(height) is int and 2 <= height <= 512 and type(solid) is bool)
    _check(isinstance(name, str) and 0 < len(name) <= 512)
    kind = name.rpartition(".")[2].lower()
    parser = {"obj": _obj, "stl": _stl, "glb": _glb, "gltf": _gltf, "ply": _ply}.get(kind)
    _check(parser is not None, "请选择 OBJ、STL、PLY、GLTF 或 GLB")
    if up is None:
        up = "Z" if kind == "stl" else "Y"
    _check(up in ("Z", "Y"), "向上轴应为 Y 或 Z")
    faces = []
    try:
        for n, (a, b, c, material) in enumerate(parser(data)):
            _check(n < MAX_FACES, "模型超过 60000 个三角面")
            if not any(_normal(a, b, c)):
                continue
            if up == "Z":
                a, b, c = ((x, z, -y) for x, y, z in (a, b, c))
            faces.append((a, b, c, material))
    except (
        IndexError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
        struct.error,
        UnicodeError,
        json.JSONDecodeError,
    ) as exc:
        raise ValueError("模型结构损坏或不兼容") from exc
    _check(bool(faces), "模型没有有效三角面")
    lower = tuple(min(p[i] for f in faces for p in f[:3]) for i in range(3))
    upper = tuple(max(p[i] for f in faces for p in f[:3]) for i in range(3))
    _check(upper[1] - lower[1] >= 1e-10, "模型无有效高度，请检查向上轴")
    scale = (height - 1) / (upper[1] - lower[1])
    size = tuple(math.floor((upper[i] - lower[i]) * scale + 0.5) + 1 for i in range(3))
    check_size(size)
    if solid:
        edges = Counter()
        for a, b, c, _ in faces:
            for p, q in ((a, b), (b, c), (c, a)):
                edges[min(p, q), max(p, q)] += 1
        _check(all(n == 2 for n in edges.values()), "实心模式要求网格封闭且无非流形边")
    blocks = _shell(faces, lower, scale)
    if solid:
        _fill(blocks, size)
    method = f"网格体素化 · {kind.upper()} · {up} 轴向上 · {'实心' if solid else '表面'}"
    return Blueprint(name, method, blocks, size)


def surface_cells(points: list[list[int]]) -> set[Cell]:
    """Rasterize a local triangle or a bilinear patch with corners in perimeter order.

    Each bilinear patch is split along local diagonals. For twist vector T, the largest
    departure from linear interpolation on a subquad is |T|/(4*n*n). Subdivide until
    the deviation is at most one quarter of a voxel. Shared edges use the same endpoints.
    """
    _check(
        len(points) in (3, 4)
        and all(len(p) == 3 and all(type(t) is int and 0 <= t < 512 for t in p) for p in points),
        "面片控制点无效",
    )
    a, b, c, *tail = map(tuple, points)
    _check(any(_normal(a, b, c)), "面片前三点共线")
    if not tail:
        return set(_shell([(a, b, c, None)], (0, 0, 0), 1))
    d = tail[0]
    twist = tuple(x - y + z - w for x, y, z, w in zip(a, b, c, d, strict=True))
    n = max(1, math.ceil(math.sqrt(math.hypot(*twist))))

    def sample(i: int, j: int) -> Point:
        u, v = i / n, j / n
        return tuple(
            (1 - u) * (1 - v) * x + u * (1 - v) * y + u * v * z + (1 - u) * v * w
            for x, y, z, w in zip(a, b, c, d, strict=True)
        )

    # Require consistent winding on the dominant projection. A crossing control
    # polygon would fold the shell back through itself.
    corners = (a, b, c, d)
    normals = [_normal(corners[i - 2], corners[i - 1], corners[i]) for i in range(4)]
    axis = max(zip(*normals, strict=True), key=lambda values: sum(map(abs, values)))
    _check(
        all(t > 0 for t in axis) or all(t < 0 for t in axis),
        "曲面角点需要按主要投影的凸轮廓顺序排列",
    )
    faces = []
    for i in range(n):
        for j in range(n):
            q, r, s, t = sample(i, j), sample(i + 1, j), sample(i + 1, j + 1), sample(i, j + 1)
            faces.extend(((q, r, s, None), (q, s, t, None)))
    return set(_shell(faces, (0, 0, 0), 1))
