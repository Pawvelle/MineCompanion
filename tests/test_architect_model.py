"""Mock HTTP only. No remote requests, actual API keys, game sessions or paid inference."""

import asyncio
import base64
import json
from dataclasses import replace

import httpx
import pytest

from companion.architect import model
from companion.architect.design import compile_recipe
from companion.architect.model import DesignError, ModelConfig, generate, probe
from companion.models import ModelError

KEY = "architect-fixture-token"
FLASH = "deepseek-flash"
PRO = "deepseek-v4-pro"
CFG = ModelConfig(budget_usd=0.05)
RECIPE = {"parts": [dict(at=[0, 0, 0], size=[3, 2, 3], shape="box", material="blue_concrete")]}
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.fixture(autouse=True)
def mock_pacing(monkeypatch):
    async def no_wait():
        return None

    original = model._pace
    monkeypatch.setattr(model, "_pace", no_wait)
    return original


def catalog(name=FLASH, with_image=True):
    parts = ["text", "image"] if with_image else ["text"]
    return httpx.Response(
        200,
        json={
            "data": [
                {
                    "id": name,
                    "input_modalities": parts,
                    "effort": {"supported_levels": ["low", "high", "max"]},
                }
            ]
        },
    )


def completed(output=None, **fields):
    result = {
        "status": "completed",
        "output": output
        if output is not None
        else [
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": json.dumps(RECIPE)}],
            }
        ],
        "usage": {
            "input_tokens": 100,
            "input_tokens_details": {"cached_tokens": 40},
            "output_tokens": 20,
        },
    }
    return httpx.Response(200, json=result | fields)


def call(name="palette", args="{}", identifier="call1"):
    return {"type": "function_call", "name": name, "call_id": identifier, "arguments": args}


async def test_probe_reads_advertised_capabilities_without_inference_or_environment(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "survival-fixture-token")
    seen = []

    def handle(request):
        seen.append(request.method)
        assert str(request.url) == "https://api.deepseek.com/models"
        assert request.headers["Authorization"] == "Bearer " + KEY
        assert not request.content
        return catalog()

    transport = httpx.MockTransport(handle)
    with pytest.raises(ModelError):
        await probe(ModelConfig(), "", transport=transport)
    result = await probe(ModelConfig(), KEY, transport=transport)
    assert FLASH in result and "图片" in result and "low" in result
    assert seen == ["GET"] and KEY not in result


async def test_responses_two_tools_and_local_compilation():
    bodies = []

    def handle(request):
        if request.method == "GET":
            return catalog()
        assert request.url.path == "/responses"
        body = json.loads(request.content)
        assert KEY not in str(body)
        assert body["max_output_tokens"] == CFG.max_tokens
        assert body["reasoning"] == {"effort": "none"}
        fmt = body["text"]["format"]
        assert fmt["type"] == "json_schema" and not fmt["schema"]["additionalProperties"]
        assert {t["name"] for t in body["tools"]} == {"measure", "palette"}
        assert "previous_response_id" not in body
        bodies.append(body)
        if len(bodies) == 1:
            return completed(
                [
                    {
                        "type": "reasoning",
                        "content": [{"type": "reasoning_text", "text": "mock-only"}],
                    },
                    call(),
                    call("measure", json.dumps(RECIPE), "call2"),
                ]
            )
        items = body["input"]
        assert items[0]["content"][1]["image_url"].startswith("data:image/png;base64,")
        assert items[0]["content"][1]["detail"] == "low"
        assert items[1]["type"] == "reasoning"
        assert [r["call_id"] for r in items[-2:]] == ["call1", "call2"]
        assert "glass" in json.loads(items[-2]["output"])
        assert json.loads(items[-1]["output"])["blocks"] == 18
        return completed()

    spec, stats = await generate(
        CFG, KEY, "造一个展示台", PNG, transport=httpx.MockTransport(handle)
    )
    assert spec == RECIPE and compile_recipe("mock", spec).size == (3, 2, 3)
    assert stats["calls"] == 2 and stats["tool_calls"] == 2
    assert stats["total_tokens"] == 240 and stats["cached_tokens"] == 80
    assert stats["estimated_usd"] == pytest.approx((120 * 0.30 + 80 * 0.006 + 40 * 1.20) / 1e6)
    assert stats["unconfirmed_reserve_usd"] == 0
    assert "mock-only" not in str(stats) and KEY not in str(stats)


