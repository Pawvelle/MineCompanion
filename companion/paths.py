"""Read-only application files, writable per-user storage and the Java v1 rendezvous."""

import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    if not frozen():
        return Path(__file__).resolve().parents[1]
    base = Path(sys._MEIPASS)
    return base.parent / "Resources" if sys.platform == "darwin" else base


def runtime_dir() -> Path:
    base = Path(sys._MEIPASS) if frozen() else resource_root()
    return base / "runtime"


def node_path() -> str | None:
    if not frozen():
        return shutil.which("node")
    path = runtime_dir() / ("node.exe" if os.name == "nt" else "node")
    return str(path) if path.is_file() and os.access(path, os.X_OK) else None


def engine_path() -> Path:
    return runtime_dir() / "llama" / ("llama-server.exe" if os.name == "nt" else "llama-server")


@dataclass(frozen=True)
class UserPaths:
    config: Path
    data: Path
    cache: Path
    logs: Path
    shared: Path
    prism: Path
    minecraft: Path

    @property
    def models(self) -> Path:
        return self.data / "models"


def user_paths(
    system: str | None = None,
    home: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> UserPaths:
    system = system or sys.platform
    home = home or Path.home()
    env = os.environ if env is None else env
    name = "MineCompanion"
    shared = home / ".minecompanion"
    if system == "darwin":
        support = home / "Library/Application Support"
        data = config = support / name
        cache = home / "Library/Caches" / name
        logs = home / "Library/Logs" / name
        prism, minecraft = support / "PrismLauncher", support / "minecraft"
    elif system == "win32":
        local = Path(env.get("LOCALAPPDATA") or home / "AppData/Local")
        roaming = Path(env.get("APPDATA") or home / "AppData/Roaming")
        data, config = local / name, roaming / name
        cache, logs = data / "Cache", data / "Logs"
        prism, minecraft = roaming / "PrismLauncher", roaming / ".minecraft"
    else:
        data = home / ".local/share" / name
        config = home / ".config" / name
        cache, logs = home / ".cache" / name, data / "logs"
        prism, minecraft = home / ".local/share/PrismLauncher", home / ".minecraft"
    # Match CredentialFile.java. Test runs can isolate all persistent state together.
    if override := env.get("MINECOMPANION_HOME"):
        shared = config = data = Path(override).expanduser().resolve()
        cache, logs = data / "cache", data / "logs"
    return UserPaths(config, data, cache, logs, shared, prism, minecraft)


def model_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    if frozen():
        if path.parts[:1] == ("models",) and len(path.parts) == 2 and path.name != "..":
            return user_paths().models / path.name
        raise ValueError("请选择模型文件的完整路径")
    source = resource_root() / path
    if path.parts[:1] == ("models",) and len(path.parts) == 2 and not source.exists():
        return user_paths().models / path.name
    return source


def state_dir() -> Path:
    return user_paths().data if frozen() else resource_root() / ".local"
