"""Bounded local discovery. Never derive a network host from a beacon."""

import json
import os
import re
import shutil
import stat
import time
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from companion.config import ROOT
from companion.paths import engine_path, frozen, model_path, node_path, resource_root
from companion.windows import pid_alive

from .i18n import is_english
from .profiles import LauncherProfile, home_config_dir


@dataclass(frozen=True)
class World:
    message: str
    player: str = ""
    port: int = 0
    identity: str = ""
    reason: str = ""
    save_key: str = ""


# Keep World equality independent of display language. A locale change must never
# look like a new session to the connection or construction controller.
WORLD_MESSAGES = {
    "正在查找游戏…": "Looking for Minecraft…",
    "请进入单人世界": "Enter a single-player world.",
    "多人服务器请在设置中手动连接": "For multiplayer, enter connection details in Settings.",
    "无法确认玩家，请手动配置": "Couldn’t identify the player. Enter your details manually.",
    "自动连接仅支持 26.1": "Automatic discovery requires Minecraft 26.1.",
    "请按 Esc → 对局域网开放": "Press Esc and select Open to LAN.",
    "状态文件过多，请手动连接": "Too many status files. Use a manual connection.",
    "多个世界，请在设置中手动连接": "Multiple worlds detected. Connect manually in Settings.",
    "等待游戏 · 请确认已安装新版 Mod": "Waiting for Minecraft. Check your mod version.",
    "读取世界失败，请检查游戏连接设置。": "Can’t read the world. Check Game connection.",
}


def world_message(world: World) -> str:
    return WORLD_MESSAGES.get(world.message, world.message) if is_english() else world.message


def read_world(path: Path) -> World | None:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 2048:
            return None
        if os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
            return None
        if not -1 <= time.time() - info.st_mtime <= 6:
            return None
        data = json.loads(path.read_bytes())
        pid = data["pid"]
        if type(pid) is not int or pid <= 0 or path.name != f"world-{pid}.json":
            return None
        if os.name == "posix":
            os.kill(pid, 0)
        elif os.name == "nt" and not pid_alive(pid):
            return None
        if not data["world"]:
            return World("请进入单人世界", reason="menu")
        if data["integrated"] is not True:
            return World("多人服务器请在设置中手动连接", reason="manual")
        player = data["player"]
        if not re.fullmatch(r"[A-Za-z0-9_]{1,16}", player):
            return World("无法确认玩家，请手动配置", reason="manual")
        if data["minecraft"] != "26.1":
            return World("自动连接仅支持 26.1", player, reason="manual")
        if data["published"] is not True:
            # Architect also works before the owner opens the LAN for a companion.
            session = f"{pid}/{data['world']}" if isinstance(data["world"], str) else ""
            return World("请按 Esc → 对局域网开放", player, identity=session, reason="lan")
        port = data["port"]
        if type(port) is int and 1 <= port <= 65535 and isinstance(data["world"], str):
            key = data.get("saveKey")
            if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key):
                key = ""
            return World(
                f"26.1   ·   LAN {port}", player, port, f"{pid}/{data['world']}", save_key=key
            )
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        pass
    return None


def discover_world() -> World:
    try:
        files = list(islice(home_config_dir().glob("world-*.json"), 65))
        if len(files) > 64:
            return World("状态文件过多，请手动连接", reason="manual")
        worlds = [w for path in files if (w := read_world(path))]
    except OSError:
        worlds = []
    active = [w for w in worlds if w.player]
    if len(active) > 1:
        return World("多个世界，请在设置中手动连接", reason="manual")
    return next(iter(active or worlds), World("等待游戏 · 请确认已安装新版 Mod", reason="absent"))


def valid_file(value: str, executable: bool = False) -> bool:
    if frozen():
        try:
            path = engine_path() if executable and not value else model_path(value)
        except ValueError:
            return False
    else:
        path = ROOT / Path(value).expanduser()
        if not executable and not path.is_file() and ROOT == resource_root():
            path = model_path(value)
    return path.is_file() and os.access(path, os.X_OK if executable else os.R_OK)


def detect_local(profile: LauncherProfile) -> None:
    if frozen():
        # Empty engine field means bundled. Never persist an installation-specific path.
        return
    if not valid_file(profile.gguf_path):
        candidates = list(islice((ROOT / "models").glob("*.gguf"), 32))
        if len(candidates) == 1:
            profile.gguf_path = str(candidates[0])
    if not valid_file(profile.llama_server_path, True):
        runtime = ROOT / "runtime"
        name = "llama-server.exe" if os.name == "nt" else "llama-server"
        paths = [runtime / name]
        for version in islice(runtime.glob("b*"), 12):
            paths.extend(islice(version.glob(f"*/{name}"), 4))
        if installed := shutil.which(name):
            paths.append(Path(installed))
        profile.llama_server_path = next((str(p) for p in paths if valid_file(str(p), True)), "")


def check_bridge() -> str:
    if not node_path():
        return "缺少 Node.js 22"
    for name in ("mineflayer", "mineflayer-pathfinder"):
        if not (ROOT / "bridge/node_modules" / name / "package.json").is_file():
            return "缺少 Bridge 依赖，请检查 bridge/node_modules"
    return ""