async def test_chat_tool_history_is_ephemeral_and_includes_reasoning_content():
    bodies = []

    def handle(request):
        if request.method == "GET":
            return catalog(PRO, False)
        assert request.url.path == "/chat/completions"
        body = json.loads(request.content)
        bodies.append(body)
        assert body["model"] == PRO
        assert body["thinking"] == {"type": "enabled"} and body["reasoning_effort"] == "high"
        assert body["response_format"] == {"type": "json_object"}
        assert "temperature" not in body
        msg = {"role": "assistant", "content": json.dumps(RECIPE)}
        if len(bodies) == 1:
            msg.update(
                content=None,
                reasoning_content="fixture-result",
                tool_calls=[
                    dict(
                        type="function",
                        id="measure1",
                        function=dict(name="measure", arguments=json.dumps(RECIPE)),
                    )
                ],
            )
        else:
            assert body["messages"][-2]["reasoning_content"] == "fixture-result"
            assert body["messages"][-1]["tool_call_id"] == "measure1"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": msg,
                        "finish_reason": "tool_calls" if "tool_calls" in msg else "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 20,
                    "completion_tokens": 30,
                    "prompt_cache_hit_tokens": 7,
                },
            },
        )

    cfg = replace(CFG, protocol="chat", effort="high", model=PRO)
    spec, stats = await generate(cfg, KEY, "展台", transport=httpx.MockTransport(handle))
    assert spec == RECIPE and stats["total_tokens"] == 100
    assert stats["estimated_usd"] == pytest.approx((26 * 1.32 + 14 * 0.044 + 60 * 3.96) / 1e6)
    assert "fixture-result" not in str(stats)


@pytest.mark.parametrize(
    "opts",
    [
        {"budget_usd": 0},
        {"budget_usd": float("nan")},
        {"max_calls": 0},
        {"max_tokens": -1},
        {"protocol": "python"},
        {"provider": "not_real"},
        {"base_url": "http://untrusted.invalid"},
        {"base_url": "https://untrusted.invalid?key=oops"},
        {"base_url": "https://custom.invalid"},
        {"model": "unknown-model"},
        {"model": ".."},
    ],
)
async def test_invalid_configuration_never_dials(opts):
    def fail(request):
        pytest.fail("network must remain unused")

    with pytest.raises((ValueError, ModelError)):
        await generate(replace(CFG, **opts), KEY, "a", transport=httpx.MockTransport(fail))


@pytest.mark.parametrize(
    "cfg,img,meta",
    [
        (replace(CFG, budget_usd=0.0001), None, catalog()),
        (replace(CFG, model=PRO), PNG, catalog(PRO, True)),
        (CFG, PNG, catalog(FLASH, False)),
        (CFG, b"not a picture", catalog()),
        (CFG, PNG + b"x" * (4 * 1024 * 1024), catalog()),
        (CFG, None, catalog(PRO)),
        (
            replace(CFG, effort="max"),
            None,
            httpx.Response(
                200, json={"data": [{"id": FLASH, "effort": {"supported_levels": ["low"]}}]}
            ),
        ),
    ],
)
async def test_no_inference_without_budget_matching_model_and_required_capabilities(cfg, img, meta):
    def handle(request):
        assert request.method == "GET"
        return meta

    with pytest.raises(ModelError):
        await generate(cfg, KEY, "test", img, transport=httpx.MockTransport(handle))


async def test_explicit_custom_address_and_custom_prices():
    def handle(request):
        assert request.url.host == "mock.example"
        assert request.url.path.startswith("/v1/")
        return catalog("my-model", False) if request.method == "GET" else completed()

    cfg = replace(
        CFG,
        provider="openai_compatible",
        base_url="https://mock.example/v1",
        model="my-model",
        input_usd_per_million=1,
        output_usd_per_million=2,
    )
    _, stats = await generate(cfg, KEY, "test", transport=httpx.MockTransport(handle))
    assert stats["estimated_usd"] == 0.00014


@pytest.mark.parametrize(
    "bad",
    [
        completed([call("shell")]),
        completed([call("palette", '{"path":"/secret"}')]),
        completed([call(), call()]),
        completed([{"type": "web_search_call"}]),
        completed(
            [{"type": "message", "content": [{"type": "output_text", "text": '{"run":"code"}'}]}]
        ),
        completed(status="incomplete"),
        completed(usage=None),
        completed(usage={"input_tokens": -1, "output_tokens": 2}),
        completed(model=PRO),
        httpx.Response(200, content=b'{"usage":{},"usage":{}}'),
        httpx.Response(200, content=b"x" * (1024 * 1024 + 1)),
        httpx.Response(302, headers={"Location": "https://mock.invalid/secret"}),
        httpx.Response(401, json={"error": "contains " + KEY}),
    ],
)
async def test_untrusted_output_never_triggers_redirects_or_extra_calls(bad):
    seen = []

    def handle(request):
        seen.append(request.method)
        assert request.url.host == "api.deepseek.com"
        return catalog() if request.method == "GET" else bad

    with pytest.raises(DesignError) as error:
        await generate(CFG, KEY, "test", transport=httpx.MockTransport(handle))
    assert seen == ["GET", "POST"]
    assert KEY not in str(error.value) and KEY not in str(error.value.stats)


async def test_unpriced_model_substitution_stops_before_another_request():
    seen = []

    def handle(request):
        seen.append(request.method)
        if request.method == "GET":
            return catalog()
        if len(seen) == 2:
            return completed([call()], model="unexpected-model")
        return completed()

    with pytest.raises(DesignError, match="模型与所选模型不符") as error:
        await generate(CFG, KEY, "test", transport=httpx.MockTransport(handle))
    assert seen == ["GET", "POST"]
    assert error.value.stats["tool_calls"] == 0
    assert error.value.stats["unconfirmed_reserve_usd"] > 0


