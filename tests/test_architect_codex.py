"""Deterministic mock App Server events. No user profile or network access."""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from companion.architect.codex import CodexClient, CodexError, find_codex
from companion.architect.codex_rpc import (
    _CONFIG,
    Stdio,
    _environment,
    check_config,
    private_dir,
    server_error,
)
from companion.architect.codex_turn import _data_url, _tool_result, allowed_usage
from companion.architect.tools import ArchitectTools

_OPTIONS = {
    "model": "fixture",
    "effort": "low",
    "tools": ArchitectTools.definitions(),
}
_MODEL = {
    "model": "fixture",
    "inputModalities": ["image", "text"],
    "defaultReasoningEffort": "low",
    "supportedReasoningEfforts": [{"reasoningEffort": "low"}],
}
_CALL = {
    "threadId": "thread1",
    "turnId": "turn1",
    "callId": "c1",
    "tool": "get_task_status",
    "arguments": {},
}


def _config():
    data = {"chatgpt_base_url": "https://chatgpt.com/backend-api/"}
    for name, value in _CONFIG.items():
        target = data
        *parents, field = name.split(".")
        for key in parents:
            target = target.setdefault(key, {})
        target[field] = value
    return data


class _MockAppServer:
    def __init__(self, client):
        self.client = client
        self.requests = []
        self.responses = []
        self.auth = "chatgpt"
        self.usage = {
            "ordinaryUsageAllowed": True,
            "rateLimits": {
                "primary": {"usedPercent": 20, "windowDurationMins": 300},
                "credits": {"hasCredits": False, "unlimited": False, "balance": "private"},
            },
        }
        self.start = asyncio.Event()
        self.config = _config()
        self.url = "https://auth.openai.com/oauth/authorize?state=never-log"
        self.mcp = []
        self.version = "0.177.4"

    async def open(self, *_):
        pass

    async def close(self):
        self.requests.append(("closed", None))

    def push(self, method, params, **extra):
        self.client._dispatch({"method": method, "params": params, **extra})

    async def send(self, frame):
        self.responses.append(frame)

    async def request(self, method, params=None, timeout=30):
        self.requests.append((method, params))
        if method == "initialize":
            assert params["capabilities"]["experimentalApi"]
            return {
                "userAgent": f"minecompanion_architect/{self.version} (mock)",
                "codexHome": str(self.client.profile / "server"),
            }
        if method == "config/read":
            return {"config": self.config}
        if method == "account/read":
            assert params["refreshToken"] is False
            return {"account": {"type": self.auth, "email": "private"} if self.auth else None}
        if method == "account/rateLimits/read":
            assert not params["supportsLunaReserve"]
            return self.usage
        if method == "account/login/start":
            assert params == {"type": "chatgpt"}
            return dict(type="chatgpt", loginId="L", authUrl=self.url)
        if method == "account/logout":
            self.auth = ""
        if method == "model/list":
            return {"data": [_MODEL]}
        if method in {"thread/start", "thread/resume"}:
            assert params["approvalPolicy"] == "never" and params["sandbox"] == "read-only"
            assert params["runtimeWorkspaceRoots"] == []
            if method == "thread/start":
                assert params["environments"] == []
                assert all(d["type"] == "function" for d in params["dynamicTools"])
            else:
                assert params["threadId"] == "thread1"
            return {
                **params,
                "thread": {"id": "thread1"},
                "sandbox": {"type": "readOnly", "networkAccess": False},
            }
        if method == "mcpServerStatus/list":
            return {"data": self.mcp}
        if method == "turn/start":
            assert params["environments"] == []
            self.start.set()
            return {"turn": {"id": "turn1"}}
        return {}


def _client(tmp_path, events=None):
    sink = events.append if events is not None else None
    client = CodexClient("mock", tmp_path / "work", profile=tmp_path / "config", on_event=sink)
    client._rpc = _MockAppServer(client)
    return client


@asynccontextmanager
async def _active(tmp_path, tools, events=None, **kwargs):
    async with _client(tmp_path, events) as c:
        job = asyncio.create_task(c.run("mock", **_OPTIONS, call_tool=tools, **kwargs))
        try:
            await asyncio.wait_for(c._rpc.start.wait(), 2)
            yield job, c, c._rpc
        finally:
            if not job.done():
                job.cancel()
            await asyncio.gather(job, return_exceptions=True)


