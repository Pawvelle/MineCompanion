"""Shared edition settings and explicit provider selection."""

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, PrivateAttr, SecretStr, ValidationError, field_validator

from .paths import frozen, resource_root, user_paths
from .persona import PersonaConfig
from .schemas import StrictModel

ROOT = resource_root()


class GameSettings(StrictModel):
    host: str = "127.0.0.1"
    port: int | None = Field(default=None, ge=1, le=65535)
    version: str = "26.1"
    auth: Literal["microsoft", "offline"] = "microsoft"
    bot_username: str = "MineCompanion"
    owner_username: str = Field(default="", pattern=r"^(?:[A-Za-z0-9_]{1,16})?$")


class ModelSettings(StrictModel):
    temperature: float = Field(default=0.3, ge=0, le=2)
    max_tokens: int = Field(default=512, ge=1, le=4096)
    timeout: float = Field(default=60, gt=0)
    context_length: int = Field(default=4096, ge=512)
    model_path: str
    llama_server: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key_env: str = "MINECOMPANION_API_KEY"
    api_key: SecretStr | None = None

    @field_validator("api_key", mode="before")
    @classmethod
    def key(cls, value: str | None) -> SecretStr | None:
        return SecretStr(value) if value else None


class AgentSettings(StrictModel):
    max_steps: int = Field(default=28, ge=1, le=30)
    native_chat: bool = True
    auto_follow: bool = True
    cognitive_mode: Literal["lightweight", "advanced"] = "lightweight"
    context_max_chars: int = Field(default=5200, ge=1500, le=32000)
    eat_threshold: float = Field(default=12.0, ge=1.0, le=19.0)
    persona: PersonaConfig = Field(default_factory=PersonaConfig)


class Settings(StrictModel):
    # Local discovery only. Excluded from validation, serialization and public APIs.
    _save_key: str = PrivateAttr(default="")

    provider: Literal[
        "local",
        "api",
        "openai",
        "anthropic",
        "gemini",
        "deepseek",
        "openai_compatible",
    ]
    resources: Literal["bundled", "optional"]
    game: GameSettings
    model: ModelSettings
    memory_path: str
    agent: AgentSettings = Field(default_factory=AgentSettings)


def load_settings(edition: str, config: Path | None, override: dict) -> Settings:
    data: dict = {}
    if edition not in ("full", "lite", "desktop"):
        raise ValueError("无效配置")
    sources = [ROOT / "configs/default.yaml"]
    if edition != "desktop" and not frozen():
        sources.append(ROOT / f"configs/{edition}.yaml")
    if config:
        sources.append(config)
    for path in sources:
        try:
            source = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            raise ValueError(f"配置文件 YAML 格式无效：{path.name}") from None
        if not isinstance(source, dict):
            raise ValueError(f"配置文件必须包含 YAML 对象：{path.name}")
        merge(data, source)
    merge(data, override)
    if frozen():
        data["memory_path"] = str(user_paths().data / "memory.json")
    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        # Validation errors can otherwise include the full user-provided API key.
        details = ", ".join(
            ".".join(map(str, error["loc"])) for error in exc.errors(include_input=False)
        )
        raise ValueError(f"无效的配置项：{details}") from None


def merge(data: dict, source: dict) -> None:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(data.get(key), dict):
            merge(data[key], value)
        else:
            data[key] = value


def api_key(settings: ModelSettings) -> str:
    explicit = settings.api_key.get_secret_value() if settings.api_key else ""
    return explicit if frozen() else os.environ.get(settings.api_key_env) or explicit
