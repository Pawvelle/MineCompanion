"""Read launcher metadata and transactionally install into one confirmed game directory."""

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
from tempfile import NamedTemporaryFile, mkdtemp
from zipfile import BadZipFile, ZipFile

from companion.paths import frozen, resource_root, user_paths

from .i18n import is_english

INSTANCES = user_paths().prism / "instances"
TARGET = "MineCompanion-Fabric-26.1"
LIBS = resource_root() / "client-mod/build/libs"
MOD = "minecompanion_client"
API = "fabric-api"
API_VERSION = "0.145.1+26.1"
MIN_LOADER = (0, 18, 4)
INVALID = (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError)


@dataclass(frozen=True)
class Instance:
    root: Path
    game: Path
    mc: str
    loader: str


def _read(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 * 1024**2:
        raise ValueError("请选择启动器的游戏实例目录")
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError("实例配置格式错误")
    return data


def versions(instance: Path) -> tuple[str, str]:
    parts = {
        p["uid"]: p.get("version", "") for p in _read(instance / "mmc-pack.json")["components"]
    }
    return parts.get("net.minecraft", ""), parts.get("net.fabricmc.fabric-loader", "")


def _launcher_versions(root: Path) -> tuple[str, str]:
    # Only public version metadata. Never parse launcher_accounts or player profiles.
    choices = []
    for folder in islice((root / "versions").iterdir(), 256):
        if folder.is_symlink() or not folder.is_dir():
            continue
        try:
            version = _read(folder / f"{folder.name}.json")
            if version.get("inheritsFrom") != "26.1":
                continue
            for lib in version["libraries"]:
                if match := re.fullmatch(
                    r"net.fabricmc:fabric-loader:(\d+\.\d+\.\d+)", lib["name"]
                ):
                    choices.append(match[1])
        except INVALID:
            continue
    if not choices:
        raise ValueError("请先在此游戏目录配置 Minecraft 26.1 和 Fabric Loader")
    return "26.1", max(choices, key=version_key)


def _instance(root: Path) -> Instance:
    if root.name in ("minecraft", ".minecraft") and (root.parent / "mmc-pack.json").is_file():
        root = root.parent
    if root.resolve() != root or not root.is_dir():
        raise ValueError("请选择真实存在的游戏实例目录")
    if (root / "mmc-pack.json").is_file():
        mc, loader = versions(root)
        games = [root / name for name in ("minecraft", ".minecraft") if (root / name).is_dir()]
        if len(games) != 1:
            raise ValueError("无法确定游戏目录，请先运行一次游戏再退出")
        game = games[0]
    elif (root / "profile.json").is_file():
        # Modrinth App profile metadata.
        profile = _read(root / "profile.json")
        metadata = profile.get("metadata", profile)
        mc = metadata["game_version"]
        loader = metadata.get("loader_version") if metadata.get("loader") == "fabric" else ""
        if isinstance(loader, dict):
            loader = loader.get("id", "")
        game = root
    elif (root / "versions").is_dir():
        mc, loader = _launcher_versions(root)
        game = root
    else:
        raise ValueError("请选择 Prism、Modrinth 实例或带有 versions 的游戏目录")
    if game.resolve() != game or not isinstance(mc, str) or not isinstance(loader, str):
        raise ValueError("无法确认游戏目录和版本")
    return Instance(root, game, mc, loader)


def inventory() -> list[Instance]:
    """Read only launcher game metadata, with bounded scans and no writes."""
    paths = user_paths()
    roots = [
        INSTANCES,
        paths.prism.parent / "ModrinthApp/profiles",
        paths.prism.parent / "com.modrinth.theseus/profiles",
    ]
    candidates = [paths.minecraft]
    for directory in roots:
        try:
            candidates.extend(islice(directory.iterdir(), 128))
        except OSError:
            continue
    rows = []
    for candidate in candidates:
        try:
            rows.append(_instance(candidate))
        except INVALID:
            continue
    return sorted(rows, key=lambda item: (item.mc != "26.1", item.root.name.casefold()))


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _metadata(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("不支持链接或非普通 JAR")
    with ZipFile(path) as jar:
        if "fabric.mod.json" not in jar.namelist():
            return {}
        if jar.getinfo("fabric.mod.json").file_size > 1024**2:
            raise ValueError("Mod 元数据过大")
        info = json.loads(jar.read("fabric.mod.json"))
        if not isinstance(info, dict):
            raise ValueError("Mod 元数据无效")
        return info


def mod_version(path: Path) -> str:
    info = _metadata(path)
    if info.get("id") != MOD or info["depends"]["minecraft"] != "~26.1":
        raise ValueError("无法确认 MineCompanion Mod 身份或版本")
    if path.stat().st_size > 32 * 1024**2:
        raise ValueError("不支持的 JAR 文件")
    with ZipFile(path) as jar:
        if sum(entry.file_size for entry in jar.infolist()) > 64 * 1024**2:
            raise ValueError("JAR 解压大小超限")
        if (
            jar.testzip()
            or "com/minecompanion/client/mc/MineCompanionClientMod.class" not in jar.namelist()
        ):
            raise ValueError("Mod 不完整")
    version_key(info["version"])
    return info["version"]


def version_key(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("无法识别版本")
    return tuple(map(int, value.split(".")))


def _existing(mods: Path) -> dict[str, tuple[Path, str]]:
    if mods.resolve() != mods or (mods.exists() and not mods.is_dir()):
        raise ValueError("不安全的 mods 目录")
    if not mods.exists():
        return {}
    found = {}
    for index, path in enumerate(mods.iterdir()):
        if index >= 2048:
            raise ValueError("Mod 数量过多，无法安全校验")
        if path.suffix.lower() != ".jar":
            continue
        name = path.name.lower()
        expected = MOD if name.startswith("minecompanion-client-") else None
        if name.startswith("fabric-api-") and re.match(r"fabric-api-\d", name):
            expected = API
        try:
            info = _metadata(path)
        except BadZipFile:
            if expected:
                raise ValueError(f"无法确认损坏的 JAR 身份，请手动移出 {path.name}") from None
            continue
        identifier = info.get("id")
        if expected and identifier != expected:
            raise ValueError(f"无法确认 JAR 身份，已保留 {path.name}")
        if identifier not in (MOD, API):
            continue
        if identifier in found:
            raise ValueError(f"重复的 {identifier}，请保留一个版本再检查")
        if path.stat().st_size > 32 * 1024**2:
            raise ValueError(f"文件过大，无法安全更新 {path.name}")
        found[identifier] = path, info["version"]
    return found


@dataclass(frozen=True)
class Change:
    source: Path
    target: Path
    before: str
    after: str


@dataclass(frozen=True)
class Update(Change):
    label: str
    instance: Path
    api: Change | None

    @property
    def changes(self) -> tuple[Change, ...]:
        return tuple(c for c in (self, self.api) if c and c.before != c.after)


def _change(source: Path, mods: Path, existing: tuple[Path, str] | None) -> Change:
    target = existing[0] if existing else mods / source.name
    if not existing and (target.is_symlink() or target.exists()):
        raise ValueError(f"目标文件已存在 {target.name}")
    return Change(source, target, digest(target) if existing else "", digest(source))


def inspect_mod(instance: Path | None = None) -> Update:
    selected = _instance(instance or INSTANCES / TARGET)
    if selected.mc != "26.1" or not selected.loader or version_key(selected.loader) < MIN_LOADER:
        raise ValueError("需要 Minecraft 26.1 及 Fabric Loader ≥ 0.18.4")
    mods = selected.game / "mods"
    current = _existing(mods)
    jars = [
        p for p in LIBS.glob("minecompanion-client-*.jar") if not p.name.endswith("-sources.jar")
    ]
    if not 1 <= len(jars) <= 16:
        raise ValueError("未找到唯一可识别的客户端构建，请重新安装客户端")
    source = max(jars, key=lambda p: version_key(mod_version(p)))
    new = mod_version(source)
    old = current[MOD][1] if MOD in current else ""
    if MOD in current and version_key(old) > version_key(new):
        raise ValueError("已安装版本更高，跳过降级")
    mod = _change(source, mods, current.get(MOD))
    api = None
    bundled = LIBS / f"fabric-api-{API_VERSION}.jar"
    if frozen() or bundled.is_file():
        metadata = _metadata(bundled)
        if metadata.get("id") != API or metadata.get("version") != API_VERSION:
            raise ValueError("内置 Fabric API 不匹配，请重新安装客户端")
        if API in current:
            existing = current[API][1]
            if version_key(existing.split("+")[0]) > version_key(API_VERSION.split("+")[0]):
                raise ValueError("Fabric API 版本更高，请手动确认兼容性，已跳过降级")
        api = _change(bundled, mods, current.get(API))
        if frozen():
            inventory = _read(resource_root() / "sbom.json")["components"]
            for name, change in ((MOD, mod), (API, api)):
                matches = [item for item in inventory if item["name"] == name]
                expected = {"alg": "SHA-256", "content": change.after}
                if len(matches) != 1 or expected not in matches[0].get("hashes", []):
                    raise ValueError(f"内置 {name} 校验失败，请重新安装客户端")
    version = f"{old} → {new}" if old and old != new else new
    label = f"{selected.root.name} · Fabric {selected.loader} · Mod {version}"
    label += f" · Fabric API {API_VERSION}" if api else " · 源码模式需另装 Fabric API"
    return Update(mod.source, mod.target, mod.before, mod.after, label, selected.root, api)


def _windows_processes() -> list[str]:
    """Read image names only, without process arguments, credentials or a console."""
    import ctypes
    from ctypes import wintypes as wt

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", wt.DWORD),
            ("usage", wt.DWORD),
            ("pid", wt.DWORD),
            ("heap", ctypes.c_size_t),
            ("module", wt.DWORD),
            ("threads", wt.DWORD),
            ("parent", wt.DWORD),
            ("priority", wt.LONG),
            ("flags", wt.DWORD),
            ("exe", wt.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel.CreateToolhelp32Snapshot
    snapshot.argtypes = [wt.DWORD, wt.DWORD]
    snapshot.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    first, advance = kernel.Process32FirstW, kernel.Process32NextW
    for call in (first, advance):
        call.argtypes = [wt.HANDLE, ctypes.POINTER(Entry)]
        call.restype = wt.BOOL
    handle = snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if handle == wt.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        row = Entry(size=ctypes.sizeof(Entry))
        if not first(handle, ctypes.byref(row)):
            raise ctypes.WinError(ctypes.get_last_error())
        names = [row.exe]
        while advance(handle, ctypes.byref(row)):
            names.append(row.exe)
        if ctypes.get_last_error() != 18:  # ERROR_NO_MORE_FILES
            raise ctypes.WinError(ctypes.get_last_error())
        return names
    finally:
        kernel.CloseHandle(handle)


def check_idle() -> None:
    if sys.platform == "win32":
        names = _windows_processes()
    else:
        # Never read arguments (they can contain account credentials).
        listing = subprocess.check_output(["/bin/ps", "-axo", "comm="], timeout=4, text=True)
        names = [line.strip() for line in listing.splitlines() if line.strip()]
    if not names or any(
        Path(name).name.lower().removesuffix(".exe") in {"java", "javaw", "minecraft"}
        for name in names
    ):
        raise ValueError("请完全退出 Minecraft 和其他 Java 程序后重试")


def _copy(source: Path, folder: Path, expected: str) -> Path:
    file = NamedTemporaryFile(dir=folder, suffix=".tmp", delete=False)
    path = Path(file.name)
    try:
        with file, source.open("rb") as src:
            shutil.copyfileobj(src, file)
            file.flush()
            os.fsync(file.fileno())
        if digest(path) != expected:
            raise ValueError("复制校验失败")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def install(plan: Update) -> Path | None:
    """Validate before writing, back up both JARs, then replace or restore as a unit."""
    check_idle()
    if plan != inspect_mod(plan.instance):
        raise ValueError("文件已变化，请重新检查")
    mods = plan.target.parent
    mods.mkdir(exist_ok=True)
    backups = {}
    staged = {}
    applied = []
    try:
        if any(c.before for c in plan.changes):
            folder = user_paths().data / "backups"
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            backup_dir = Path(mkdtemp(prefix="mods-", dir=folder))
        for change in plan.changes:
            if change.before:
                copy = _copy(change.target, backup_dir, change.before)
                backups[change] = copy.rename(backup_dir / change.target.name)
            staged[change] = _copy(change.source, mods, change.after)
        if plan != inspect_mod(plan.instance):
            raise ValueError("文件已变化，请重新检查")
        check_idle()
        for change, pending in staged.items():
            identity = pending.stat()
            if change.before:
                if change.target.is_symlink() or digest(change.target) != change.before:
                    raise ValueError("文件已变化，请重新检查")
                os.replace(pending, change.target)
            else:
                # Atomic create without overwriting an unrelated concurrent installation.
                os.link(pending, change.target)
            applied.append((change, identity))
            if digest(change.target) != change.after:
                raise ValueError("安装后校验失败")
        return next(iter(backups.values()), None)
    except Exception as exc:
        failed = []
        for change, identity in reversed(applied):
            try:
                # A launcher can edit a JAR in place without changing its file ID.
                if (
                    not os.path.samestat(identity, change.target.lstat())
                    or digest(change.target) != change.after
                ):
                    raise ValueError("文件已变化")
                if change.before:
                    restore = _copy(backups[change], mods, change.before)
                    try:
                        os.replace(restore, change.target)
                    finally:
                        restore.unlink(missing_ok=True)
                else:
                    change.target.unlink()
            except (OSError, ValueError):
                failed.append(str(backups.get(change, change.target)))
        if failed:
            raise ValueError(f"自动恢复失败，请检查 {'、'.join(failed)}") from exc
        raise
    finally:
        for pending in staged.values():
            pending.unlink(missing_ok=True)


def review(plan: Update | None = None, instance: Path | None = None) -> tuple[str, Update | None]:
    try:
        if plan:
            backup = install(plan)
            return "已安装并校验" + (f" · 备份在 {backup.parent}" if backup else ""), None
        if instance is None and not (INSTANCES / TARGET).is_dir():
            return "请选择下方实例，或手动选择游戏目录。", None
        current = inspect_mod(instance)
        if not current.changes:
            return current.label + " · 已校验", None
        return current.label + " · 请退出游戏再安装或修复", current
    except (*INVALID, BadZipFile, RuntimeError, subprocess.SubprocessError) as exc:
        return f"无法安装：{exc}", None


# Review text stays canonical for update comparisons. Translate only the text
# rendered by the launcher, leaving file names and the update plan untouched.
_MOD_MESSAGES = {
    "请选择启动器的游戏实例目录": "Choose the game instance folder in your launcher.",
    "实例配置格式错误": "Invalid instance configuration.",
    "请先在此游戏目录配置 Minecraft 26.1 和 Fabric Loader": (
        "Set up Minecraft 26.1 and Fabric Loader in this game folder first."
    ),
    "请选择真实存在的游戏实例目录": "Choose an existing game instance folder.",
    "无法确定游戏目录，请先运行一次游戏再退出": (
        "Game folder not found. Run the game once, then quit."
    ),
    "请选择 Prism、Modrinth 实例或带有 versions 的游戏目录": (
        "Select a Prism or Modrinth instance, or a game folder containing versions."
    ),
    "无法确认游戏目录和版本": "Couldn’t verify the game folder and version.",
    "不支持链接或非普通 JAR": "Choose a regular JAR file. Links are unsupported.",
    "Mod 元数据过大": "Mod metadata is too large.",
    "Mod 元数据无效": "Invalid mod metadata.",
    "无法确认 MineCompanion Mod 身份或版本": "Couldn’t verify the MineCompanion mod or version.",
    "不支持的 JAR 文件": "Unsupported JAR file.",
    "JAR 解压大小超限": "The unpacked JAR exceeds the size limit.",
    "Mod 不完整": "The mod is incomplete.",
    "无法识别版本": "Unrecognized version.",
    "不安全的 mods 目录": "The mods folder is unsafe.",
    "Mod 数量过多，无法安全校验": "Too many mods to verify safely.",
    "需要 Minecraft 26.1 及 Fabric Loader ≥ 0.18.4": (
        "Requires Minecraft 26.1 and Fabric Loader 0.18.4 or later."
    ),
    "未找到唯一可识别的客户端构建，请重新安装客户端": (
        "Couldn’t identify a client build. Reinstall MineCompanion."
    ),
    "已安装版本更高，跳过降级": "A newer version is installed. Downgrade skipped.",
    "内置 Fabric API 不匹配，请重新安装客户端": (
        "Incorrect bundled Fabric API. Reinstall MineCompanion."
    ),
    "Fabric API 版本更高，请手动确认兼容性，已跳过降级": (
        "Newer Fabric API installed. Downgrade skipped. Check compatibility manually."
    ),
    "请完全退出 Minecraft 和其他 Java 程序后重试": (
        "Quit Minecraft and all other Java apps before retrying."
    ),
    "复制校验失败": "Copy verification failed.",
    "文件已变化，请重新检查": "Files have changed. Check again.",
    "安装后校验失败": "Installation verification failed.",
    "文件已变化": "Files have changed.",
    "已安装并校验": "Installed and verified.",
    "请选择下方实例，或手动选择游戏目录。": "Select an instance below or choose a game folder.",
}


def mod_message(message: str) -> str:
    if not is_english():
        return message
    for prefix, title in (
        ("无法安装：", "Installation failed. "),
        ("检查失败：", "Check failed. "),
    ):
        if message.startswith(prefix):
            detail = message.removeprefix(prefix)
            for start, end, template in (
                (
                    "无法确认损坏的 JAR 身份，请手动移出 ",
                    "",
                    "Unidentified damaged JAR. Move {} out manually.",
                ),
                ("无法确认 JAR 身份，已保留 ", "", "Unidentified JAR. Kept {}."),
                (
                    "重复的 ",
                    "，请保留一个版本再检查",
                    "Duplicate {}. Keep one version and check again.",
                ),
                ("文件过大，无法安全更新 ", "", "File too large to update safely — {}"),
                ("目标文件已存在 ", "", "Target file already exists — {}"),
                (
                    "内置 ",
                    " 校验失败，请重新安装客户端",
                    "Bundled {} failed verification. Reinstall MineCompanion.",
                ),
                ("自动恢复失败，请检查 ", "", "Automatic recovery failed. Check {}."),
            ):
                if detail.startswith(start) and detail.endswith(end):
                    return title + template.format(detail.removeprefix(start).removesuffix(end))
            return title + _MOD_MESSAGES.get(detail, detail)
    if message.startswith("已安装并校验 · 备份在 "):
        return "Installed and verified. Backup in " + message.removeprefix("已安装并校验 · 备份在 ")
    for zh, en in (
        (" · 已校验", " · Verified"),
        (" · 请退出游戏再安装或修复", " · Quit the game before installing or repairing"),
    ):
        if message.endswith(zh):
            return _mod_label(message.removesuffix(zh)) + en
    return _mod_label(_MOD_MESSAGES.get(message, message))


def _mod_label(label: str) -> str:
    suffix = " · 源码模式需另装 Fabric API"
    if label.endswith(suffix):
        return label.removesuffix(suffix) + " · Install Fabric API separately for source builds"
    return label
