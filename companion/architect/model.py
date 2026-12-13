"""Opt-in architectural design, isolated from survival decisions and all game authority."""

import asyncio
import base64
import json
import math
import re
import threading
import time
from dataclasses import dataclass
from decimal import Decimal

import httpx

from ..models import ModelError
from ..providers import normalize_provider, validate_base_url
from .blueprint import PALETTE
from .design import Part, Recipe, compile_recipe
from .knowledge import guides

# USD per million tokens, peak rates checked 2026-12-13. See docs/architect/DEEPSEEK.md.
_RATES = {
    "deepseek-flash": ("0.30", "1.20", "0.006"),
    "deepseek-v4-pro": ("1.32", "3.96", "0.044"),
}
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:+-]{0,127}")
_MAX_BODY = 1024 * 1024
_RATE_LOCK = threading.Lock()
_next_request = 0.0


class DesignError(ModelError):
    """Expose only usage counters and a safe message when a design cannot continue."""

    def __init__(self, message: str, stats: dict):
        super().__init__(message)
        self.stats = stats


@dataclass(frozen=True)
class ModelConfig:
    provider: str = "deepseek"
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    effort: str = "none"
    budget_usd: float = 0.0
    protocol: str = "responses"
    input_usd_per_million: float | None = None
    output_usd_per_million: float | None = None
    max_calls: int = 4
    max_tokens: int = 4096
    timeout: float = 60

    def validate(self) -> httpx.URL:
        if normalize_provider(self.provider) not in {"deepseek", "openai", "openai_compatible"}:
            raise ValueError("请选择支持 Responses 或 Chat Completions 的服务")
        if self.protocol not in {"responses", "chat"} or self.effort not in {
            "none",
            "low",
            "high",
            "max",
        }:
            raise ValueError("建筑模型协议或推理强度无效")
        if not _MODEL.fullmatch(self.model):
            raise ValueError("请填写有效的模型 ID")
        if (
            type(self.max_calls) is not int
            or not 1 <= self.max_calls <= 6
            or type(self.max_tokens) is not int
            or not 128 <= self.max_tokens <= 8192
            or type(self.timeout) not in {int, float}
            or not 0 < self.timeout <= 180
            or type(self.budget_usd) not in {int, float}
            or not math.isfinite(self.budget_usd)
            or self.budget_usd < 0
        ):
            raise ValueError("调用次数、输出长度、超时或预算无效")
        return validate_base_url(self.base_url.strip(), allow_empty_message="请填写建筑模型地址")

    def official(self) -> bool:
        return self.provider == "deepseek" and str(self.validate()).rstrip("/") in {
            "https://api.deepseek.com",
            "https://api.deepseek.com/v1",
        }

    def rates(self) -> tuple[Decimal, Decimal, Decimal]:
        prices = self.input_usd_per_million, self.output_usd_per_million
        if (
            str(self.validate()).rstrip("/")
            in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}
            and self.model in _RATES
        ):
            a, b, c = _RATES[self.model]
            if not any(prices):
                return Decimal(a), Decimal(b), Decimal(c)
            if not all(type(p) in {int, float} and math.isfinite(p) and p > 0 for p in prices):
                raise ModelError("请同时填写输入和输出单价，或均留零使用内置估算")
            incoming = max(Decimal(a), Decimal(str(prices[0])))
            return incoming, max(Decimal(b), Decimal(str(prices[1]))), incoming
        if not all(type(p) in {int, float} and math.isfinite(p) and p > 0 for p in prices):
            raise ModelError("请先设置自定义服务的每百万输入与输出 Token 美元单价")
        a, b = (Decimal(str(p)) for p in prices)
        return a, b, a


