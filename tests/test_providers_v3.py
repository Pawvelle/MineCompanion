"""Unit tests for v3 multi-provider model adapters, connection probes, and natural dialogue."""

from __future__ import annotations

import json

import httpx
import pytest

from companion.config import load_settings
from companion.dialogue import readable, task_reply
from companion.mcdata import load_game_data
from companion.models import ModelError
from companion.planner import TaskPlan, TaskStep
from companion.processes import child_env, model_provider
from companion.providers import (
    PROVIDER_PRESETS,
    AnthropicAdapter,
    GeminiAdapter,
    async_online_model,
    check_model_connection,
    normalize_provider,
)
from companion.verifier import VerificationOutcome

MESSAGES = [{"role": "system", "content": "你是陪伴助手。"}, {"role": "user", "content": "你好"}]


def test_provider_presets_and_env_isolation(monkeypatch):
    assert set(PROVIDER_PRESETS) == {
        "local",
        "openai",
        "anthropic",
        "gemini",
        "deepseek",
        "openai_compatible",
    }
    assert normalize_provider("api") == "openai_compatible"
    assert PROVIDER_PRESETS["local"].default_cognitive_mode == "lightweight"
    assert PROVIDER_PRESETS["openai"].default_cognitive_mode == "advanced"

    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-openai")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-anthropic")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-secret-gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-secret-deepseek")
    cleaned = child_env("MINECOMPANION_API_KEY")
    for var in (
        "MINECOMPANION_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "DEEPSEEK_API_KEY",
    ):
        assert var not in cleaned


async def test_openai_and_deepseek_adapters_via_stub(monkeypatch):
    seen_paths: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append((str(request.url), request.headers.get("authorization", "")))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"tool": None, "arguments": {}, "reply": "嗨，我在附近散步。"}
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
            },
        )

    transport = httpx.MockTransport(handler)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-test-secret")
    cfg = load_settings(
        "full",
        None,
        {"provider": "deepseek", "model": {"model": "deepseek-chat"}},
    )
    async with async_online_model(cfg, transport=transport) as model:
        decision = await model.decide(MESSAGES, tools=("follow",))
        assert decision.reply == "嗨，我在附近散步。"
        assert model.total_prompt_tokens == 12
        assert model.total_completion_tokens == 8

    assert seen_paths[0][0] == "https://api.deepseek.com/v1/chat/completions"
    assert seen_paths[0][1] == "Bearer ds-test-secret"


async def test_anthropic_adapter_tool_use_and_text_fallback():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["x-api-key"] == "ant-secret"
        assert request.headers["anthropic-version"] == "2023-06-01"
        body = json.loads(request.content)
        assert "你是陪伴助手" in body["system"]
        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "toolu_1",
                            "name": "emit_decision",
                            "input": {
                                "tool": "scan_surroundings",
                                "arguments": {},
                                "reply": "",
                                "continue_task": True,
                            },
                        }
                    ],
                    "usage": {"input_tokens": 25, "output_tokens": 14},
                },
            )
        return httpx.Response(
            200,
            json={
                "content": [
                    {
                        "type": "text",
                        "text": '{"tool": null, "arguments": {}, "reply": "周围很安全。"}',
                    }
                ],
                "usage": {"input_tokens": 10, "output_tokens": 6},
            },
        )

    async with httpx.AsyncClient(
        base_url="https://api.anthropic.com/",
        headers={"x-api-key": "ant-secret", "anthropic-version": "2023-06-01"},
        transport=httpx.MockTransport(handler),
    ) as http:
        adapter = AnthropicAdapter(http, "claude-3-7-sonnet-latest")
        d1 = await adapter.decide(MESSAGES, tools=("scan_surroundings",))
        assert d1.tool == "scan_surroundings"
        assert d1.continue_task is True
        d2 = await adapter.decide(MESSAGES, tools=("scan_surroundings",))
        assert d2.reply == "周围很安全。"
        assert adapter.total_prompt_tokens == 35
        assert adapter.total_completion_tokens == 20
        assert adapter.last_usage == {
            "prompt_tokens": 10,
            "completion_tokens": 6,
            "total_tokens": 16,
        }


