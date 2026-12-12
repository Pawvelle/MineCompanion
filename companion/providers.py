"""Unified model adapters and connection verification for MineCompanion v3."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import httpx
from pydantic import ValidationError

from .models import CompatibleModel, ModelClient, ModelError
from .schemas import Decision

if TYPE_CHECKING:
    from .config import ModelSettings, Settings

ProviderKind = Literal[
    "local",
    "openai",
    "anthropic",
    "gemini",
    "deepseek",
    "openai_compatible",
]
CognitiveMode = Literal["lightweight", "advanced"]


@dataclass(frozen=True)
class ProviderPreset:
    kind: ProviderKind
    label: str
    default_base_url: str
    default_model: str
    api_key_env: str
    requires_api_key: bool
    default_cognitive_mode: CognitiveMode


PROVIDER_PRESETS: dict[ProviderKind, ProviderPreset] = {
    "local": ProviderPreset(
        kind="local",
        label="本地 llama.cpp",
        default_base_url="http://127.0.0.1:8080/v1",
        default_model="minecompanion-local",
        api_key_env="MINECOMPANION_API_KEY",
        requires_api_key=False,
        default_cognitive_mode="lightweight",
    ),
    "openai": ProviderPreset(
        kind="openai",
        label="OpenAI",
        default_base_url="https://api.openai.com/v1",
        default_model="gpt-4.1-mini",
        api_key_env="OPENAI_API_KEY",
        requires_api_key=True,
        default_cognitive_mode="advanced",
    ),
    "anthropic": ProviderPreset(
        kind="anthropic",
        label="Anthropic Claude",
        default_base_url="https://api.anthropic.com",
        default_model="claude-3-7-sonnet-latest",
        api_key_env="ANTHROPIC_API_KEY",
        requires_api_key=True,
        default_cognitive_mode="advanced",
    ),
    "gemini": ProviderPreset(
        kind="gemini",
        label="Google Gemini",
        default_base_url="https://generativelanguage.googleapis.com",
        default_model="gemini-2.5-flash",
        api_key_env="GEMINI_API_KEY",
        requires_api_key=True,
        default_cognitive_mode="advanced",
    ),
    "deepseek": ProviderPreset(
        kind="deepseek",
        label="DeepSeek",
        default_base_url="https://api.deepseek.com/v1",
        default_model="deepseek-chat",
        api_key_env="DEEPSEEK_API_KEY",
        requires_api_key=True,
        default_cognitive_mode="advanced",
    ),
    "openai_compatible": ProviderPreset(
        kind="openai_compatible",
        label="OpenAI 兼容接口",
        default_base_url="",
        default_model="",
        api_key_env="MINECOMPANION_API_KEY",
        requires_api_key=True,
        default_cognitive_mode="advanced",
    ),
}

PROVIDER_KEY_ENV_VARS: tuple[str, ...] = (
    "MINECOMPANION_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "DEEPSEEK_API_KEY",
)


def normalize_provider(provider: str) -> ProviderKind:
    if provider == "api":
        return "openai_compatible"
    if provider in PROVIDER_PRESETS:
        return provider  # type: ignore[return-value]
    raise ValueError(f"不支持的模型供应商：{provider}")


def resolve_provider_api_key(provider: str, settings: ModelSettings) -> str:
    kind = normalize_provider(provider)
    preset = PROVIDER_PRESETS[kind]
    return (
        os.environ.get(settings.api_key_env)
        or (settings.api_key.get_secret_value() if settings.api_key else "")
        or os.environ.get(preset.api_key_env)
        or ""
    )


def _decision_schema(tools: Sequence[str]) -> dict[str, Any]:
    schema = Decision.model_json_schema()
    if tools:
        schema["properties"]["tool"]["anyOf"][0]["enum"] = list(tools)
    return schema


def _strip_json_fences(content: str) -> str:
    text = content.strip()
    if text.startswith("```") and text.endswith("```"):
        lines = text.split("\n", 1)
        if len(lines) == 2:
            return lines[1].rsplit("```", 1)[0].strip()
    return text


def _validated_http_url(raw_url: str, *, allow_empty_message: str) -> httpx.URL:
    if not raw_url:
        raise ValueError(allow_empty_message)
    try:
        url = httpx.URL(raw_url)
    except httpx.InvalidURL:
        raise ValueError("model.base_url 不是有效的 API 地址") from None
    if url.scheme not in {"https", "http"} or not url.host or url.userinfo:
        raise ValueError("model.base_url 必须是 HTTP(S) API 地址")
    return url


class OpenAIChatAdapter(CompatibleModel):
    """Adapter for OpenAI, DeepSeek, local llama.cpp, and OpenAI-compatible servers."""


class AnthropicAdapter:
    """Adapter for Anthropic Messages API (/v1/messages) with tool-use JSON extraction."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        model: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 512,
        timeout: float = 60,
    ) -> None:
        self.http = http
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.schema_mode = True
        self.last_usage: dict[str, int] = {}
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0

    async def decide(
        self, messages: Sequence[Mapping[str, str]], *, tools: Sequence[str] = ()
    ) -> Decision:
        try:
            async with asyncio.timeout(self.timeout):
                return await self._decide(messages, tools)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ModelError("Anthropic 模型响应超时") from exc
        except httpx.RequestError as exc:
            raise ModelError("Anthropic 模型服务连接失败") from exc

    async def _decide(
        self, messages: Sequence[Mapping[str, str]], tools: Sequence[str]
    ) -> Decision:
        schema = _decision_schema(tools)
        system_parts: list[str] = []
        chat_messages: list[dict[str, str]] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = str(msg.get("content", ""))
            if role == "system":
                system_parts.append(content)
            else:
                mapped_role = "assistant" if role == "assistant" else "user"
                if chat_messages and chat_messages[-1]["role"] == mapped_role:
                    chat_messages[-1]["content"] += "\n" + content
                else:
                    chat_messages.append({"role": mapped_role, "content": content})
        if not chat_messages:
            chat_messages = [{"role": "user", "content": "请根据上下文决策。"}]

        constraint = (
            f"请严格按照工具参数或此 JSON Schema 返回决策：{json.dumps(schema, ensure_ascii=False)}"
        )
        system_prompt = "\n".join([*system_parts, constraint]) if system_parts else constraint
        payload: dict[str, Any] = {
            "model": self.model,
            "system": system_prompt,
            "messages": chat_messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "tools": [
                {
                    "name": "emit_decision",
                    "description": "输出 MineCompanion 的下一步决策 JSON",
                    "input_schema": schema,
                }
            ],
            "tool_choice": {"type": "tool", "name": "emit_decision"},
        }
        for attempt in range(3):
            response = await self.http.post("v1/messages", json=payload, timeout=self.timeout)
            if response.status_code in {400, 422} and "tools" in payload:
                self.schema_mode = False
                payload.pop("tools", None)
                payload.pop("tool_choice", None)
                continue
            if response.status_code in {429, 502, 503, 504} and attempt < 2:
                await asyncio.sleep(0.25 * (attempt + 1))
                continue
            if response.is_error:
                raise ModelError(f"Anthropic 模型返回 HTTP {response.status_code}")
            try:
                body = response.json()
                usage = body.get("usage")
                if isinstance(usage, dict):
                    prompt_tok = int(usage.get("input_tokens", 0) or 0)
                    comp_tok = int(usage.get("output_tokens", 0) or 0)
                    self.last_usage = {
                        "prompt_tokens": prompt_tok,
                        "completion_tokens": comp_tok,
                        "total_tokens": prompt_tok + comp_tok,
                    }
                    self.total_prompt_tokens += prompt_tok
                    self.total_completion_tokens += comp_tok
                for block in body.get("content", []):
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        return Decision.model_validate(block.get("input", {}))
                text_parts = [
                    str(block.get("text", ""))
                    for block in body.get("content", [])
                    if isinstance(block, dict) and block.get("type") == "text"
                ]
                raw = _strip_json_fences("\n".join(text_parts))
                return Decision.model_validate_json(raw)
            except (
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                ValueError,
                ValidationError,
            ) as exc:
                if attempt == 2:
                    raise ModelError("Anthropic 模型未返回有效的决策 JSON") from exc
        raise ModelError("Anthropic 模型服务未完成决策")


