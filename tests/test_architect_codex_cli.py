"""Opt in with a trusted CLI. Real App Server plus local MOCK Responses, never a live model."""

import asyncio
import json
import os
from pathlib import Path

import pytest

from companion.architect.codex import CodexClient, CodexError, find_codex
from companion.architect.codex_rpc import Stdio
from companion.architect.sdk import SDK_NOTES
from companion.architect.tools import ArchitectTools


class _LocalResponses:
    """Fixed events exercise Code Mode once, then direct function calls after restart."""

    def __init__(self):
        self.requests = []
        self.tools: ArchitectTools

    async def respond(self, reader, writer):
        try:
            headers = await reader.readuntil(b"\r\n\r\n")
            assert headers.startswith(b"POST /v1/responses ")
            assert b"authorization:" not in headers.lower()
            length = int(headers.lower().split(b"content-length: ")[1].split(b"\r")[0])
            data = json.loads(await reader.readexactly(length))
            self.requests.append(data)
            seq = len(self.requests)
            response = {"id": f"resp{seq}"}
            item = self._item(seq)
            events = [
                {"type": "response.created", "response": response},
                {"type": "response.output_item.done", "item": item},
                {
                    "type": "response.completed",
                    "response": {
                        **response,
                        "usage": {
                            "input_tokens": 2,
                            "output_tokens": 1,
                            "total_tokens": 3,
                        },
                    },
                },
            ]
            body = "".join(f"data: {json.dumps(e)}\n\n" for e in events).encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    def _item(self, seq):
        rev = self.tools.revision
        op = (seq - 1) % 4
        if op == 3:
            return {
                "type": "message",
                "role": "assistant",
                "id": f"m{seq}",
                "content": [{"type": "output_text", "text": "Mock complete"}],
            }
        name, args = [
            ("compile_program", {"name": "Mock", "program": SDK_NOTES["example"]}),
            ("render_blueprint", {"revision": rev}),
            ("submit_blueprint", {"revision": rev, "summary": "Mock"}),
        ][op]
        if seq <= 4:
            # Reviewed fixture only. No model code and no external filesystem or command tool.
            script = f"const out=await tools.{name}({json.dumps(args)})\n"
            script += 'const [meta,png]=out.split("\\n")\ntext(meta)\nif(png) image(png)'
            if seq == 1:
                script += """
text([typeof tools.exec_command, typeof tools.view_image, typeof process,
      typeof require, typeof fetch])
try {
  text(await tools.apply_patch("*** Begin Patch\\n*** Add File: probe.txt\\n+test\\n*** End Patch"))
} catch (e) { text(String(e)) }
"""
            return {
                "type": "custom_tool_call",
                "call_id": f"c{seq}",
                "name": "exec",
                "input": script,
            }
        return {
            "type": "function_call",
            "call_id": f"c{seq}",
            "name": name,
            "arguments": json.dumps(args),
        }


def _local_only(monkeypatch, port: int):
    launch = asyncio.create_subprocess_exec
    rpc = Stdio.request

    async def start(*args, **kwargs):
        if "app-server" in args:
            assert "OPENAI_API_KEY" not in kwargs["env"]
            assert "CODEX_API_KEY" not in kwargs["env"]
            args += (
                "-c",
                'model_provider="loopback"',
                "-c",
                'model_providers.loopback.name="Mock"',
                "-c",
                f'model_providers.loopback.base_url="http://127.0.0.1:{port}/v1"',
                "-c",
                'model_providers.loopback.wire_api="responses"',
                "-c",
                "model_providers.loopback.requires_openai_auth=false",
                "-c",
                "model_providers.loopback.supports_websockets=false",
            )
        return await launch(*args, **kwargs)

    async def request(self, method, params=None, timeout=30):
        if method == "account/read":
            return {"userId": "mock-user", "account": {"type": "chatgpt"}}
        if method == "account/rateLimits/read":
            return {
                "ordinaryUsageAllowed": True,
                "rateLimits": {
                    "credits": {"hasCredits": False, "unlimited": False},
                    "primary": {"usedPercent": 1},
                },
            }
        if method in {"thread/start", "thread/resume"}:
            params = {**params, "modelProvider": "loopback"}
        result = await rpc(self, method, params, timeout)
        if method == "config/read":
            assert result["config"]["model_provider"] == "loopback"
            result["config"]["model_provider"] = "openai"
        if method in {"thread/start", "thread/resume"}:
            assert result["modelProvider"] == "loopback"
            result["modelProvider"] = "openai"
        return result

    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    monkeypatch.setattr(Stdio, "request", request)