def test_profile_env_is_allowlisted(tmp_path, monkeypatch):
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "MC_BRIDGE_TOKEN", "CODEX_HOME", "LD_PRELOAD"):
        monkeypatch.setenv(key, "host-secret")
    env = _environment(private_dir(tmp_path / "profile"))
    assert "host-secret" not in str(env)
    assert Path(env["CODEX_HOME"]).is_relative_to(tmp_path.resolve())
    (Path(env["CODEX_HOME"]) / "hooks.json").write_text("{}")
    with pytest.raises(CodexError, match="额外配置"):
        _environment(tmp_path / "profile")
    assert find_codex(str(tmp_path / "missing")) is None
    assert find_codex("codex") is None


@pytest.mark.parametrize(
    "override", ["mcp_servers", "hooks", "notify", "instructions", "openai_base_url"]
)
def test_config_rejects_extensions(override):
    with pytest.raises(CodexError, match="额外"):
        check_config({**_config(), override: {"untrusted": True}})


async def test_mock_incompatible_handshake_and_sandbox(tmp_path):
    client = _client(tmp_path)
    client._rpc.version = "0.100.0"
    with pytest.raises(CodexError, match="0.177"):
        async with client:
            pytest.fail()
    assert client._rpc.requests[-1][0] == "closed"
    client._rpc.version = "0.177.4"
    client._rpc.config["features"]["shell_tool"] = True
    with pytest.raises(CodexError, match="shell_tool"):
        async with client:
            pytest.fail()
    (tmp_path / "work" / ".git").mkdir()
    with pytest.raises(CodexError, match="独立目录"):
        async with client:
            pytest.fail()


async def test_mock_login_cancel_expiry_logout(tmp_path):
    events = []
    async with _client(tmp_path, events) as c:
        rpc = c._rpc
        rpc.auth = ""
        rpc.url = "https://auth.openai.com@attacker.example/"
        with pytest.raises(CodexError, match="登录地址"):
            await c.login()
        rpc.url = "https://auth.openai.com/?state=never-log"
        assert await c.login() == rpc.url
        rpc.push("account/login/completed", {"loginId": "other", "success": True})
        rpc.push(
            "account/login/completed",
            {
                "loginId": "L",
                "success": False,
                "error": "Failed to persist: never-log",
            },
        )
        assert not await c.wait_login() and c.login_error == "keyring"
        await c.login()
        with pytest.raises(CodexError, match="超时"):
            await c.wait_login(0.01)
        assert ("account/login/cancel", {"loginId": "L"}) in rpc.requests
        await c.login()
        rpc.auth = "chatgpt"
        rpc.push("account/login/completed", {"loginId": "L", "success": True})
        assert await c.wait_login()
        status = await c.status()
        assert allowed_usage(status["limits"])
        assert "private" not in str(status) and "never-log" not in str(events)
        await c.logout()
        assert not (await c.status())["logged_in"]


@pytest.mark.parametrize("condition", ["api", "loggedout", "unknown", "spent", "credits", "mcp"])
async def test_mock_no_turn_without_included_usage_or_isolation(tmp_path, condition):
    async with _client(tmp_path) as c:
        rpc = c._rpc
        if condition == "api":
            rpc.auth = "apiKey"
        if condition == "loggedout":
            rpc.auth = ""
        if condition == "unknown":
            rpc.usage["ordinaryUsageAllowed"] = None
        if condition == "spent":
            rpc.usage["rateLimits"]["primary"]["usedPercent"] = 100
        if condition == "credits":
            rpc.usage["rateLimits"]["credits"]["hasCredits"] = True
        if condition == "mcp":
            rpc.mcp = [{"name": "foreign"}]
        with pytest.raises(CodexError):
            await c.run("mock", **_OPTIONS, call_tool=AsyncMock())
        assert not rpc.start.is_set()


