"""Read Prism metadata and update only the designated Fabric instance."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from companion.config import ROOT

from .profiles import home_config_dir

INSTANCES = Path.home() / "Library/Application Support/PrismLauncher/instances"
TARGET = "MineCompanion-Fabric-26.1"
LIBS = ROOT / "client-mod/build/libs"


def versions(instance: Path) -> tuple[str, str]:
    pack = json.loads((instance / "mmc-pack.json").read_text())
    parts = {p["uid"]: p.get("version", "") for p in pack["components"]}
    return parts.get("net.minecraft", ""), parts.get("net.fabricmc.fabric-loader", "")


def inventory() -> list[str]:
    """Read-only summary. Only TARGET may be updated."""
    rows = []
    for instance in islice(INSTANCES.glob("*"), 64):
        try:
            mc, loader = versions(instance)
            if mc:
                rows.append(f"{instance.name}  ·  {mc}  ·  {loader or '无 Fabric'}")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return sorted(rows)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def mod_version(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("不支持的 JAR 文件")
    with ZipFile(path) as jar:
        if sum(entry.file_size for entry in jar.infolist()) > 64 * 1024**2:
            raise ValueError("JAR 解压大小超限")
        info = json.loads(jar.read("fabric.mod.json"))
        if info["id"] != "minecompanion_client" or info["depends"]["minecraft"] != "~26.1":
            raise ValueError("无法确认 MineCompanion Mod 身份或版本")
        if (
            jar.testzip()
            or "com/minecompanion/client/mc/MineCompanionClientMod.class" not in jar.namelist()
        ):
            raise ValueError("Mod 不完整")
        version = info["version"]
        if not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise ValueError("无法识别 Mod 版本")
        return version


@dataclass(frozen=True)
class Update:
    label: str
    source: Path
    target: Path
    before: str
    after: str


def inspect_mod() -> Update:
    instance = INSTANCES / TARGET
    mods = instance / "minecraft/mods"
    if mods.resolve() != mods or not mods.is_dir():
        raise ValueError("未找到安全的 Prism 目标目录")
    mc, loader = versions(instance)
    if (
        mc != "26.1"
        or not re.fullmatch(r"\d+\.\d+\.\d+", loader)
        or version_key(loader) < (0, 18, 4)
    ):
        raise ValueError("需要 Minecraft 26.1 及 Fabric Loader ≥ 0.18.4")
    jars = [
        p for p in LIBS.glob("minecompanion-client-*.jar") if not p.name.endswith("-sources.jar")
    ]
    if not jars:
        raise ValueError("暂无构建产物，请先构建客户端")
    if len(jars) > 16:
        raise ValueError("构建产物过多，请保留最新版本")
    source = max(jars, key=lambda p: version_key(mod_version(p)))
    new = mod_version(source)
    existing = list(mods.glob("minecompanion-client-*.jar"))
    if len(existing) != 1 or existing[0].is_symlink():
        raise ValueError("需要唯一的现有 MineCompanion JAR，已暂停自动替换")
    target = existing[0]
    old = mod_version(target)
    if version_key(old) > version_key(new):
        raise ValueError("已安装版本更高，跳过降级")
    return Update(
        f"Minecraft {mc} · Fabric {loader} · Mod {old} → {new}",
        source,
        target,
        digest(target),
        digest(source),
    )


def version_key(value: str) -> tuple[int, ...]:
    return tuple(map(int, value.split(".")))


def check_idle() -> None:
    if sys.platform != "darwin":
        raise ValueError("当前自动更新仅支持 macOS")
    # Never read arguments (they can contain account credentials).
    listing = subprocess.check_output(["/bin/ps", "-axo", "comm="], timeout=4, text=True)
    if not listing.strip() or any(
        Path(line.strip()).name.lower() in {"java", "javaw", "minecraft"}
        for line in listing.splitlines()
    ):
        raise ValueError("请完全退出 Minecraft 和其他 Java 程序后重试")


def install(plan: Update) -> Path:
    check_idle()
    if plan != inspect_mod():
        raise ValueError("文件已变化，请重新检查")
    backups = home_config_dir() / "backups"
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=backups, prefix=plan.target.stem + "-", suffix=".jar", delete=False
    ) as file:
        backup = Path(file.name)
        with plan.target.open("rb") as src:
            shutil.copyfileobj(src, file)
        file.flush()
        os.fsync(file.fileno())
    if digest(backup) != plan.before:
        raise ValueError("备份校验失败，未更新")
    with NamedTemporaryFile(dir=plan.target.parent, suffix=".tmp", delete=False) as file:
        staged = Path(file.name)
    try:
        shutil.copyfile(plan.source, staged)
        if digest(staged) != plan.after or inspect_mod() != plan:
            raise ValueError("校验失败，未更新")
        check_idle()
        os.replace(staged, plan.target)
        if digest(plan.target) != plan.after:
            raise ValueError(f"更新后校验失败，请从备份恢复 {backup}")
        return backup
    finally:
        staged.unlink(missing_ok=True)


def review(plan: Update | None = None) -> tuple[str, Update | None]:
    try:
        if plan:
            return f"已更新并校验 · 备份在 {install(plan)}", None
        current = inspect_mod()
        if current.before == current.after:
            return current.label.split(" →")[0] + " · 已是最新", None
        return current.label + " · 请退出游戏再更新", current
    except (
        ValueError,
        OSError,
        BadZipFile,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        return f"无法更新：{exc}", None
