"""Local companion appearance. The game never receives an arbitrary file path."""

import base64
import json
import struct
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QSaveFile
from PySide6.QtGui import QImage

from companion.paths import resource_root

from .i18n import language
from .profiles import home_config_dir

ASSETS = resource_root() / "brand/skins"
LIMIT = 512 * 1024


def _invalid() -> str:
    return language(
        "请选择完整的 64 × 64 Minecraft PNG 皮肤。",
        "Choose a valid 64 × 64 Minecraft skin in PNG format.",
    )


@dataclass(frozen=True)
class Part:
    base: tuple[int, int]
    outer: tuple[int, int]
    width: int
    height: int
    depth: int
    x: float
    y: int

    def faces(self, outer: bool = False) -> dict[str, tuple[int, int, int, int]]:
        u, v = self.outer if outer else self.base
        w, h, d = self.width, self.height, self.depth
        return {
            "top": (u + d, v, w, d),
            "bottom": (u + d + w, v, w, d),
            "right": (u, v + d, d, h),
            "front": (u + d, v + d, w, h),
            "left": (u + d + w, v + d, d, h),
            "back": (u + 2 * d + w, v + d, w, h),
        }


def parts(model: str) -> dict[str, Part]:
    if model not in ("classic", "slim"):
        raise ValueError(
            language("请先选择 Classic 或 Slim 模型。", "Choose Classic or Slim first.")
        )
    arm = 3 if model == "slim" else 4
    return {
        "right_leg": Part((0, 16), (0, 32), 4, 12, 4, -2, 20),
        "left_leg": Part((16, 48), (0, 48), 4, 12, 4, 2, 20),
        "right_arm": Part((40, 16), (40, 32), arm, 12, 4, -4 - arm / 2, 8),
        "left_arm": Part((32, 48), (48, 48), arm, 12, 4, 4 + arm / 2, 8),
        "body": Part((16, 16), (16, 32), 8, 12, 4, 0, 8),
        "head": Part((0, 0), (32, 0), 8, 8, 8, 0, 0),
    }


def _read(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(_invalid())
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(
            language(
                "皮肤文件过大，请导出为不超过 512 KB 的 PNG。",
                "Skin file too large. Export a PNG up to 512 KB.",
            )
        )
    return data


def decode(data: bytes, model: str) -> QImage:
    # Validate dimensions before allocating pixels. Strip metadata (including compressed
    # profiles and text) before Qt decodes the image and before saving the local copy.
    if len(data) > LIMIT or not data.startswith(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 64, 64)
    ):
        raise ValueError(_invalid())
    clean = bytearray(data[:8])
    pos = 8
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + length + 12
        if end > len(data) or zlib.crc32(data[pos + 4 : end - 4]) != int.from_bytes(
            data[end - 4 : end], "big"
        ):
            raise ValueError(_invalid())
        if kind in (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"):
            clean.extend(data[pos:end])
        elif kind == b"acTL" or kind[0] < 97:
            raise ValueError(_invalid())
        pos = end
        if kind == b"IEND" and length == 0 and pos == len(data):
            break
    else:
        raise ValueError(_invalid())
    image = QImage.fromData(bytes(clean), "PNG").convertToFormat(QImage.Format.Format_RGBA8888)
    if image.isNull():
        raise ValueError(_invalid())
    for part in parts(model).values():
        for x, y, width, height in part.faces().values():
            if not any(
                image.pixelColor(i, j).alpha() >= 128
                for i in range(x, x + width)
                for j in range(y, y + height)
            ):
                raise ValueError(
                    language(
                        "皮肤缺少基础层，请检查贴图和手臂模型。",
                        "Incomplete base layer. Check the skin texture and arm model.",
                    )
                )
    return image


def _write(name: str, data: dict) -> None:
    root = home_config_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = QSaveFile(str(root / name))
    blob = json.dumps(data, separators=(",", ":")).encode()
    if not target.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(target.errorString())
    if target.write(blob) != len(blob) or not target.commit():
        raise OSError(target.errorString())


@dataclass(frozen=True)
class Skin:
    model: str = "slim"
    png: bytes | None = None

    def image(self) -> QImage:
        parts(self.model)
        data = self.png
        if data is None:
            data = _read(ASSETS / f"companion_{self.model}.png", LIMIT)
        return decode(data, self.model)

    @classmethod
    def custom(cls, path: Path, model: str) -> "Skin":
        image = decode(_read(path, LIMIT), model)
        buffer = QBuffer()
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
            raise ValueError(_invalid())
        return cls(model, bytes(buffer.data()))

    def save(self) -> None:
        self.image()
        data = {"model": self.model}
        if self.png is not None:
            data["png"] = base64.b64encode(self.png).decode("ascii")
        _write("companion-skin.json", data)

    @classmethod
    def load(cls) -> "Skin":
        path = home_config_dir() / "companion-skin.json"
        if not path.exists():
            return cls()
        try:
            data = json.loads(_read(path, 32768))
            model = data["model"]
            blob = base64.b64decode(data["png"], validate=True) if "png" in data else None
            skin = cls(model, blob)
            skin.image()
            return skin
        except (OSError, TypeError, KeyError, ValueError, RecursionError) as exc:
            raise ValueError(
                language(
                    "已保存的外观不可用，请重新导入或恢复默认。",
                    "Saved skin unavailable. Import it again or restore the default.",
                )
            ) from exc


@contextmanager
def skin_session(session: str, world: str, port: int) -> Iterator[bool]:
    """Bind the local override to a specific integrated world, without API credentials."""
    path = home_config_dir() / "skin-session.json"
    try:
        _write(path.name, {"session": session, "world": world, "port": port})
    except OSError:
        yield False
        return
    try:
        yield True
    finally:
        try:
            if json.loads(_read(path, 1024)).get("session") == session:
                path.unlink()
        except (AttributeError, OSError, ValueError, RecursionError):
            pass