async def test_rate_limit_retry_reserves_unknown_charges(monkeypatch):
    seen = []

    async def delay(seconds):
        seen.append(seconds)

    monkeypatch.setattr(model.asyncio, "sleep", delay)

    def handle(request):
        if request.method == "GET":
            return catalog()
        return completed() if seen else httpx.Response(429)

    _, stats = await generate(CFG, KEY, "test", transport=httpx.MockTransport(handle))
    assert stats["calls"] == 2 and stats["retries"] == 1
    assert seen == [1] and stats["unconfirmed_reserve_usd"] > 0


@pytest.mark.parametrize("config", [replace(CFG, max_calls=1), replace(CFG, budget_usd=0.01)])
async def test_multi_round_limits_stop_before_another_paid_request(config):
    paid = []

    def handle(request):
        if request.method == "GET":
            return catalog()
        paid.append(1)
        return completed([call()], usage={"input_tokens": 4000, "output_tokens": 3000})

    with pytest.raises(DesignError) as error:
        await generate(config, KEY, "test", transport=httpx.MockTransport(handle))
    assert paid == [1] and error.value.stats["calls"] == 1
    assert error.value.stats["total_tokens"] == 7000


async def test_cancel_and_timeout_interrupt_without_duplicating_paid_calls():
    entered = asyncio.Event()
    attempts = []

    async def blocked(request):
        if request.method == "GET":
            return catalog()
        attempts.append(1)
        entered.set()
        await asyncio.Event().wait()

    transport = httpx.MockTransport(blocked)
    task = asyncio.create_task(generate(CFG, KEY, "test", transport=transport))
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    with pytest.raises(DesignError, match="超时") as timeout:
        await generate(replace(CFG, timeout=0.02), KEY, "test", transport=transport)
    assert len(attempts) == 2 and timeout.value.stats["unconfirmed_reserve_usd"] > 0


async def test_chat_incomplete_or_empty_output_cannot_trigger_a_new_charge():
    for message in (
        {"content": None},
        {
            "tool_calls": [
                {"type": "function", "id": "a", "function": {"name": "palette", "arguments": "{}"}}
            ]
        },
    ):

        def handle(request):
            if request.method == "GET":
                return catalog()
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": message, "finish_reason": "tool_calls"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                },
            )

        with pytest.raises(DesignError) as bad:
            await generate(
                replace(CFG, protocol="chat", effort="high"),
                KEY,
                "test",
                transport=httpx.MockTransport(handle),
            )
        assert bad.value.stats["calls"] == 1


async def test_usage_spike_halts_the_turn_and_surfaces_accounting():
    def handle(request):
        if request.method == "GET":
            return catalog()
        return completed([call()], usage={"input_tokens": 500_000, "output_tokens": 42})

    with pytest.raises(DesignError, match="超过预算") as exc:
        await generate(CFG, KEY, "test", transport=httpx.MockTransport(handle))
    assert exc.value.stats["calls"] == 1
    assert exc.value.stats["tool_calls"] == 0
    assert exc.value.stats["estimated_usd"] > CFG.budget_usd


async def test_pacing_reserves_non_overlapping_slots(monkeypatch, mock_pacing):
    delays = []

    async def wait(seconds):
        delays.append(seconds)

    class Clock:
        @staticmethod
        def monotonic():
            return 1000

    monkeypatch.setattr(model, "_next_request", 0.0)
    monkeypatch.setattr(model, "time", Clock)
    monkeypatch.setattr(model.asyncio, "sleep", wait)
    for _ in range(3):
        await mock_pacing()
    assert delays == [0, 0.25, 0.5]


@pytest.mark.parametrize("provider", ["deepseek", "openai_compatible"])
def test_known_service_rates_cannot_undercut_local_floor(provider):
    config = replace(
        CFG,
        provider=provider,
        budget_usd=0.0001,
        input_usd_per_million=0.0001,
        output_usd_per_million=0.0001,
    )
    assert config.rates()[:2] == CFG.rates()[:2]
    meter = model._Meter(config)
    payload = model._payload(config, "现代别墅", None)
    assert "现代立面" in payload["instructions"]
    with pytest.raises(ModelError, match="预算"):
        meter.reserve(payload, None)


async def test_repeated_failed_measurement_stops_without_another_request():
    events = []
    count = 0

    def handle(request):
        nonlocal count
        if request.method == "GET":
            return catalog()
        body = json.loads(request.content)
        assert json.loads(body["input"][0]["content"][1]["text"])["target_height_blocks"] == 18
        count += 1
        if count == 2:
            last = json.loads(body["input"][-1]["output"])
            assert last.get("error") and last.get("repair")
        return completed([call("measure", '{"parts":[]}', f"c{count}")])

    with pytest.raises(DesignError, match="重复") as error:
        await generate(
            CFG,
            KEY,
            "展台",
            target_height=18,
            emit=events.append,
            transport=httpx.MockTransport(handle),
        )
    assert error.value.stats["calls"] == count == 2
    assert [e["status"] for e in events] == ["started", "failed"] * 2