async def test_mock_denials_and_tool_failure(tmp_path):
    events = []
    tool = AsyncMock(side_effect=OSError("never-log"))
    async with _active(tmp_path, tool, events) as (job, _, rpc):
        for i, method in enumerate(
            (
                "item/commandExecution/requestApproval",
                "item/fileChange/requestApproval",
                "item/permissions/requestApproval",
                "account/chatgptAuthTokens/refresh",
            )
        ):
            rpc.push(method, {"secret": "never-log"}, id=i)
        rpc.push("item/reasoning/textDelta", {**_CALL, "delta": "never-log"})
        rpc.push("item/agentMessage/delta", {**_CALL, "delta": "public"})
        rpc.push("item/tool/call", _CALL, id=42)
        rpc.push(
            "turn/completed",
            {"threadId": "thread1", "turn": {"id": "turn1", "status": "completed"}},
        )
        assert (await job)["tool_count"] == 1
        replies = {r["id"]: r for r in rpc.responses if "id" in r}
        for i in (0, 1):
            assert replies[i]["result"] == {"decision": "decline"}
        assert replies[2]["result"]["permissions"] == {}
        assert "error" in replies[3]
        assert replies[42]["result"]["success"] is False
        assert "public" in str(events) and "never-log" not in str(events) + str(replies)
        tool.assert_awaited_once_with(_CALL["tool"], {})


@pytest.mark.parametrize(
    "patch",
    [
        {"threadId": "other"},
        {"turnId": "stale"},
        {"tool": "shell"},
        {"namespace": "external"},
        {"arguments": []},
    ],
)
async def test_mock_cross_scope_requests(tmp_path, patch):
    tool = AsyncMock()
    async with _active(tmp_path, tool) as (job, _, rpc):
        rpc.push("item/tool/call", {**_CALL, **patch}, id=42)
        with pytest.raises(CodexError) as error:
            await job
        assert error.value.code == "tools"
        tool.assert_not_awaited()


async def test_mock_limit_no_duplicate_calls_or_stale_resume(tmp_path):
    tool = AsyncMock(return_value={"ok": True})
    async with _active(tmp_path, tool, max_tools=1) as (job, _, rpc):
        rpc.push("item/tool/call", _CALL, id=42)
        rpc.push("item/tool/call", {**_CALL, "callId": "c2"}, id=43)
        with pytest.raises(CodexError, match="上限"):
            await job
        assert tool.await_count == 1
    async with _client(tmp_path) as c:
        c.workspace = tmp_path / "different"
        with pytest.raises(CodexError, match="不匹配"):
            await c.run("mock", **_OPTIONS, call_tool=tool, thread_id="thread1")
        assert not c._rpc.start.is_set()


@pytest.mark.parametrize("reason", ["cancelled", "quota", "timeout", "closed"])
async def test_mock_cancel_during_tool(tmp_path, reason):
    entered = asyncio.Event()
    stopped = asyncio.Event()

    async def tool(*args):
        entered.set()
        try:
            await asyncio.sleep(60)
        finally:
            stopped.set()

    timeout = 0.2 if reason == "timeout" else 5
    async with _active(tmp_path, tool, timeout=timeout) as (job, c, rpc):
        rpc.push("item/tool/call", _CALL, id=42)
        await asyncio.wait_for(entered.wait(), 1)
        if reason == "cancelled":
            await c.interrupt()
        if reason == "quota":
            rpc.push(
                "account/rateLimits/updated", {"rateLimits": {"primary": {"usedPercent": 100}}}
            )
        if reason == "closed":
            c._failed(CodexError("closed", "mock"))
        with pytest.raises(CodexError) as error:
            await job
        assert error.value.code == reason
        assert stopped.is_set()
        assert not any(r.get("id") == 42 for r in rpc.responses)
        assert ("turn/interrupt", {"threadId": "thread1", "turnId": "turn1"}) in rpc.requests


def test_no_remote_or_local_paths_in_images():
    with pytest.raises(ValueError):
        _tool_result({"ok": True, "_images": ["file:///secret"]}, True)
    with pytest.raises(CodexError):
        _data_url(b"not-image")
    assert _data_url(b"\xff\xd8\xfffixture").startswith("data:image/jpeg;base64,")
    assert len(_tool_result({"ok": True, "_images": ["bad"]}, False)["contentItems"]) == 1


