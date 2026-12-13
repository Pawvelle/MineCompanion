"""Host-owned artifact persistence and offscreen rendering for one design session."""

import hashlib
import math
import os
import stat
from pathlib import Path

from .blueprint import Blueprint
from .precision import detail
from .sdk import Drawing
from .site import Plan, Survey

MAX_SESSION_BYTES = 64 << 20


class Artifacts:
    """Only generated filenames. Never follow a link or overwrite an existing file."""

    def __init__(self, workspace: Path):
        root = Path(workspace)
        if not root.is_absolute() or root.is_symlink() or root.is_junction():
            raise ValueError("建筑工作区不可使用链接")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = root.resolve(strict=True)
        self.identity = self.root.stat()
        if self.root in {Path.home(), Path.cwd(), Path(self.root.anchor)}:
            raise ValueError("请使用本次任务独立的工作区")
        if os.name != "nt" and (
            self.identity.st_uid != os.getuid()
            or self.identity.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise ValueError("工作区必须归当前用户所有且仅允许本人修改")
        self.used = 0
        self._saved: dict[str, tuple[os.stat_result, str]] = {}

    def _open(self, filename: str, flags: int) -> int:
        if (
            filename != Path(filename).name
            or not filename.isascii()
            or not all(c.isalnum() or c in "-_." for c in filename)
            or filename.startswith(".")
        ):
            raise ValueError("产物名称非法")
        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        if os.open in os.supports_dir_fd:
            directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                if not os.path.samestat(self.identity, os.fstat(directory)):
                    raise ValueError("任务工作区已变更")
                return os.open(filename, flags, 0o600, dir_fd=directory)
            finally:
                os.close(directory)
        info = self.root.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or not os.path.samestat(self.identity, info)
            or self.root.is_junction()
            or (self.root / filename).is_symlink()
        ):
            raise ValueError("任务工作区已变更")
        return os.open(self.root / filename, flags | getattr(os, "O_BINARY", 0), 0o600)

    def save(self, filename: str, content: bytes) -> None:
        if not 0 < len(content) <= 5 << 20 or self.used + len(content) > MAX_SESSION_BYTES:
            raise ValueError("产物超出体积限制")
        fd = self._open(filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        self.used += len(content)
        with os.fdopen(fd, "wb") as out:
            out.write(content)
            out.flush()
            self._saved[filename] = os.fstat(fd), hashlib.sha256(content).hexdigest()

    def verified(self, filename: str) -> bytes:
        """Read only this session's own regular files, after checking identity and size."""
        if filename not in self._saved:
            raise ValueError("非当前任务产物")
        expected, checksum = self._saved[filename]
        fd = self._open(filename, os.O_RDONLY)
        with os.fdopen(fd, "rb") as src:
            current = os.fstat(fd)
            if (
                not os.path.samestat(current, expected)
                or not stat.S_ISREG(current.st_mode)
                or current.st_nlink != 1
                or current.st_size != expected.st_size
            ):
                raise ValueError("产物已被替换")
            data = src.read(expected.st_size + 1)
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError("产物校验失败")
        return data


def render(
    drawing: Drawing,
    previous: Blueprint | None,
    plan: Plan | None,
    *,
    view: str,
    focus: str,
    layer: int,
    survey: Survey | None = None,
) -> bytes:
    """Use the desktop's actual QImage renderer in a worker, without touching widgets."""
    from PySide6.QtCore import QBuffer, QIODevice

    from desktop.architect_view import Camera, Scene

    bp = drawing.blueprint
    if focus and view in ("site", "changes"):
        raise ValueError("场地与差异视图需要完整建筑")
    if view == "changes" and not previous:
        raise ValueError("没有可供对照的旧版本")
    if view == "site":
        if not plan:
            raise ValueError("请先查询本版本候选场地")
        bp = plan.preview()
    if focus:
        bp = detail(bp, {"assembly": {"components": drawing.assembly.components}}, focus)
    if layer >= bp.size[1]:
        raise ValueError("剖切高度超出当前可见尺寸")
    yaw, pitch = {
        "front": (0, 0),
        "side": (math.pi / 2, 0),
        "back": (math.pi, 0),
        "top": (0, math.pi / 2),
        "section": (0.36, 0.22),
    }.get(view, (0.56, 0.39))
    camera = Camera(
        yaw=yaw,
        pitch=pitch,
        cut=view == "section",
        layer=layer,
        terrain=view == "site",
        changes=view == "changes",
        relief=True,
    )
    frame = Scene(bp, plan, previous, survey=survey).render(864, 648, camera)
    data = QBuffer()
    if not data.open(QIODevice.OpenModeFlag.WriteOnly) or not frame.save(data, "PNG"):
        raise ValueError("预览编码失败")
    output = bytes(data.data())
    if not 0 < len(output) <= 2 << 20:
        raise ValueError("预览超过限制")
    return output
