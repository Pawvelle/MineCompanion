"""Limited Java structure and Sponge v3 codecs. No entity, command or resource loading."""

import gzip
import io
import math
import struct
import zlib

from .blueprint import DATA_VERSION, MAX_CELLS, Blueprint, check_size, state

FILE_LIMIT = 24 << 20
RAW_LIMIT = 48 << 20


class Reader:
    def __init__(self, raw: bytes):
        if len(raw) > FILE_LIMIT:
            raise ValueError("蓝图文件超过 24 MiB")
        if raw[:1] in (b"\x1f", b"x"):
            stream = zlib.decompressobj(47)
            raw = stream.decompress(raw, RAW_LIMIT + 1)
            if len(raw) > RAW_LIMIT or stream.unused_data or not stream.eof:
                raise ValueError("压缩数据超限或损坏")
        self.file = io.BytesIO(raw)
        self.remaining = 2_000_000

    def take(self, n: int) -> bytes:
        if not 0 <= n <= RAW_LIMIT or len(data := self.file.read(n)) != n:
            raise ValueError("NBT 长度无效")
        return data

    def number(self, fmt: str) -> int:
        return struct.unpack(">" + fmt, self.take(struct.calcsize(">" + fmt)))[0]

    def string(self) -> str:
        return self.take(self.number("H")).decode("utf-8")

    def value(self, typ: int, depth: int = 0):
        self.remaining -= 1
        if depth > 16 or self.remaining < 0:
            raise ValueError("NBT 复杂度超限")
        if 1 <= typ <= 6:
            return self.number("bhiqfd"[typ - 1])
        if typ == 7:
            return self.take(self.number("i"))
        if typ == 8:
            return self.string()
        if typ == 10:
            out = {}
            while kind := self.number("B"):
                name = self.string()
                if name in out or len(out) > 4096:
                    raise ValueError("重复或过多 NBT 字段")
                out[name] = self.value(kind, depth + 1)
            return out
        if typ in (9, 11, 12):
            kind = self.number("B") if typ == 9 else (3 if typ == 11 else 4)
            n = self.number("i")
            if not 0 <= n <= MAX_CELLS:
                raise ValueError("NBT 列表长度越界")
            return [self.value(kind, depth + 1) for _ in range(n)]
        raise ValueError("非法 NBT 标签")


def _indices(data: bytes, count: int):
    pos = 0
    for _ in range(count):
        value = 0
        for shift in range(0, 35, 7):
            b = data[pos]
            pos += 1
            value |= (b & 127) << shift
            if b < 128:
                break
        else:
            raise ValueError("非法 VarInt")
        yield value
    if pos != len(data):
        raise ValueError("方块数量与尺寸不符")