@pytest.mark.parametrize(
    "detail,expected",
    [
        ("401", "auth"),
        ("429", "quota"),
        ("403", "denied"),
        ("stream disconnected", "network"),
        ("model", "model"),
    ],
)
def test_rpc_errors_do_not_echo_data(detail, expected):
    error = server_error({"message": detail + " never-log"}, "turn/start")
    assert error.code == expected and "never-log" not in str(error)


async def test_stdio_multiplex_reverse_replies_and_disconnect():
    calls = []
    errors = []
    rpc = Stdio(calls.append, errors.append)
    rpc.process = AsyncMock()
    rpc.process.stdout = asyncio.StreamReader()
    rpc.send = AsyncMock()
    rpc.reader = asyncio.create_task(rpc._read())
    first, second = [asyncio.create_task(rpc.request(x)) for x in ("one", "two")]
    await asyncio.sleep(0)
    for frame in (
        {"id": 2, "result": {"b": 2}},
        {"id": 1, "method": "item/tool/call", "params": {}},
        {"id": 1, "result": {"a": 1}},
    ):
        rpc.process.stdout.feed_data(json.dumps(frame).encode() + b"\n")
    assert await asyncio.gather(first, second) == [{"a": 1}, {"b": 2}]
    assert calls[0]["method"] == "item/tool/call"
    rpc.process.stdout.feed_eof()
    await rpc.reader
    assert errors[0].code == "closed" and not rpc.pending


def test_dotenv_rejected_before_startup(tmp_path):
    profile = private_dir(tmp_path / "profile")
    config = private_dir(profile / "server")
    (config / ".env").write_text("DUMMY=unexpected")
    with pytest.raises(CodexError, match="额外配置"):
        _environment(profile)


def test_file_trust_requires_explicit_pin_outside_macos(tmp_path, monkeypatch):
    from companion.architect import codex_rpc

    monkeypatch.setattr(codex_rpc.sys, "platform", "win32")
    file = tmp_path / "binary"
    file.write_bytes(b"fixture")
    pin = codex_rpc.fingerprint(str(file))
    codex_rpc.verify_trust(str(file), pin)
    file.write_bytes(b"other")
    with pytest.raises(CodexError):
        codex_rpc.verify_trust(str(file), pin)


@pytest.mark.parametrize("window", [None, {}, {"usedPercent": True}, {"usedPercent": -1}])
async def test_mock_unknown_subscription_window_never_starts_turn(tmp_path, window):
    async with _client(tmp_path) as c:
        rpc = c._rpc
        rpc.usage["rateLimits"]["primary"] = window
        with pytest.raises(CodexError):
            await c.run("mock", **_OPTIONS, call_tool=AsyncMock())
        assert not rpc.start.is_set()


async def test_mock_detect_account_change_before_creating_thread(tmp_path):
    async with _client(tmp_path) as c:
        rpc = c._rpc
        original = rpc.request

        async def switched(method, *args, **kwargs):
            if method == "account/read" and any(m == "model/list" for m, _ in rpc.requests):
                return {"userId": "new-user", "account": {"type": "chatgpt"}}
            return await original(method, *args, **kwargs)

        rpc.request = switched
        with pytest.raises(CodexError, match="账号") as error:
            await c.run("mock", **_OPTIONS, call_tool=AsyncMock())
        assert error.value.code == "auth" and not rpc.start.is_set()
        assert all(m != "thread/start" for m, _ in rpc.requests)


async def test_mock_revoked_ordinary_usage_interrupts_without_tool(tmp_path):
    tool = AsyncMock()
    async with _active(tmp_path, tool) as (job, _, rpc):
        rpc.push("account/rateLimits/updated", {"ordinaryUsageAllowed": False})
        rpc.push("item/tool/call", _CALL, id=42)
        with pytest.raises(CodexError) as exc:
            await job
        assert exc.value.code == "quota"
        tool.assert_not_awaited()


