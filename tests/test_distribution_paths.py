"""Emulated layout checks. Actual platform smoke tests run separately."""

import json
import sys

import pytest

from companion import paths
from companion.config import ModelSettings, api_key
from companion.processes import child_env, runtime_path
from companion.providers import resolve_provider_api_key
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
    monkeypatch.setenv("LLAMA_ARG_HOST", "0.0.0.0")
    monkeypatch.setenv("GGML_BACKEND_PATH", "another-installation")
    monkeypatch.setenv("NODE_TLS_REJECT_UNAUTHORIZED", "0")
    monkeypatch.setenv("GITHUB_TOKEN", "dummy")
    monkeypatch.chdir(tmp_path)
    assert paths.model_path("models/demo.gguf") == tmp_path / "user/models/demo.gguf"
    assert paths.node_path() is None
    with pytest.raises(ValueError, match="内置"):
        runtime_path(ModelSettings(model_path="x"))
    server = paths.engine_path()
    server.parent.mkdir(parents=True)
    server.touch(mode=0o755)
    assert runtime_path(ModelSettings(model_path="x")) == server
    assert (
        not {"OPENAI_API_KEY", "NODE_OPTIONS", "LLAMA_ARG_HOST", "GGML_BACKEND_PATH"}
        & child_env("").keys()
    )
    assert paths.user_paths().models != paths.resource_root() / "models"
    assert not {"NODE_TLS_REJECT_UNAUTHORIZED", "GITHUB_TOKEN"} & child_env("").keys()


def test_frozen_credentials_never_inherited_from_shell(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "shell-fixture")
    settings = ModelSettings(model_path="x", api_key_env="OPENAI_API_KEY")
    assert resolve_provider_api_key("openai", settings) == api_key(settings) == "shell-fixture"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert resolve_provider_api_key("openai", settings) == api_key(settings) == ""
    explicit = ModelSettings(model_path="x", api_key_env="OPENAI_API_KEY", api_key="ui-fixture")
    assert resolve_provider_api_key("openai", explicit) == api_key(explicit) == "ui-fixture"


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


def test_macos_guest_cpu_options_only_for_bundled_server(monkeypatch):
    """Mock OS identity. Do not change native Metal selection or external commands."""
    from types import SimpleNamespace

    from companion import processes

    settings = ModelSettings(model_path="fixture")
    monkeypatch.setattr(processes, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(processes, "frozen", lambda: True)
    monkeypatch.setattr(processes, "_virtual_mac", lambda: False)
    assert processes.engine_options(settings) == []
    monkeypatch.setattr(processes, "_virtual_mac", lambda: True)
    assert processes.engine_options(settings) == [
        "--device",
        "none",
        "--gpu-layers",
        "0",
        "--no-op-offload",
        "--no-warmup",
    ]
    settings.llama_server = "/external/llama-server"
    assert processes.engine_options(settings) == []
    settings.llama_server = None
    monkeypatch.setattr(processes, "sys", SimpleNamespace(platform="win32"))
    assert processes.engine_options(settings) == []


async def test_local_probe_has_separate_cold_start_and_completion_budgets(tmp_path, monkeypatch):
    """Mock provider verifies that normal agent timeouts remain unchanged."""
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock

    from companion import processes, providers
    from companion.config import load_settings

    config = load_settings("desktop", None, {})
    model = tmp_path / "mock.gguf"
    model.touch()
    config.model.model_path = str(model)
    timeout = config.model.timeout
    observed = []

    @asynccontextmanager
    async def mock_provider(settings):
        observed.append(settings.timeout)
        yield AsyncMock()

    monkeypatch.setattr(processes, "local_provider", mock_provider)
    for budget in [providers.LOCAL_PROBE_TIMEOUT, 8]:
        result = await providers.check_model_connection(config, timeout=budget)
        assert result.ok and config.model.timeout == timeout
    assert observed == [120, 8]
    assert providers.LOCAL_PROBE_TIMEOUT > 120 + observed[0]
