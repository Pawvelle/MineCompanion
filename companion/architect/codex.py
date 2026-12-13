"""Optional local official Codex client, using the v2 App Server protocol."""

import asyncio
import hashlib
import re
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

from ..version import VERSION
from .codex_rpc import CodexError, Stdio, check_config, default_profile, find_codex, private_dir
from .codex_turn import CallTool, Turn, allowed_usage

__all__ = ["CodexClient", "CodexError", "find_codex"]


def _limits(data: dict) -> dict:
    raw = data.get("rateLimits")
    if not isinstance(raw, dict):
        raise CodexError("protocol", "无法读取本次订阅窗口，已暂停设计")
    result = {"ordinaryUsageAllowed": data.get("ordinaryUsageAllowed")}
    for key in ("primary", "secondary"):
        if (window := raw.get(key)) is not None:
            if (
                not isinstance(window, dict)
                or type(window.get("usedPercent")) is not int
                or window["usedPercent"] < 0
            ):
                raise CodexError("protocol", "订阅窗口数据异常，已暂停设计")
            result[key] = {
                k: window[k]
                for k in ("usedPercent", "windowDurationMins", "resetsAt")
                if type(window.get(k)) is int
            }
    for key in ("rateLimitReachedType", "spendControlReached"):
        result[key] = raw.get(key)
    credits = raw.get("credits")
    if not isinstance(credits, dict):
        credits = {}
    flags = (credits.get("hasCredits"), credits.get("unlimited"))
    result["extraCredits"] = any(flags) if all(type(f) is bool for f in flags) else None
    return result


def _login_failure(raw: object) -> str:
    text = str(raw).lower()
    for code, tokens in (
        ("keyring", ("keyring", "keychain", "credential", "persist", "storage", "saving")),
        ("cancelled", ("cancel", "shutdown", "shut down")),
        ("timeout", ("timed out", "timeout")),
        ("denied", ("denied", "permission", "not enabled", "not authorized", "workspace")),
        ("network", ("connect", "network", "transport", "sending", "certificate", "dns")),
        ("exchange", ("exchange", "oauth", "token", "401", "403")),
        ("callback", ("state", "callback", "authorization code")),
        ("account", ("account", "sign-in", "login failed")),
    ):
        if any(token in text for token in tokens):
            return code
    return "unknown"