async def test_gemini_adapter_header_auth_and_no_secret_in_url():
    def handler(request: httpx.Request) -> httpx.Response:
        # API key MUST stay in headers, never query strings.
        assert "key=" not in str(request.url)
        assert request.headers["x-goog-api-key"] == "gem-secret"
        assert str(request.url).endswith("/v1beta/models/gemini-2.5-flash:generateContent")
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"tool": "explore_area", '
                                    '"arguments": {"category": "food"}, "reply": ""}'
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 19,
                    "candidatesTokenCount": 9,
                    "totalTokenCount": 31,
                },
            },
        )

    async with httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/",
        headers={"x-goog-api-key": "gem-secret"},
        transport=httpx.MockTransport(handler),
    ) as http:
        adapter = GeminiAdapter(http, "gemini-2.5-flash")
        decision = await adapter.decide(MESSAGES, tools=("explore_area",))
        assert decision.tool == "explore_area"
        assert decision.arguments == {"category": "food"}
        assert adapter.total_prompt_tokens == 19
        assert adapter.total_completion_tokens == 9
        assert adapter.last_usage["total_tokens"] == 31


@pytest.mark.parametrize(
    "adapter, name", [(AnthropicAdapter, "Anthropic"), (GeminiAdapter, "Gemini")]
)
@pytest.mark.parametrize(
    "failure, message",
    [(httpx.ReadTimeout, "响应超时"), (httpx.ConnectError, "服务连接失败")],
)
async def test_native_adapter_transport_errors(adapter, name, failure, message):
    def handler(request):
        raise failure("mock transport error", request=request)

    async with httpx.AsyncClient(
        base_url="https://example.invalid/", transport=httpx.MockTransport(handler)
    ) as http:
        with pytest.raises(ModelError, match=f"^{name} 模型{message}$"):
            await adapter(http, "demo").decide(MESSAGES)


async def test_check_model_connection_for_online_and_local(tmp_path):
    cfg = load_settings(
        "full",
        None,
        {
            "provider": "openai",
            "model": {"base_url": "https://api.openai.com/v1", "model": "gpt-4.1-mini"},
        },
    )

    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"tool": null, "arguments": {}, "reply": "ok"}'}}
                ]
            },
        )

    result = await check_model_connection(
        cfg, api_key_override="sk-test", transport=httpx.MockTransport(ok_handler)
    )
    assert result.ok is True
    assert result.provider == "openai"

    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid"})

    bad = await check_model_connection(
        cfg, api_key_override="sk-bad", transport=httpx.MockTransport(fail_handler)
    )
    assert bad.ok is False
    assert "401" in bad.message
    assert "sk-bad" not in bad.message

    missing_local = load_settings(
        "lite", None, {"provider": "local", "model": {"model_path": str(tmp_path / "none.gguf")}}
    )
    local_res = await check_model_connection(missing_local)
    assert local_res.ok is False
    assert "不存在" in local_res.message

    cfg.provider = "api"
    with pytest.raises(ValueError, match="API Key"):
        async with model_provider(cfg):
            pass


def test_dialogue_removes_canned_direction_request_and_translates_foods():
    data = load_game_data("26.1")
    plan = TaskPlan(
        goal="去附近找点吃的",
        player="Steve",
        owner=True,
        generation=0,
        termination="blocked",
        final_reply="动作参数无效",
        steps=[
            TaskStep(
                index=1,
                tool="explore_area",
                arguments={"category": "food"},
                status="failed",
                message="参数无效",
                verification=VerificationOutcome(
                    status="failed",
                    failure_kind="transient",
                    evidence="参数无效",
                    critique="",
                    recoverable=True,
                    inventory_delta={},
                ),
            )
        ],
    )
    rendered = task_reply(plan, data)
    assert "指个方向" not in rendered
    assert "探索参数" in rendered

    food_msg = readable("我在灌木丛里找到了 sweet_berries 和 beef！", data, english=False)
    assert "甜浆果" in food_msg
    assert "生牛肉" in food_msg


@pytest.mark.parametrize(
    "provider,base,path",
    [
        ("anthropic", "https://example.org/v1/", "/v1/messages"),
        ("gemini", "https://example.org/v1beta/", "/v1beta/models/demo:generateContent"),
        ("openai_compatible", "http://127.0.0.1:8081/v1", "/v1/chat/completions"),
    ],
)
async def test_native_prefix_and_explicit_secret_priority(monkeypatch, provider, base, path):
    monkeypatch.setenv("MINECOMPANION_API_KEY", "wrong")
    cfg = load_settings(
        "lite",
        None,
        {"provider": provider, "model": {"base_url": base, "model": "demo", "api_key": "selected"}},
    )

    def handler(request):
        assert request.url.path == path
        assert "wrong" not in str(request.headers.raw)
        assert "selected" in str(request.headers.raw)
        return httpx.Response(401)

    result = await check_model_connection(cfg, transport=httpx.MockTransport(handler))
    assert not result.ok and "401" in result.message and "selected" not in result.message
