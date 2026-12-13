"""Persistent non-secret launcher profile management and Settings builder."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from companion.config import Settings, load_settings
from companion.paths import frozen, user_paths
from companion.persona import STYLE_INSTRUCTIONS, PersonaConfig
from companion.providers import (
    PROVIDER_PRESETS,
    CognitiveMode,
    normalize_provider,
    validate_base_url,
)


def home_config_dir() -> Path:
    return user_paths().shared


def profile_path() -> Path:
    return (user_paths().config if frozen() else home_config_dir()) / "launcher-config.json"


@dataclass
class LauncherProfile:
    provider: str = "local"
    model: str = "minecompanion-local"
    base_url: str = "http://127.0.0.1:8080/v1"
    cognitive_mode: CognitiveMode = "lightweight"
    gguf_path: str = "models/Qwen3.5-4B-Q4_K_M.gguf"
    llama_server_path: str = ""
    model_directory: str = ""
    manual: bool = False
    mc_host: str = "127.0.0.1"
    mc_port: int = 25565
    mc_version: str = "26.1"
    auth: Literal["microsoft", "offline"] = "offline"
    owner_username: str = ""
    bot_username: str = "MineCompanion"
    persona_preset: str = "companion"
    persona_style: str = ""
    auto_follow: bool = True
    native_chat: bool = False
    max_steps: int = 28
    eat_threshold: float = 12.0
    client_port: int = 0


def load_profile(path: Path | None = None) -> LauncherProfile:
    target = path or profile_path()
    if path is None and frozen() and not target.exists():
        # Read the v1 profile in place, keeping it as a rollback copy on first save.
        target = home_config_dir() / "launcher-config.json"
    if not target.is_file():
        return LauncherProfile()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return LauncherProfile()
    if not isinstance(raw, dict):
        return LauncherProfile()
    defaults = asdict(LauncherProfile())
    filtered = {
        key: value
        for key, value in raw.items()
        if key in defaults and type(value) is type(defaults[key])
    }
    if not 0 <= filtered.get("client_port", 0) <= 65535:
        filtered.pop("client_port")
    if not 1 <= filtered.get("mc_port", 25565) <= 65535:
        filtered.pop("mc_port")
    if not 1 <= filtered.get("max_steps", 28) <= 30:
        filtered.pop("max_steps")
    if not 1 <= filtered.get("eat_threshold", 12.0) <= 19:
        filtered.pop("eat_threshold")
    for name in ("gguf_path", "llama_server_path", "model_directory"):
        value = filtered.get(name, "")
        try:
            if "\x00" in value:
                raise ValueError("Invalid path")
            Path(value).expanduser()
        except (OSError, ValueError, RuntimeError):
            filtered.pop(name, None)
    if "provider" in filtered:
        try:
            filtered["provider"] = normalize_provider(str(filtered["provider"]))
        except ValueError:
            filtered["provider"] = "local"
    if frozen() and raw.get("schema_version") != 2:
        # An auto-detected v1 path points into the developer checkout.
        filtered.pop("llama_server_path", None)
    return LauncherProfile(**{**defaults, **filtered})


def save_profile(profile: LauncherProfile, path: Path | None = None) -> Path:
    if profile.base_url:
        validate_base_url(profile.base_url, allow_empty_message="请填写模型地址")
    target = path or profile_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(target.parent, 0o700)
    except OSError:
        pass
    data = asdict(profile)
    data["schema_version"] = 2
    # Guard defensively so no secret key field can ever slip into launcher-config.json.
    for forbidden in ("api_key", "token", "secret", "password"):
        data.pop(forbidden, None)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as handle:
        tmp = Path(handle.name)
        json.dump(data, handle, ensure_ascii=False, indent=2)
    try:
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


def build_settings(
    profile: LauncherProfile,
    *,
    api_key_value: str | None = None,
    edition: str = "desktop",
) -> Settings:
    kind = normalize_provider(profile.provider)
    preset = PROVIDER_PRESETS[kind]
    model_cfg: dict = {
        "model_path": profile.gguf_path or "models/Qwen3.5-4B-Q4_K_M.gguf",
        "base_url": profile.base_url or preset.default_base_url or None,
        "model": profile.model or preset.default_model or None,
        "api_key_env": preset.api_key_env,
    }
    if profile.llama_server_path:
        model_cfg["llama_server"] = profile.llama_server_path
    if api_key_value:
        model_cfg["api_key"] = api_key_value

    preset_name = (
        profile.persona_preset if profile.persona_preset in STYLE_INSTRUCTIONS else "companion"
    )
    persona = PersonaConfig(
        name=profile.bot_username or "MineCompanion",
        style=preset_name,
        owner_title=profile.persona_style or "",
    )
    overrides = {
        "provider": kind,
        "game": {
            "host": profile.mc_host or "127.0.0.1",
            "port": profile.mc_port,
            "version": profile.mc_version or "26.1",
            "auth": profile.auth,
            "owner_username": profile.owner_username,
            "bot_username": profile.bot_username or "MineCompanion",
        },
        "model": model_cfg,
        "agent": {
            "max_steps": max(1, min(30, int(profile.max_steps))),
            "native_chat": bool(profile.native_chat),
            "auto_follow": bool(profile.auto_follow),
            "cognitive_mode": profile.cognitive_mode,
            "eat_threshold": max(1.0, min(19.0, float(profile.eat_threshold))),
            "persona": persona.model_dump(),
        },
    }
    return load_settings(edition, None, overrides)