class CodexClient:
    """One signed local subprocess per connection, one active login or turn."""

    def __init__(
        self,
        executable: str,
        workspace: Path,
        *,
        on_event: Callable[[dict], None] | None = None,
        profile: Path | None = None,
    ):
        self.executable = executable
        self.workspace = workspace
        self.profile = profile or default_profile()
        self.on_event = on_event
        self._rpc = Stdio(self._dispatch, self._failed)
        self._login_id = ""
        self._login: asyncio.Future | None = None
        self._handlers: set[asyncio.Task] = set()
        self.version = ""
        self._turn: Turn | None = None
        self._owner = ""
        self.login_error = ""

    async def __aenter__(self) -> "CodexClient":
        self.profile = private_dir(self.profile)
        self.workspace = private_dir(self.workspace)
        if (
            self.profile.is_relative_to(self.workspace)
            or self.workspace.is_relative_to(self.profile)
            or any((p / ".git").exists() for p in (self.workspace, *self.workspace.parents))
            or (self.workspace / ".codex").exists()
        ):
            raise CodexError("workspace", "请将任务、Codex 配置和源码仓库分别放在独立目录")
        try:
            await self._rpc.open(self.executable, self.profile, self.workspace)
            hello = await self._rpc.request(
                "initialize",
                {
                    "clientInfo": {
                        "name": "minecompanion_architect",
                        "title": "MineCompanion Architect",
                        "version": VERSION,
                    },
                    "capabilities": {"experimentalApi": True},
                },
            )
            match = re.match(
                r"minecompanion_architect/(\d+\.\d+\.\d+) ", str(hello.get("userAgent", ""))
            )
            if not match or not match[1].startswith("0.177."):
                raise CodexError("version", "请使用 Codex CLI 0.177.x，本机验证版本为 0.177.4")
            self.version = match[1]
            if hello.get("codexHome") != str(self.profile / "server"):
                raise CodexError("isolation", "无法验证独立 Codex 目录")
            await self._rpc.send({"method": "initialized"})
            check_config((await self._rpc.request("config/read", {}))["config"])
            return self
        except BaseException:
            await self._rpc.close()
            raise

    async def __aexit__(self, *_exc: object) -> None:
        try:
            await self.interrupt()
            with suppress(CodexError):
                await self.cancel_login()
        finally:
            try:
                await self._rpc.close()
            finally:
                for task in self._handlers:
                    task.cancel()
                await asyncio.gather(*self._handlers, return_exceptions=True)

    async def _account(self) -> str:
        result = await self._rpc.request("account/read", {"refreshToken": False})
        account = result.get("account") or {}
        if not isinstance(account, dict):
            raise CodexError("protocol", "账号状态无法识别，请重新检测连接")
        # Bind restored threads to this authenticated user without saving identity data.
        ident = str((result.get("userId"), account.get("email"), account.get("workspaceName")))
        self._owner = (
            hashlib.sha256(ident.encode()).hexdigest()
            if result.get("userId") or account.get("email")
            else ""
        )
        return account.get("type", "")

    async def _models(self) -> list[dict]:
        models = []
        cursor = None
        seen = set()
        for _ in range(8):
            result = await self._rpc.request("model/list", {"limit": 100, "cursor": cursor})
            items = result.get("data")
            if not isinstance(items, list) or len(items) > 100:
                raise CodexError("protocol", "Codex 模型目录格式不兼容，请核对程序版本")
            for item in items:
                if not isinstance(item, dict) or item.get("hidden"):
                    continue
                name = item.get("model")
                levels = item.get("supportedReasoningEfforts")
                modes = item.get("inputModalities")
                if (
                    not isinstance(name, str)
                    or not name
                    or name in seen
                    or not isinstance(levels, list)
                    or not isinstance(modes, list)
                ):
                    continue
                efforts = [
                    e["reasoningEffort"]
                    for e in levels
                    if isinstance(e, dict)
                    and isinstance(e.get("reasoningEffort"), str)
                    and e["reasoningEffort"]
                ]
                if not efforts:
                    continue
                seen.add(name)
                default = item.get("defaultReasoningEffort")
                models.append(
                    dict(
                        id=name,
                        efforts=efforts,
                        images="image" in modes,
                        default=default if default in efforts else efforts[0],
                    )
                )
            next_page = result.get("nextCursor")
            if not next_page:
                return models
            if not isinstance(next_page, str) or cursor == next_page:
                raise CodexError("protocol", "模型目录分页异常，请重新检测连接")
            cursor = next_page
        raise CodexError("protocol", "Codex 模型目录超出范围")

    async def status(self) -> dict:
        auth = await self._account()
        limits = None
        limits_error = ""
        if auth == "chatgpt":
            try:
                limits = _limits(
                    await self._rpc.request(
                        "account/rateLimits/read",
                        {
                            "supportsLunaReserve": False,
                            "excludeResetCreditDetails": True,
                        },
                        timeout=12,
                    )
                )
            except CodexError as exc:
                limits_error = exc.code
        return {
            "version": self.version,
            "logged_in": auth == "chatgpt",
            "auth_type": auth,
            "models": await self._models(),
            "limits": limits,
            "limits_error": limits_error,
        }

    async def login(self) -> str:
        """Return the one-time URL to the system browser only. Do not log it."""
        if self._turn or self._login or await self._account():
            raise CodexError("login", "已登录或正在登录，请先取消或退出")
        reply = await self._rpc.request("account/login/start", {"type": "chatgpt"})
        url = urlsplit(reply["authUrl"])
        if (
            reply.get("type") != "chatgpt"
            or url.scheme != "https"
            or url.netloc not in {"auth.openai.com", "chatgpt.com"}
        ):
            with suppress(CodexError):
                await self._rpc.request("account/login/cancel", {"loginId": reply["loginId"]}, 3)
            raise CodexError("login", "无法验证官方登录地址")
        self.login_error = ""
        self._login_id = reply["loginId"]
        self._login = asyncio.get_running_loop().create_future()
        return reply["authUrl"]

    async def wait_login(self, timeout: float = 300) -> bool:
        if not self._login:
            raise CodexError("login", "请先启动官方登录")
        try:
            ok = await asyncio.wait_for(asyncio.shield(self._login), timeout)
            self._login = None
            if ok and await self._account() != "chatgpt":
                self.login_error = "account"
                return False
            return ok
        except TimeoutError:
            await self.cancel_login()
            raise CodexError("timeout", "登录超时，请重新登录") from None

    async def cancel_login(self) -> None:
        if self._login:
            pending, self._login = self._login, None
            if not pending.done():
                pending.set_result(False)
                await self._rpc.request("account/login/cancel", {"loginId": self._login_id}, 3)

    async def logout(self) -> None:
        await self.interrupt()
        await self.cancel_login()
        await self._rpc.request("account/logout")

    def _failed(self, error: CodexError) -> None:
        if self._turn:
            self._turn.fail(error)
        if self._login and not self._login.done():
            self.login_error = "closed"
            self._login.set_result(False)

    def _dispatch(self, frame: dict) -> None:
        method, params = frame["method"], frame.get("params") or {}
        if method == "account/login/completed":
            if self._login and not self._login.done() and self._login_id == params.get("loginId"):
                ok = params.get("success") is True
                self.login_error = "" if ok else _login_failure(params.get("error"))
                self._login.set_result(ok)
        elif "id" in frame and (method != "item/tool/call" or self._turn is None):
            if len(self._handlers) >= 16:
                self._failed(CodexError("protocol", "Codex 服务请求过多"))
                return
            task = asyncio.create_task(self._decline(frame["id"], method))
            self._handlers.add(task)
            task.add_done_callback(self._handlers.discard)
        elif self._turn:
            self._turn.receive(frame)

    async def _decline(self, request_id: int | str, method: str) -> None:
        answers = {
            "item/commandExecution/requestApproval": {"decision": "decline"},
            "item/fileChange/requestApproval": {"decision": "decline"},
            "item/permissions/requestApproval": {"permissions": {}, "scope": "turn"},
            "mcpServer/elicitation/request": {"action": "decline"},
            "item/tool/requestUserInput": {"answers": {}},
        }
        if method in answers:
            reply = {"result": answers[method]}
            if self._turn:
                self._turn.emit(method, "本次请求未获授权")
        else:
            reply = {"error": {"code": -32601, "message": "Denied"}}
        with suppress(CodexError):
            await self._rpc.send({"id": request_id, **reply})

    async def interrupt(self) -> None:
        if turn := self._turn:
            turn.fail(CodexError("cancelled", "建筑设计已中断"))
            await turn.interrupt()

    async def _run(
        self,
        turn: Turn,
        prompt: str,
        model: str,
        effort: str,
        thread_id: str | None,
        image: bytes | None,
    ) -> dict:
        status = await self.status()
        if not status["logged_in"]:
            raise CodexError("auth", "请先在工作台登录官方 Codex 账号")
        if status["limits_error"] in {"network", "timeout", "auth", "denied"}:
            raise CodexError(status["limits_error"], "无法确认订阅额度，请检查网络和账号授权")
        if not allowed_usage(status["limits"]):
            raise CodexError("quota", "无法确认仅使用订阅额度，请检查用量和额外付费设置")
        choice = next((item for item in status["models"] if model == item["id"]), None)
        if not choice or effort not in choice["efforts"]:
            raise CodexError("model", "所选模型或推理强度不可用，请刷新模型列表")
        owner = self._owner
        if not owner or await self._account() != "chatgpt" or self._owner != owner:
            raise CodexError("auth", "账号已变化或无法核对，请确认登录状态后重新授权")
        turn.images = choice["images"]
        await turn.open(self.workspace, self.profile, model, thread_id, self._owner)
        return await turn.start(prompt, model, effort, image)

    async def run(
        self,
        prompt: str,
        *,
        model: str,
        effort: str,
        tools: list[dict],
        call_tool: CallTool,
        thread_id: str | None = None,
        timeout: float = 600,
        max_tools: int = 40,
        image: bytes | None = None,
    ) -> dict:
        if self._turn or self._login:
            raise CodexError("busy", "Codex 会话正在使用中")
        if not (0 < timeout <= 3600 and type(max_tools) is int and 1 <= max_tools <= 40):
            raise CodexError("budget", "请设置合理的时间和工具调用上限")
        if not prompt.strip() or len(prompt.encode()) > 128 * 1024:
            raise CodexError("prompt", "建筑需求为空或过长")
        self._turn = turn = Turn(self._rpc, self.on_event, tools, call_tool, max_tools)
        try:
            turn.worker = asyncio.create_task(
                self._run(turn, prompt, model, effort, thread_id, image)
            )
            return await asyncio.wait_for(turn.worker, timeout)
        except asyncio.CancelledError:
            if turn.failure:
                raise turn.failure from None
            raise
        except TimeoutError:
            raise CodexError("timeout", "Codex 建筑设计超时，已中断") from None
        except (AttributeError, TypeError, KeyError, IndexError):
            raise CodexError("protocol", "Codex 返回的回合数据不兼容，请检查程序版本") from None
        finally:
            self._turn = None
            await turn.interrupt()
