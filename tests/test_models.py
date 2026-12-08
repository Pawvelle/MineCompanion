import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from companion.config import load_settings
from companion.models import APIProvider, LocalProvider, ModelError
from companion.processes import model_provider

MESSAGES = [{"role": "user", "content": "你好"}]
REPLY = {
    "choices": [
        {"message": {"content": json.dumps({"reply": "你好", "tool": None, "arguments": {}})}}
    ]
}


@pytest.fixture
def fake_api():
    requests = []
    responses = []

    class Endpoint(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers["Authorization"], payload))
            status, reply = responses.pop(0)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", requests, responses
        finally:
            server.shutdown()
            thread.join()


async def test_api_real_loopback_fallback_and_no_local_process(fake_api, monkeypatch):
    url, requests, responses = fake_api
    responses.extend([(400, {"error": "no schema"}), (200, REPLY), (200, REPLY)])
    monkeypatch.setenv("MINECOMPANION_API_KEY", "mock-secret")

    def forbidden(*args):
        raise AssertionError("API mode must not launch llama.cpp")

    monkeypatch.setattr("companion.processes.local_provider", forbidden)
    settings = load_settings(
        "lite",
        None,
        {
            "provider": "api",
            "model": {"base_url": url, "model": "testing"},
        },
    )
    async with model_provider(settings) as model:
        assert (await model.decide(MESSAGES)).reply == "你好"
        assert (await model.decide(MESSAGES)).tool is None
    assert all(
        path == "/v1/chat/completions" and key == "Bearer mock-secret" for path, key, _ in requests
    )
    assert requests[0][2]["response_format"]["type"] == "json_schema"
    assert all("response_format" not in payload for _, _, payload in requests[1:])
    assert "JSON Schema" in requests[2][2]["messages"][0]["content"]


async def test_local_schema_and_no_thinking():
    def handler(request):
        payload = json.loads(request.content)
        assert payload["model"] == "minecompanion-local"
        assert not payload["chat_template_kwargs"]["enable_thinking"]
        schema = payload["response_format"]["json_schema"]["schema"]
        assert schema["properties"]["tool"]["anyOf"][0]["enum"] == ["follow"]
        return httpx.Response(200, json=REPLY)

    async with httpx.AsyncClient(
        base_url="http://mock/v1/", transport=httpx.MockTransport(handler)
    ) as http:
        assert (await LocalProvider(http).decide(MESSAGES, tools=["follow"])).reply == "你好"


async def test_http_timeout():
    async def slow(request):
        await asyncio.sleep(30)

    async with httpx.AsyncClient(
        base_url="http://mock/v1/", transport=httpx.MockTransport(slow)
    ) as http:
        with pytest.raises(ModelError, match="超时"):
            await APIProvider(http, "test", timeout=0.01).decide(MESSAGES)


@pytest.mark.parametrize(
    ("status", "payload", "message"),
    [
        (401, {"error": "test"}, "401"),
        (503, {}, "503"),
        (200, {"choices": []}, "决策 JSON"),
    ],
)
async def test_api_error(status, payload, message):
    async with httpx.AsyncClient(
        base_url="http://mock/v1/",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(status, json=payload),
        ),
    ) as http:
        with pytest.raises(ModelError, match=message):
            await APIProvider(http, "test").decide(MESSAGES)


async def test_lite_local_missing_model_and_api_needs_key(monkeypatch):
    monkeypatch.delenv("MINECOMPANION_API_KEY", raising=False)
    config = load_settings("lite", None, {"model": {"model_path": "missing.gguf"}})
    with pytest.raises(ValueError, match="找不到本地模型"):
        async with model_provider(config):
            pytest.fail("Local provider unexpectedly initialized")
    config.provider = "api"
    with pytest.raises(ValueError, match="API Key"):
        async with model_provider(config):
            pytest.fail("API provider unexpectedly initialized")