def _decode(data: bytes, name: str) -> Blueprint:
    reader = Reader(data)
    if reader.number("B") != 10:
        raise ValueError("需要 Java NBT Compound")
    reader.string()
    doc = reader.value(10)
    if reader.file.read(1):
        raise ValueError("NBT 含尾随数据")
    root = doc.get("Schematic", doc)
    version = root["DataVersion"]
    if version not in (4440, DATA_VERSION) or root.get("entities") or root.get("Entities"):
        raise ValueError("仅支持无实体的 Java 1.21.8 与 26.1 结构")

    def translate(raw: str) -> str:
        if version == 4440 and raw.split("[")[0].removeprefix("minecraft:") == "chain":
            raw = raw.replace("chain", "iron_chain", 1)
        return state(raw)

    blocks = {}
    if "Version" in root:
        size = (w, h, d) = (root["Width"], root["Height"], root["Length"])
        check_size(size)
        group = root["Blocks"]
        if (
            root["Version"] != 3
            or group.get("BlockEntities")
            or not isinstance(group["Data"], bytes)
        ):
            raise ValueError("仅支持无方块实体的 Sponge v3")
        palette = {i: translate(s) for s, i in group["Palette"].items()}
        if len(palette) != len(group["Palette"]) or any(
            type(i) is not int or i < 0 for i in palette
        ):
            raise ValueError("调色板索引冲突")
        for n, i in enumerate(_indices(group["Data"], math.prod(size))):
            block = palette[i]
            if block != "structure_void":
                if len(blocks) >= MAX_CELLS:
                    raise ValueError("蓝图含过多显式格子")
                blocks[n % w, n // (w * d), n // w % d] = block
        method = "Sponge v3"
    else:
        size = tuple(root["size"])
        check_size(size)

        def item(entry: dict) -> str:
            props = entry.get("Properties", {})
            suffix = ",".join(f"{k}={v}" for k, v in props.items())
            return translate(entry["Name"] + ("[" + suffix + "]" if props else ""))

        names = [item(entry) for entry in root["palette"]]
        seen = set()
        for row in root["blocks"]:
            p = tuple(row["pos"])
            i = row["state"]
            if p in seen or "nbt" in row or type(i) is not int or not 0 <= i < len(names):
                raise ValueError("重复坐标、方块实体或索引错误")
            seen.add(p)
            if names[i] != "structure_void":
                blocks[p] = names[i]
        method = "Java NBT"
    return Blueprint(name, f"蓝图导入 · {method} / {version}", blocks, size)


def decode(data: bytes, name: str) -> Blueprint:
    try:
        return _decode(data, name)
    except (zlib.error, KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("无法解析此结构文件") from exc


def _string(value: str) -> bytes:
    data = value.encode()
    return struct.pack(">H", len(data)) + data


def _int(n: int) -> bytes:
    return struct.pack(">i", n)


def _tag(typ: int, key: str, value: bytes) -> bytes:
    return bytes([typ]) + _string(key) + value


def _triple(key: str, p: tuple) -> bytes:
    return _tag(9, key, struct.pack(">Biiii", 3, 3, *p))


def _palette_item(block: str) -> bytes:
    name, _, props = block.partition("[")
    result = _tag(8, "Name", _string("minecraft:" + name))
    if props:
        pairs = [p.split("=") for p in props[:-1].split(",")]
        result += _tag(10, "Properties", b"".join(_tag(8, k, _string(v)) for k, v in pairs) + b"\0")
    return result + b"\0"


def _varint(value: int) -> bytes:
    return bytes([value]) if value < 128 else bytes([128 + value % 128]) + _varint(value >> 7)


def encode(bp: Blueprint, sponge: bool = False) -> bytes:
    """Structure void carries omitted cells in the dense schematic, preserving explicit air."""
    palette = {b: i for i, b in enumerate(sorted(bp.materials))}
    doc = _tag(3, "DataVersion", _int(DATA_VERSION))
    if sponge:
        palette.setdefault("structure_void", len(palette))
        doc += _tag(3, "Version", _int(3))
        for k, v in zip(("Width", "Height", "Length"), bp.size, strict=True):
            doc += _tag(2, k, struct.pack(">h", v))
        entries = b"".join(_tag(3, "minecraft:" + s, _int(i)) for s, i in palette.items())
        table = {s: _varint(i) for s, i in palette.items()}
        raw = bytearray()
        w, h, d = bp.size
        for y in range(h):
            for z in range(d):
                for x in range(w):
                    raw += table[bp.blocks.get((x, y, z), "structure_void")]
        group = _tag(10, "Palette", entries + b"\0") + _tag(7, "Data", _int(len(raw)) + raw)
        doc += _tag(10, "Blocks", group + b"\0")
        doc = _tag(10, "Schematic", doc + b"\0")
    else:
        doc += _triple("size", bp.size)
        doc += _tag(
            9, "palette", b"\x0a" + _int(len(palette)) + b"".join(map(_palette_item, palette))
        )
        rows = bytearray(b"\x0a" + _int(len(bp.blocks)))
        for p, b in sorted(bp.blocks.items()):
            rows += _triple("pos", p) + _tag(3, "state", _int(palette[b])) + b"\0"
        doc += _tag(9, "blocks", rows) + _tag(9, "entities", b"\x0a" + _int(0))
    return gzip.compress(_tag(10, "", doc + b"\0"), mtime=0)