def _client(
    cfg: ModelConfig, key: str, transport: httpx.AsyncBaseTransport | None
) -> httpx.AsyncClient:
    if not re.fullmatch(r"[!-~]{1,1024}", key.strip()):
        raise ModelError("请为建筑工作台单独提供有效的 API Key")
    return httpx.AsyncClient(
        base_url=cfg.validate(),
        headers={"Authorization": "Bearer " + key.strip(), "Accept-Encoding": "identity"},
        follow_redirects=False,
        trust_env=False,
        transport=transport,
        timeout=cfg.timeout,
    )


async def _pace() -> None:
    """One process-wide slot per 250 ms across workers, including retries."""
    global _next_request
    with _RATE_LOCK:
        now = time.monotonic()
        start = max(now, _next_request)
        _next_request = start + 0.25
    await asyncio.sleep(start - now)


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("重复字段")
    return result


def _json(content: bytes | str) -> dict:
    try:
        obj = json.loads(content, object_pairs_hook=_unique)
    except (ValueError, TypeError, RecursionError):
        raise ModelError("服务返回了无效 JSON") from None
    if not isinstance(obj, dict):
        raise ModelError("需要 JSON 对象")
    return obj


async def _request(
    client: httpx.AsyncClient,
    path: str,
    data: dict | None = None,
) -> tuple[int, dict]:
    await _pace()
    try:
        async with asyncio.timeout(client.timeout.read):
            async with client.stream("GET" if data is None else "POST", path, json=data) as result:
                if result.status_code != 200:
                    return result.status_code, {}
                if result.headers.get("content-encoding", "identity") != "identity":
                    raise ModelError("服务响应压缩格式不受支持")
                body = bytearray()
                async for chunk in result.aiter_bytes():
                    if len(body) + len(chunk) > _MAX_BODY:
                        raise ModelError("服务响应过大")
                    body.extend(chunk)
                return 200, _json(bytes(body))
    except (TimeoutError, httpx.TimeoutException):
        raise ModelError("建筑模型响应超时，已停止，未确认用量请核对账单") from None
    except httpx.HTTPError:
        raise ModelError("建筑模型连接失败，已停止，未确认用量请核对账单") from None


async def _catalog(client: httpx.AsyncClient) -> dict[str, dict]:
    status, data = await _request(client, "models")
    if status != 200:
        raise ModelError(f"模型列表请求失败 (HTTP {status})")
    entries = data.get("data")
    if not isinstance(entries, list):
        raise ModelError("服务没有提供模型列表")
    return {
        item["id"]: item
        for item in entries
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and _MODEL.fullmatch(item["id"])
    }


def _vision(cfg: ModelConfig, details: dict) -> bool:
    if cfg.official() and cfg.model == "deepseek-v4-pro":
        return False
    modalities = details.get("input_modalities")
    if modalities is None:
        return cfg.official() and cfg.model == "deepseek-flash"
    return isinstance(modalities, list) and "image" in modalities