class GeminiAdapter:
    """Adapter for Google Gemini generateContent REST API using header key authentication."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        model: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 512,
        timeout: float = 60,
    ) -> None:
        self.http = http
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.schema_mode = True
        self.last_usage: dict[str, int] = {}
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0

    async def decide(
        self, messages: Sequence[Mapping[str, str]], *, tools: Sequence[str] = ()
    ) -> Decision:
        try:
            async with asyncio.timeout(self.timeout):
                return await self._decide(messages, tools)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ModelError("Gemini 模型响应超时") from exc
        except httpx.RequestError as exc:
            raise ModelError("Gemini 模型服务连接失败") from exc

    async def _decide(
        self, messages: Sequence[Mapping[str, str]], tools: Sequence[str]
    ) -> Decision:
        schema = _decision_schema(tools)
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role", "user")
            text = str(msg.get("content", ""))
            if role == "system":
                system_parts.append(text)
            else:
                mapped_role = "model" if role == "assistant" else "user"
                contents.append({"role": mapped_role, "parts": [{"text": text}]})
        if not contents:
            contents = [{"role": "user", "parts": [{"text": "请根据上下文输出决策 JSON。"}]}]

        constraint = f"只输出符合此 JSON Schema 的 JSON：{json.dumps(schema, ensure_ascii=False)}"
        sys_text = "\n".join([*system_parts, constraint]) if system_parts else constraint
        model_id = self.model.removeprefix("models/")
        endpoint = f"v1beta/models/{model_id}:generateContent"
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": sys_text}]},
            "contents": contents,
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_tokens,
                "responseMimeType": "application/json",
            },
        }
        for attempt in range(3):
            response = await self.http.post(endpoint, json=payload, timeout=self.timeout)
            if response.status_code in {400, 422} and "responseMimeType" in payload.get(
                "generationConfig", {}
            ):
                self.schema_mode = False
                payload["generationConfig"].pop("responseMimeType", None)
                continue
            if response.status_code in {429, 502, 503, 504} and attempt < 2:
                await asyncio.sleep(0.25 * (attempt + 1))
                continue
            if response.is_error:
                raise ModelError(f"Gemini 模型返回 HTTP {response.status_code}")
            try:
                body = response.json()
                usage = body.get("usageMetadata")
                if isinstance(usage, dict):
                    prompt_tok = int(usage.get("promptTokenCount", 0) or 0)
                    comp_tok = int(usage.get("candidatesTokenCount", 0) or 0)
                    total_tok = int(usage.get("totalTokenCount", prompt_tok + comp_tok) or 0)
                    self.last_usage = {
                        "prompt_tokens": prompt_tok,
                        "completion_tokens": comp_tok,
                        "total_tokens": total_tok,
                    }
                    self.total_prompt_tokens += prompt_tok
                    self.total_completion_tokens += comp_tok
                parts = body["candidates"][0]["content"]["parts"]
                text = "\n".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
                return Decision.model_validate_json(_strip_json_fences(text))
            except (
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                ValueError,
                ValidationError,
            ) as exc:
                if attempt == 2:
                    raise ModelError("Gemini 模型未返回有效的决策 JSON") from exc
        raise ModelError("Gemini 模型服务未完成决策")


@dataclass(frozen=True)
class ConnectionCheckResult:
    ok: bool
    provider: ProviderKind
    model: str
    latency_ms: int
    supports_json_schema: bool
    message: str


@asynccontextmanager
async def async_online_model(
    config: Settings,
    *,
    api_key_override: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[ModelClient]:
    kind = normalize_provider(config.provider)
    preset = PROVIDER_PRESETS[kind]
    settings = config.model
    raw_base_url = settings.base_url or preset.default_base_url
    model_name = settings.model or preset.default_model
    key = (
        api_key_override
        if api_key_override is not None
        else resolve_provider_api_key(kind, settings)
    )
    if not (raw_base_url and model_name and (key or not preset.requires_api_key)):
        raise ValueError("在线模式需要 model.base_url、model.model 和 API Key")
    url = _validated_http_url(raw_base_url, allow_empty_message="在线模式需要有效的 model.base_url")
    base_url = str(url).rstrip("/") + "/"
    inf = settings.model_dump(include={"temperature", "max_tokens", "timeout"})

    if kind == "anthropic":
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(
            base_url=base_url, headers=headers, transport=transport
        ) as http:
            yield AnthropicAdapter(http, model_name, **inf)
        return

    if kind == "gemini":
        # Pass Gemini key in header rather than URL query params to avoid secret leakage.
        headers = {"x-goog-api-key": key, "content-type": "application/json"}
        async with httpx.AsyncClient(
            base_url=base_url, headers=headers, transport=transport
        ) as http:
            yield GeminiAdapter(http, model_name, **inf)
        return

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    async with httpx.AsyncClient(base_url=base_url, headers=headers, transport=transport) as http:
        yield OpenAIChatAdapter(http, model_name, **inf)


async def check_model_connection(
    config: Settings,
    *,
    api_key_override: str | None = None,
    timeout: float = 15.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ConnectionCheckResult:
    """Verify configured model availability and structured JSON response support."""
    kind = normalize_provider(config.provider)
    preset = PROVIDER_PRESETS[kind]
    model_name = config.model.model or preset.default_model
    started = time.monotonic()

    if kind == "local":
        from .config import ROOT
        from .processes import runtime_path

        model_file = (ROOT / config.model.model_path).resolve()
        if not model_file.is_file():
            return ConnectionCheckResult(
                ok=False,
                provider=kind,
                model=model_file.name,
                latency_ms=int((time.monotonic() - started) * 1000),
                supports_json_schema=True,
                message=f"本地模型文件不存在：{model_file}",
            )
        try:
            server = runtime_path(config.model)
        except ValueError as exc:
            return ConnectionCheckResult(
                ok=False,
                provider=kind,
                model=model_file.name,
                latency_ms=int((time.monotonic() - started) * 1000),
                supports_json_schema=True,
                message=str(exc),
            )
        base_url = config.model.base_url
        if base_url:
            try:
                async with httpx.AsyncClient(timeout=timeout, trust_env=False) as http:
                    resp = await http.get(base_url.rstrip("/") + "/health")
                    if resp.is_success:
                        return ConnectionCheckResult(
                            ok=True,
                            provider=kind,
                            model=model_file.name,
                            latency_ms=int((time.monotonic() - started) * 1000),
                            supports_json_schema=True,
                            message=f"本地模型与服务已就绪：{model_file.name}",
                        )
            except httpx.RequestError:
                pass
        return ConnectionCheckResult(
            ok=True,
            provider=kind,
            model=model_file.name,
            latency_ms=int((time.monotonic() - started) * 1000),
            supports_json_schema=True,
            message=f"本地模型文件与 llama-server 就绪（{server.name}，启动时自动加载）。",
        )

    probe_config = config.model_copy(
        update={
            "model": config.model.model_copy(
                update={"max_tokens": min(64, config.model.max_tokens), "timeout": timeout}
            )
        }
    )
    try:
        async with async_online_model(
            probe_config, api_key_override=api_key_override, transport=transport
        ) as client:
            decision = await client.decide(
                [
                    {
                        "role": "system",
                        "content": "输出有效 JSON 决策：tool=null, arguments={}, reply='ok'",
                    },
                    {"role": "user", "content": "连接测试"},
                ],
                tools=(),
            )
            elapsed = int((time.monotonic() - started) * 1000)
            schema_ok = bool(getattr(client, "schema_mode", True))
            preview = decision.reply[:30] or "ok"
            return ConnectionCheckResult(
                ok=True,
                provider=kind,
                model=model_name,
                latency_ms=elapsed,
                supports_json_schema=schema_ok,
                message=f"连接成功（{model_name}，耗时 {elapsed}ms，回复：{preview}）。",
            )
    except (ValueError, ModelError) as exc:
        elapsed = int((time.monotonic() - started) * 1000)
        return ConnectionCheckResult(
            ok=False,
            provider=kind,
            model=model_name,
            latency_ms=elapsed,
            supports_json_schema=False,
            message=str(exc),
        )