@pytest.mark.parametrize(
    "update",
    [
        {"ordinaryUsageAllowed": None},
        {"rateLimits": {"primary": {"usedPercent": -1}}},
        {"rateLimits": {"primary": {"usedPercent": True}}},
        {"rateLimits": {"primary": {}, "secondary": {"usedPercent": 5}}},
        {"rateLimits": {"primary": None, "secondary": None}},
        {"rateLimits": {"primary": {"usedPercent": 5}, "credits": {}}},
        {
            "rateLimits": {
                "limitId": "codex",
                "primary": None,
                "secondary": None,
                "credits": None,
                "spendControlReached": True,
            }
        },
    ],
)
async def test_mock_unknown_usage_update_stops_before_next_tool(tmp_path, update):
    tool = AsyncMock(return_value={"ok": True})
    async with _active(tmp_path, tool) as (job, _, rpc):
        rpc.push("account/rateLimits/updated", update)
        rpc.push("item/tool/call", _CALL, id=42)
        rpc.push(
            "turn/completed",
            {"threadId": "thread1", "turn": {"id": "turn1", "status": "completed"}},
        )
        with pytest.raises(CodexError) as exc:
            await job
        assert exc.value.code == "quota"
        tool.assert_not_awaited()
        assert ("turn/interrupt", {"threadId": "thread1", "turnId": "turn1"}) in rpc.requests


async def test_mock_valid_partial_usage_update_can_continue(tmp_path):
    tool = AsyncMock(return_value={"ok": True})
    async with _active(tmp_path, tool) as (job, _, rpc):
        # Real CLI 0.177.x serializes this notification without rate-limit headers.
        snapshot = {"limitId": "codex", "primary": None, "secondary": None, "credits": None}
        assert not allowed_usage({**snapshot, "ordinaryUsageAllowed": True, "extraCredits": False})
        rpc.push("account/rateLimits/updated", {"rateLimits": snapshot})
        rpc.push(
            "account/rateLimits/updated",
            {"rateLimits": {**snapshot, "secondary": {"usedPercent": 5}}},
        )
        rpc.push(
            "account/rateLimits/updated",
            {"rateLimits": {"primary": {"usedPercent": 21}, "secondary": None}},
        )
        rpc.push("item/tool/call", _CALL, id=42)
        rpc.push(
            "turn/completed",
            {"threadId": "thread1", "turn": {"id": "turn1", "status": "completed"}},
        )
        assert (await job)["tool_count"] == 1
        tool.assert_awaited_once()


async def test_bad_rpc_frame_cannot_alias_pending_integer(tmp_path):
    failed = []
    rpc = Stdio(lambda _: None, failed.append)
    rpc.send = AsyncMock()
    rpc.process = AsyncMock()
    rpc.process.stdout = asyncio.StreamReader()
    rpc.reader = asyncio.create_task(rpc._read())
    task = asyncio.create_task(rpc.request("first"))
    await asyncio.sleep(0)
    rpc.process.stdout.feed_data(b'{"id":true,"result":{"accepted":true}}\n')
    rpc.process.stdout.feed_eof()
    with pytest.raises(CodexError) as exc:
        await task
    await rpc.reader
    assert exc.value.code == "protocol" and failed and not rpc.pending
    assert server_error({"message": "keychain secret"}, "account/read").code == "keyring"


async def test_mock_model_catalog_ignores_unusable_or_duplicates(tmp_path):
    async with _client(tmp_path) as c:
        rpc = c._rpc
        original = rpc.request

        async def repeated(method, *args, **kwargs):
            if method == "model/list":
                return {"data": [_MODEL, {"hidden": True}, None, _MODEL, {"model": "b"}]}
            return await original(method, *args, **kwargs)

        rpc.request = repeated
        assert [item["id"] for item in (await c.status())["models"]] == ["fixture"]


@pytest.mark.parametrize("code", ["workspace", "internal", "timeout", "cancelled", "budget"])
async def test_mock_irrecoverable_tool_failure_ends_turn_without_retries(tmp_path, code):
    tool = AsyncMock(return_value={"ok": False, "code": code, "error": "mock"})
    async with _active(tmp_path, tool) as (job, _, rpc):
        rpc.push("item/tool/call", _CALL, id=41)
        rpc.push("item/tool/call", {**_CALL, "callId": "next"}, id=42)
        with pytest.raises(CodexError, match="任务记录") as failure:
            await job
        assert failure.value.code == code
        assert tool.await_count == 1
        assert ("turn/interrupt", {"threadId": "thread1", "turnId": "turn1"}) in rpc.requests