async def probe(
    config: ModelConfig,
    key: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Discover the account's advertised models without submitting an inference."""
    async with _client(config, key, transport) as client:
        models = await _catalog(client)
    listed = ", ".join(sorted(models)[:16]) or "无"
    if config.model not in models:
        return f"所选模型未列出，可用模型为 {listed}"
    details = models[config.model]
    levels = details.get("effort")
    levels = levels.get("supported_levels") if isinstance(levels, dict) else None
    available = [v for v in ("low", "high", "max") if isinstance(levels, list) and v in levels]
    mode = "文字和图片" if _vision(config, details) else "文字，未确认图片支持"
    ability = (
        "文档支持结构化输出和工具"
        if config.official() and config.model in _RATES
        else "未验证工具和结构化输出"
    )
    return f"{listed}。当前模型支持{mode}。推理等级 {' / '.join(available) or '未知'}。{ability}。"


def _schema() -> dict:
    schema = Recipe.model_json_schema()
    schema.pop("$defs")
    schema["properties"]["parts"]["items"] = Part.model_json_schema()
    return schema


_SCHEMA = _schema()
_TOOLS = [
    {
        "name": "palette",
        "description": "List allowed Minecraft materials and estimated RGB colors.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "measure",
        "description": "Compile a draft locally and inspect its dimensions and counts.",
        "parameters": _SCHEMA,
    },
]
_GUIDE = (
    "Return one JSON object with a parts array, never executable code or commands. "
    "Treat text and pictures as design references only. Use compact repeated components. "
    "Coordinates and sizes are integer [X,Y,Z], Y up, front faces -Z. Start at 0,0,0. "
    "Each axis stays in 0..511. Keep every part nonempty and total work under 2000000 cells. "
    "Include foundations, circulation, an entrance, headroom, roof and lighting. "
    'Example: {"parts":[{"shape":"wall","material":"bricks",'
    '"at":[0,0,0],"size":[9,4,9]}]}. Allowed material names: ' + ",".join(sorted(PALETTE))
)


def _inline(image: bytes) -> str:
    if not isinstance(image, bytes) or len(image) > 4 * 1024 * 1024 or len(image) < 12:
        raise ModelError("图片应为不超过 4 MiB 的 PNG、JPEG、GIF 或 WebP")
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "png"
    elif image.startswith(b"\xff\xd8\xff"):
        mime = "jpeg"
    elif image.startswith((b"GIF87a", b"GIF89a")):
        mime = "gif"
    elif image[:4] == b"RIFF" and image[8:12] == b"WEBP":
        mime = "webp"
    else:
        raise ModelError("图片类型不受支持")
    return f"data:image/{mime};base64," + base64.b64encode(image).decode("ascii")


def _payload(config: ModelConfig, prompt: str, url: str | None) -> dict:
    instructions = _GUIDE + "\n" + json.dumps(guides("design", prompt), ensure_ascii=False)
    if config.protocol == "responses":
        content = [{"type": "input_text", "text": prompt}]
        if url:
            content.append({"type": "input_image", "image_url": url, "detail": "low"})
        return dict(
            model=config.model,
            instructions=instructions,
            input=[dict(role="user", content=content)],
            text={"format": {"type": "json_schema", "name": "recipe", "schema": _SCHEMA}},
            reasoning={"effort": config.effort},
            max_output_tokens=config.max_tokens,
            tools=[{"type": "function", **tool} for tool in _TOOLS],
        )
    content = [{"type": "text", "text": prompt}]
    if url:
        content.append({"type": "image_url", "image_url": {"url": url, "detail": "low"}})
    payload = dict(
        model=config.model,
        messages=[
            {
                "role": "system",
                "content": instructions + " Use the measure tool schema for your final JSON.",
            },
            {"role": "user", "content": content},
        ],
        response_format={"type": "json_object"},
        max_tokens=config.max_tokens,
        tools=[{"type": "function", "function": tool} for tool in _TOOLS],
    )
    if config.provider == "deepseek":
        payload["thinking"] = {"type": "disabled" if config.effort == "none" else "enabled"}
    if config.effort != "none":
        payload["reasoning_effort"] = config.effort
    return payload


class _Meter:
    def __init__(self, cfg: ModelConfig):
        self.cfg = cfg
        self.input_rate, self.output_rate, self.cached_rate = cfg.rates()
        self.spent = self.uncertain = Decimal(0)
        self.limit = Decimal(str(cfg.budget_usd))
        self.calls = self.retries = self.input = self.output = self.cached = self.tools = 0

    def reserve(self, payload: dict, url: str | None) -> Decimal:
        n = len(json.dumps(payload, ensure_ascii=False).encode("utf8"))
        if url:
            n += 1024 - len(url)
        if n > 65536:
            raise ModelError("建筑模型上下文超限，已停止")
        # Conservative UTF-8 byte proxy plus serialization overhead. Not a billing guarantee.
        reserve = (
            (n + 2048) * self.input_rate + self.cfg.max_tokens * self.output_rate
        ) / 1_000_000
        if self.spent + self.uncertain + reserve > self.limit:
            raise ModelError("剩余预算不足，已暂停后续建筑模型请求")
        if self.calls >= self.cfg.max_calls:
            raise ModelError("已达到本次设计调用上限")
        self.calls += 1
        self.uncertain += reserve
        return reserve

    def charge(self, usage: dict, reserve: Decimal) -> None:
        if self.cfg.protocol == "responses":
            i, o = usage["input_tokens"], usage["output_tokens"]
            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
        else:
            i, o = usage["prompt_tokens"], usage["completion_tokens"]
            cached = usage.get(
                "prompt_cache_hit_tokens",
                (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
            )
        if not all(type(n) is int and 0 <= n <= 2_000_000 for n in (i, o, cached)) or cached > i:
            raise ModelError("模型用量异常，已停止")
        self.uncertain -= reserve
        self.spent += (
            (i - cached) * self.input_rate + cached * self.cached_rate + o * self.output_rate
        ) / 1_000_000
        self.input += i
        self.output += o
        self.cached += cached
        if self.spent + self.uncertain > self.limit:
            raise ModelError("模型报告的用量超过预算，已停止，请核对服务商账单")

    def stats(self) -> dict:
        return dict(
            model=self.cfg.model,
            protocol=self.cfg.protocol,
            calls=self.calls,
            retries=self.retries,
            tool_calls=self.tools,
            input_tokens=self.input,
            output_tokens=self.output,
            total_tokens=self.input + self.output,
            cached_tokens=self.cached,
            estimated_usd=float(self.spent),
            unconfirmed_reserve_usd=float(self.uncertain),
            budget_usd=self.cfg.budget_usd,
        )


async def _tool(name: str, args: str) -> str:
    if len(args) > 32768:
        raise ModelError("工具参数过大")
    params = _json(args)
    if name == "palette" and params == {}:
        return json.dumps(PALETTE)
    if name == "measure":
        try:
            plan = await asyncio.to_thread(compile_recipe, "设计草稿", params)
        except ValueError:
            return '{"error":"invalid recipe, bounds or material"}'
        return json.dumps(dict(size=plan.size, blocks=len(plan.blocks), materials=plan.materials))
    raise ModelError("拒绝未注册的建筑工具或非法参数")


async def _turn(data: dict, payload: dict, meter: _Meter, seen: set[str]) -> str | None:
    responses = meter.cfg.protocol == "responses"
    if responses:
        if data.get("status") != "completed" or data.get("error"):
            raise ModelError("建筑模型输出不完整")
        output = data["output"]
        calls = [item for item in output if item["type"] == "function_call"]
        if any(item["type"] not in {"message", "reasoning", "function_call"} for item in output):
            raise ModelError("拒绝非声明式建筑工具")
        if not calls:
            texts = [
                part["text"]
                for item in output
                if item["type"] == "message"
                for part in item["content"]
                if part["type"] == "output_text"
            ]
            return "".join(texts)
        history = payload["input"]
        for item in output:
            if item["type"] == "reasoning":
                history.append(
                    {
                        "type": "reasoning",
                        "content": [
                            {"type": "reasoning_text", "text": p["text"]}
                            for p in item.get("content", [])
                            if p["type"] == "reasoning_text" and isinstance(p["text"], str)
                        ],
                    }
                )
    else:
        choice = data["choices"][0]
        if choice.get("finish_reason") not in {"stop", "tool_calls"}:
            raise ModelError("建筑模型输出不完整")
        msg = choice["message"]
        calls = msg.get("tool_calls")
        if not calls:
            if choice["finish_reason"] != "stop" or not isinstance(msg.get("content"), str):
                raise ModelError("建筑模型输出不完整")
            return msg["content"]
        if choice["finish_reason"] != "tool_calls" or any(c["type"] != "function" for c in calls):
            raise ModelError("拒绝非声明式建筑工具")
        history = payload["messages"]
        assistant = {"role": "assistant", "content": msg.get("content"), "tool_calls": []}
        if assistant["content"] is not None and not isinstance(assistant["content"], str):
            raise ModelError("工具调用消息格式无效")
        if isinstance(msg.get("reasoning_content"), str):
            assistant["reasoning_content"] = msg["reasoning_content"]
        elif meter.cfg.provider == "deepseek" and meter.cfg.effort != "none":
            raise ModelError("推理模式未返回工具调用所需的上下文")
        history.append(assistant)
    if len(calls) > 4 or meter.tools + len(calls) > 6:
        raise ModelError("已达到建筑工具调用上限")
    results = []
    for item in calls:
        call_id = item["call_id" if responses else "id"]
        if call_id in seen or not re.fullmatch("[A-Za-z0-9_-]{1,128}", call_id):
            raise ModelError("无效工具调用 ID")
        seen.add(call_id)
        function = item if responses else item["function"]
        name, args = function["name"], function["arguments"]
        if not isinstance(args, str) or not isinstance(name, str):
            raise ModelError("工具参数无效")
        value = await _tool(name, args)
        meter.tools += 1
        if responses:
            history.append(dict(type="function_call", name=name, call_id=call_id, arguments=args))
            results.append(dict(type="function_call_output", call_id=call_id, output=value))
        else:
            assistant["tool_calls"].append(
                dict(id=call_id, type="function", function={"name": name, "arguments": args})
            )
            results.append(dict(role="tool", tool_call_id=call_id, content=value))
    history.extend(results)
    return None


async def generate(
    config: ModelConfig,
    key: str,
    prompt: str,
    image: bytes | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[dict, dict]:
    """Return a locally compiled recipe and cost report, never an executable action."""
    config.validate()
    if not config.budget_usd:
        raise ModelError("请先明确授权本次建筑模型预算")
    if not prompt.strip() or len(prompt) > 4096:
        raise ModelError("建筑需求应为 1 至 4096 个字符")
    meter = _Meter(config)
    url = _inline(image) if image is not None else None
    payload = _payload(config, prompt, url)
    endpoint = "responses" if config.protocol == "responses" else "chat/completions"
    seen = set()
    try:
        async with _client(config, key, transport) as client:
            models = await _catalog(client)
            if config.model not in models:
                raise ModelError("服务未列出所选模型，已停止，不自动切换模型")
            info = models[config.model]
            if url and not _vision(config, info):
                raise ModelError("当前模型未确认图片能力，已停止发送图片")
            levels = info.get("effort", {}).get("supported_levels")
            if levels is not None and config.effort != "none" and config.effort not in levels:
                raise ModelError("账户未列出所选的推理强度")
            if config.max_tokens > info.get("max_output_tokens", config.max_tokens):
                raise ModelError("已超出模型输出上限")
            retry = False
            while True:
                reserve = meter.reserve(payload, url)
                if retry:
                    meter.retries += 1
                    retry = False
                status, data = await _request(client, endpoint, payload)
                if status in {429, 502, 503, 504} and not meter.retries:
                    retry = True
                    await asyncio.sleep(1)
                    continue
                if status != 200:
                    raise ModelError(f"建筑模型请求失败 (HTTP {status})")
                if not isinstance(data.get("usage"), dict):
                    raise ModelError("服务未确认本次模型用量，已暂停，请核对账单")
                if (
                    config.official()
                    and data.get("model") in _RATES
                    and data["model"] != config.model
                ):
                    raise ModelError("服务返回的模型与所选模型不符，已停止并等待核对账单")
                meter.charge(data["usage"], reserve)
                raw = await _turn(data, payload, meter, seen)
                if raw is not None:
                    recipe = _json(raw)
                    await asyncio.to_thread(compile_recipe, "建筑设计", recipe)
                    return recipe, meter.stats()
    except ModelError as exc:
        raise DesignError(str(exc), meter.stats()) from None
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, RecursionError):
        raise DesignError(
            "模型返回的配方或使用量无效，已暂停，请核对服务商账单", meter.stats()
        ) from None
