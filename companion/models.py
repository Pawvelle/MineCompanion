"""OpenAI-compatible model gateway. Local and API modes are explicitly selected."""

import asyncio
import json
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

import httpx
from pydantic import ValidationError

from .reflections import LABELS, current_reading
from .schemas import Decision


class ModelError(RuntimeError):
    pass


class ModelClient(Protocol):
    async def decide(
        self, messages: Sequence[Mapping[str, str]], *, tools: Sequence[str] = ()
    ) -> Decision: ...


class CompatibleModel:
    def __init__(
        self,
        http: httpx.AsyncClient,
        model: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 512,
        timeout: float = 60,
        local: bool = False,
    ):
        self.http = http
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.local = local
        self.schema_mode = True
        self.last_usage: dict[str, int] = {}
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0

    async def decide(
        self, messages: Sequence[Mapping[str, str]], *, tools: Sequence[str] = ()
    ) -> Decision:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.local:
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        try:
            async with asyncio.timeout(self.timeout):
                return await self._decide(payload, tools)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ModelError("模型响应超时") from exc
        except httpx.RequestError as exc:
            raise ModelError("模型服务连接失败") from exc

    async def _decide(self, payload: dict, tools: Sequence[str]) -> Decision:
        schema = Decision.model_json_schema()
        if self.local:
            # llama.cpp builds ordered JSON grammars. Decide before narrating the action.
            fields = schema["properties"]
            order = ("tool", "arguments", "reply", "continue_task")
            schema["properties"] = {key: fields[key] for key in order}
            schema["required"] = [key for key in order if key in schema["required"]]
        reading = current_reading.get() if self.local else None
        if reading and reading.chat_only:
            schema["properties"]["tool"] = {"type": "null"}
        elif tools:
            schema["properties"]["tool"]["anyOf"][0]["enum"] = list(tools)
        if (
            reading
            and reading.text
            and reading.room
            and not reading.used
            and self.schema_mode
            and self.max_tokens >= 96
            and len(payload["messages"]) == 2
        ):
            # Private llama.cpp output only. Do not expand the shared Decision schema.
            reading.used = True
            schema["properties"] = {
                "印象": {"type": "string", "enum": list(LABELS)},
                **schema["properties"],
            }
            schema["required"].insert(0, "印象")
            first = payload["messages"][0]
            payload["messages"][0] = {**first, "content": first["content"] + "\n" + reading.guide}
        else:
            reading = None
        if self.schema_mode:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "decision", "schema": schema},
            }
        else:
            payload["messages"] = self._json_messages(payload["messages"], schema)
        for attempt in range(3):
            response = await self.http.post("chat/completions", json=payload, timeout=self.timeout)
            if (
                response.status_code in {400, 422}
                and "response_format" in payload
                and not self.local
            ):
                self.schema_mode = False
                del payload["response_format"]
                payload["messages"] = self._json_messages(payload["messages"], schema)
                continue
            if response.status_code in {429, 502, 503, 504} and attempt < 2:
                await asyncio.sleep(0.25 * (attempt + 1))
                continue
            if response.is_error:
                raise ModelError(f"模型服务返回 HTTP {response.status_code}")
            try:
                body = response.json()
                usage = body.get("usage")
                if isinstance(usage, dict):
                    prompt_tok = int(usage.get("prompt_tokens", 0) or 0)
                    comp_tok = int(usage.get("completion_tokens", 0) or 0)
                    total_tok = int(usage.get("total_tokens", prompt_tok + comp_tok) or 0)
                    self.last_usage = {
                        "prompt_tokens": prompt_tok,
                        "completion_tokens": comp_tok,
                        "total_tokens": total_tok,
                    }
                    self.total_prompt_tokens += prompt_tok
                    self.total_completion_tokens += comp_tok
                content = body["choices"][0]["message"]["content"].strip()
                if content.startswith("```") and content.endswith("```"):
                    content = content.split("\n", 1)[1].rsplit("```", 1)[0]
                if reading:
                    raw = json.loads(content)
                    label = raw.pop("印象", "") if isinstance(raw, dict) else ""
                    result = Decision.model_validate(raw)
                    if label in LABELS:
                        reading.label = label
                    return result
                return Decision.model_validate_json(content)
            except (
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                ValueError,
                ValidationError,
            ) as exc:
                if attempt == 2:
                    raise ModelError("模型未返回有效的决策 JSON") from exc
        raise ModelError("模型服务未完成决策")

    @staticmethod
    def _json_messages(messages: list, schema: dict) -> list:
        constraint = f"只输出符合此 JSON Schema 的 JSON：{json.dumps(schema, ensure_ascii=False)}"
        if messages and messages[0]["role"] == "system":
            system = {"role": "system", "content": f"{messages[0]['content']}\n{constraint}"}
            return [system, *messages[1:]]
        return [{"role": "system", "content": constraint}, *messages]


class LocalProvider(CompatibleModel):
    def __init__(self, http: httpx.AsyncClient, **settings: Any):
        super().__init__(http, "minecompanion-local", local=True, **settings)


class APIProvider(CompatibleModel):
    def __init__(self, http: httpx.AsyncClient, model: str, **settings: Any):
        super().__init__(http, model, **settings)
