"""Private Codex App Server v2 stdio transport. Never persist wire frames or stderr."""

import asyncio
import hashlib
import json
import os
import shutil
import stat
import sys
from collections.abc import Callable
from contextlib import AsyncExitStack, suppress
from pathlib import Path

from ..paths import user_paths
from ..processes import managed_process

_MAC_CLI = (
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
)
_FEATURES_OFF = (
    "shell_tool shell_snapshot view_image plugins apps hooks skill_mcp_dependency_install "
    "multi_agent_v2 code_mode code_mode_only browser_use computer_use image_generation "
    "tool_suggest memories workspace_dependencies guardian_approval remote_plugin"
).split()
_CONFIG = {
    "approval_policy": "never",
    "sandbox_mode": "read-only",
    "cli_auth_credentials_store": "keyring",
    "web_search": "disabled",
    "agents.enabled": False,
    "features.code_mode_host.enabled": True,
    "features.code_mode_host.disable_in_process_fallback": True,
    "skills.bundled.enabled": False,
    "skills.include_instructions": False,
    "include_environment_context": False,
    "check_for_update_on_startup": False,
    "project_doc_max_bytes": 0,
    "analytics.enabled": False,
    "model_provider": "openai",
    "features.skip_host_skill_discovery": True,
    **{f"features.{key}": False for key in _FEATURES_OFF},
}
_MAX_FRAME = 8 * 1024 * 1024


class CodexError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def find_codex(path: str = "") -> str | None:
    """Resolve an explicitly trusted absolute path, or discover a local installation."""
    candidates = [
        _MAC_CLI,
        "/Applications/Codex.app/Contents/Resources/codex",
        "/opt/homebrew/bin/codex",
        "/usr/local/bin/codex",
        shutil.which("codex") or "",
    ]
    for name in [path] if path else candidates:
        candidate = Path(name).expanduser()
        if os.name == "nt" and candidate.suffix.lower() != ".exe":
            continue  # Never hand command arguments to cmd.exe.
        if candidate.is_absolute() and candidate.is_file() and os.access(candidate, os.X_OK):
            resolved = candidate.resolve()
            if sys.platform == "darwin" and resolved.parent.name == "bin":
                native = resolved.parent.parent / "CodexCLI.app/Contents/MacOS/codex"
                if resolved.name == "codex" and native.is_file():
                    return str(native.resolve())
            return str(resolved)
    return None


def fingerprint(binary: str) -> str:
    """Pin the chosen executable on platforms without the Apple signer check."""
    with Path(binary).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify_trust(binary: str, expected: str) -> None:
    if sys.platform != "darwin" and (not expected or fingerprint(binary) != expected):
        raise CodexError("signature", "请在 Codex 设置中选择并核对官方可执行文件")


def _mac_executables(cli: str) -> list[str]:
    # Mirror the upstream install-context layouts. Verify helpers as well as the CLI.
    directory = Path(cli).parent
    if directory.parts[-3:] == ("CodexCLI.app", "Contents", "MacOS"):
        directory = directory.parents[2] / "bin"
    helpers = [directory, directory.parent / "codex-resources", Path(cli).parent]
    paths = {root / "codex-code-mode-host" for root in helpers}
    return [cli, *(str(p) for p in paths if p.is_file())]


def default_profile() -> Path:
    # The test game can be disposable. Never put a logged-in account in its world directory.
    env = {k: v for k, v in os.environ.items() if k != "MINECOMPANION_HOME"}
    return user_paths(env=env).data / "architect" / "codex"


def private_dir(path: Path) -> Path:
    if not path.is_absolute() or path.is_symlink() or path.is_junction() or path == Path.home():
        raise CodexError("workspace", "Codex 需要独立的本机绝对目录")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        info = path.stat()
        if info.st_uid != os.getuid() or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise CodexError("workspace", "Codex 目录权限不安全")
    return path.resolve()


def _environment(profile: Path) -> dict[str, str]:
    home = private_dir(profile / "home")
    config = private_dir(profile / "server")
    if any(os.path.lexists(config / f) for f in (".env", "config.toml", "hooks.json", "AGENTS.md")):
        raise CodexError("isolation", "独立 Codex 目录含额外配置，请使用干净的专用目录")
    temp = private_dir(profile / "tmp")
    env = {
        "HOME": str(home),
        "CODEX_HOME": str(config),
        "TMPDIR": str(temp),
        "PATH": "/usr/bin:/bin",
        "LANG": "en_US.UTF-8",
    }
    if sys.platform == "darwin":
        # Security.framework must resolve the login keychain via the OS user.
        # Keep the Codex, XDG, Git and shell config roots independently isolated.
        env.pop("HOME")
        env.update(
            XDG_CONFIG_HOME=str(home),
            XDG_DATA_HOME=str(home),
            ZDOTDIR=str(home),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
        )
    if os.name == "nt":
        windows = os.environ["SystemRoot"]
        env.update(
            SystemRoot=windows,
            PATH=str(Path(windows) / "System32"),
            USERPROFILE=str(home),
            APPDATA=str(home),
            LOCALAPPDATA=str(home),
            TMP=str(temp),
            TEMP=str(temp),
        )
    return env


def check_config(config: dict) -> None:
    for key, expected in _CONFIG.items():
        value = config
        for part in key.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value != expected:
            raise CodexError("isolation", f"Codex 安全设置未生效（{key}）")
    if (
        any(
            config.get(k)
            for k in (
                "mcp_servers",
                "hooks",
                "notify",
                "openai_base_url",
                "model_instructions_file",
                "developer_instructions",
                "instructions",
            )
        )
        or config.get("chatgpt_base_url") != "https://chatgpt.com/backend-api/"
    ):
        raise CodexError("isolation", "检测到额外的 Codex 工具或网络配置")


