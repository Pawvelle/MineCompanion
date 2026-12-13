"""Emulated layout checks. Actual platform smoke tests run separately."""

import json
import sys

import pytest

from companion import paths
from companion.config import ModelSettings
from companion.processes import child_env, runtime_path
from desktop import profiles


def test_user_paths(tmp_path):
    home = tmp_path / "用户 Name"
    mac = paths.user_paths("darwin", home, {})
    assert mac.models == home / "Library/Application Support/MineCompanion/models"
    assert mac.logs == home / "Library/Logs/MineCompanion"
    assert mac.shared == home / ".minecompanion"
    win = paths.user_paths("win32", home, {"LOCALAPPDATA": str(home / "Local")})
    assert win.models == home / "Local/MineCompanion/models"
    assert win.config == home / "AppData/Roaming/MineCompanion"
    assert win.minecraft == home / "AppData/Roaming/.minecraft"
    assert win.shared == mac.shared


def test_moved_bundle_no_path_fallback(tmp_path, monkeypatch):
    base = tmp_path / "安装 2/Contents/Frameworks"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(base), raising=False)
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "user"))
    monkeypatch.setenv("NODE_OPTIONS", "--inspect")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.chdir(tmp_path)
    assert paths.model_path("models/demo.gguf") == tmp_path / "user/models/demo.gguf"
    assert paths.node_path() is None
    with pytest.raises(ValueError, match="内置"):
        runtime_path(ModelSettings(model_path="x"))
    server = paths.engine_path()
    server.parent.mkdir(parents=True)
    server.touch(mode=0o755)
    assert runtime_path(ModelSettings(model_path="x")) == server
    assert not {"OPENAI_API_KEY", "NODE_OPTIONS"} & child_env("").keys()
    assert paths.user_paths().models != paths.resource_root() / "models"


def test_profile_upgrade_retains_original(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(profiles, "user_paths", lambda: paths.user_paths("darwin", tmp_path, {}))
    old = tmp_path / ".minecompanion/launcher-config.json"
    old.parent.mkdir()
    original = b'{"bot_username":"Example", "api_key":"dummy"}'
    old.write_bytes(original)
    profile = profiles.load_profile()
    assert profile.bot_username == "Example"
    current = profiles.save_profile(profile)
    data = json.loads(current.read_bytes())
    assert data["schema_version"] == 2 and "api_key" not in data
    assert old.read_bytes() == original
    assert current != old