@pytest.mark.skipif(not os.environ.get("MINECOMPANION_TEST_CODEX"), reason="CLI opt-in only")
async def test_official_cli_mock_responses(monkeypatch, tmp_path):
    executable = find_codex(os.environ["MINECOMPANION_TEST_CODEX"])
    assert executable
    provider = _LocalResponses()
    server = await asyncio.start_server(provider.respond, "127.0.0.1", 0)
    async with server:
        _local_only(monkeypatch, server.sockets[0].getsockname()[1])
        thread = None
        for _ in range(2):
            work = tmp_path / "workspace"
            tools = provider.tools = ArchitectTools("mock", work, request="Mock")
            events = []
            async with CodexClient(
                executable,
                work,
                profile=tmp_path / "profile",
                on_event=events.append,
            ) as client:
                model = (await client.status())["models"][0]
                result = await client.run(
                    "Mock",
                    model=model["id"],
                    effort=model["default"],
                    tools=tools.definitions(),
                    call_tool=tools.call,
                    thread_id=thread,
                    timeout=30,
                )
                process = client._rpc.process
            assert process.returncode is not None
            assert result["thread_id"]
            if thread:
                assert thread == result["thread_id"]
            thread = result["thread_id"]
            assert result["text"] == "Mock complete"
            assert result["tool_count"] == 3
            assert result["usage"]["totalTokens"] >= 9
            assert tools.submission and tools.submission.review["passed"]
            assert any(e["type"] == "tool/result" for e in events)
    assert len(provider.requests) == 8
    probe = json.dumps(provider.requests[1]["input"][-1])
    assert probe.count("undefined") == 5
    assert "No execution environment is selected" in probe
    assert not (work / "probe.txt").exists()
    for req in provider.requests:
        payload = json.dumps(req)
        assert str(Path.home()) not in payload
        assert str(tmp_path) not in payload
        assert "### `exec_command`" not in payload
        assert "### `view_image`" not in payload
    for request in (provider.requests[2], provider.requests[6]):
        assert "data:image/png;base64," in json.dumps(request["input"][-1])


@pytest.mark.skipif(not os.environ.get("MINECOMPANION_TEST_CODEX"), reason="CLI opt-in only")
async def test_official_cli_fresh_account_no_inference(tmp_path):
    """Use an empty, test-only profile. Never read the person's real login."""
    executable = find_codex(os.environ["MINECOMPANION_TEST_CODEX"])
    assert executable
    async with CodexClient(executable, tmp_path / "work", profile=tmp_path / "profile") as client:
        status = await client.status()
        assert status["version"].startswith("0.177.")
        assert status["models"] and not status["logged_in"] and status["limits"] is None
        process = client._rpc.process
    assert process.returncode is not None


@pytest.mark.skipif(not os.environ.get("MINECOMPANION_TEST_CODEX"), reason="CLI opt-in only")
async def test_official_cli_interrupt_mock_responses(monkeypatch, tmp_path):
    """The real server must accept turn/interrupt while waiting for a domain response."""
    executable = find_codex(os.environ["MINECOMPANION_TEST_CODEX"])
    assert executable
    work = tmp_path / "workspace"
    provider = _LocalResponses()
    provider.tools = ArchitectTools("fixture", work, request="Mock")
    waiting = asyncio.Event()

    async def hold_tool(name, args):
        waiting.set()
        await asyncio.sleep(60)
        pytest.fail("Cancelled calls cannot commit")

    server = await asyncio.start_server(provider.respond, "127.0.0.1", 0)
    async with server:
        _local_only(monkeypatch, server.sockets[0].getsockname()[1])
        async with CodexClient(executable, work, profile=tmp_path / "profile") as c:
            model = (await c.status())["models"][0]
            job = asyncio.create_task(
                c.run(
                    "Mock",
                    model=model["id"],
                    effort=model["default"],
                    tools=provider.tools.definitions(),
                    call_tool=hold_tool,
                    timeout=30,
                )
            )
            try:
                await asyncio.wait_for(waiting.wait(), 10)
                await c.interrupt()
                with pytest.raises(CodexError) as exc:
                    await job
                assert exc.value.code == "cancelled"
                assert c._rpc.process and c._rpc.process.returncode is None
                assert len(provider.requests) == 1 and not provider.tools.submission
            finally:
                if not job.done():
                    job.cancel()
                await asyncio.gather(job, return_exceptions=True)