def server_error(error: dict, method: str) -> CodexError:
    """Only expose known protocol categories. Raw server errors may contain secrets."""
    detail = str(error).lower()
    for keywords, code, message in (
        (
            ("keychain", "keyring", "persist_failed"),
            "keyring",
            "无法使用系统钥匙串，请先检查默认钥匙串并解锁",
        ),
        (("429", "usagelimit", "rate limit", "quota"), "quota", "Codex 额度或速率已达上限"),
        (("401", "unauthorized", "expired"), "auth", "Codex 登录已过期，请重新授权"),
        (("403", "forbidden", "permission"), "denied", "当前账号没有访问权限"),
        (("network", "timeout", "connection", "stream"), "network", "Codex 网络连接异常"),
        (("model",), "model", "当前账号或版本无法使用所选模型"),
    ):
        if any(keyword in detail for keyword in keywords):
            return CodexError(code, message)
    if method == "thread/resume":
        return CodexError("resume", "无法恢复原会话，请核对账号和本地会话记录")
    return CodexError("rpc", f"Codex 请求失败（{method}）")


class Stdio:
    """One reader owns stdout, including replies interleaved with server requests."""

    def __init__(self, dispatch: Callable[[dict], None], failed: Callable[[CodexError], None]):
        self.dispatch = dispatch
        self.failed = failed
        self.process: asyncio.subprocess.Process | None = None
        self.reader: asyncio.Task | None = None
        self.pending: dict[int, asyncio.Future] = {}
        self.seq = 0
        self._lifetime = AsyncExitStack()

    async def open(self, executable: str, profile: Path, cwd: Path) -> None:
        cli = find_codex(executable)
        if not cli:
            raise CodexError("missing", "未检测到本地官方 Codex 可执行文件")
        env = _environment(profile)
        if sys.platform == "darwin":
            verifier = await asyncio.create_subprocess_exec(
                "/usr/bin/codesign",
                "--verify",
                "--strict",
                '-R=anchor apple generic and certificate leaf[subject.OU] = "2DC432GLL2"',
                *_mac_executables(cli),
                env=env,
                cwd=cwd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                if await asyncio.wait_for(verifier.wait(), 15):
                    raise CodexError("signature", "请选择具有 OpenAI 签名的官方原生 Codex 程序")
            except TimeoutError:
                raise CodexError("signature", "Codex 签名校验超时，请检查安装后重试") from None
            finally:
                if verifier.returncode is None:
                    with suppress(ProcessLookupError):
                        verifier.kill()
                    await verifier.wait()
        options = [f"{key}={json.dumps(value)}" for key, value in _CONFIG.items()]
        options.append("mcp_servers={}")
        self.process = await self._lifetime.enter_async_context(
            managed_process(
                cli,
                "app-server",
                "--strict-config",
                "--listen",
                "stdio://",
                *(arg for option in options for arg in ("-c", option)),
                env=env,
                cwd=cwd,
                limit=_MAX_FRAME,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
        )
        self.reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        error = CodexError("closed", "Codex App Server 已退出，请检查安装、版本和钥匙串")
        try:
            while line := await self.process.stdout.readline():
                frame = json.loads(line)
                if not isinstance(frame, dict) or (
                    "id" in frame and type(frame["id"]) not in {int, str}
                ):
                    raise ValueError
                if "method" in frame:
                    if not isinstance(frame["method"], str) or not isinstance(
                        frame.get("params") or {}, dict
                    ):
                        raise ValueError
                    self.dispatch(frame)
                elif future := self.pending.get(frame.get("id")):
                    if not future.done():
                        future.set_result(frame)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OSError):
            error = CodexError("protocol", "Codex 返回了无法处理的协议数据")
        finally:
            for future in self.pending.values():
                if not future.done():
                    future.set_exception(error)
            self.failed(error)

    async def send(self, frame: dict) -> None:
        if not self.process or self.process.returncode is not None or self.reader.done():
            raise CodexError("closed", "Codex 连接不可用")
        data = json.dumps(frame, ensure_ascii=False, allow_nan=False).encode()
        if len(data) > _MAX_FRAME:
            raise CodexError("size", "Codex 请求超出大小限制")
        try:
            self.process.stdin.write(data + b"\n")
            await self.process.stdin.drain()
        except OSError:
            raise CodexError("closed", "Codex 连接已断开") from None

    async def request(self, method: str, params: dict | None = None, timeout: float = 30) -> dict:
        self.seq += 1
        seq = self.seq
        self.pending[seq] = future = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(timeout):
                frame = {"method": method, "id": seq}
                if params is not None:
                    frame["params"] = params
                await self.send(frame)
                reply = await future
        except TimeoutError:
            raise CodexError("timeout", f"Codex 超时（{method}）") from None
        finally:
            self.pending.pop(seq, None)
        if "error" in reply:
            raise server_error(reply["error"], method)
        if not isinstance(reply.get("result"), dict):
            raise CodexError("protocol", f"无法识别 Codex 响应（{method}）")
        return reply["result"]

    async def close(self) -> None:
        if p := self.process:
            try:
                p.stdin.close()
                with suppress(TimeoutError):
                    await asyncio.wait_for(p.wait(), 2)
            finally:
                try:
                    await self._lifetime.aclose()
                finally:
                    self.reader.cancel()
                    await asyncio.gather(self.reader, return_exceptions=True)
                    self.process = None
