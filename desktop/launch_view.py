"""Translate observed lifecycle and beacon state into one next step for the player."""

from dataclasses import dataclass
from pathlib import Path

from companion.controller import ControllerStatus

from .discovery import WORLD_MESSAGES, World, world_message
from .i18n import caption, is_english, language
from .profiles import LauncherProfile


@dataclass(frozen=True)
class Overview:
    title: str
    hint: str
    game: str
    fix: str = ""
    page: int = 0


_MESSAGES = {
    "缺少 Node.js 22": "Node.js 22 is missing.",
    "缺少 Bridge 依赖，请检查 bridge/node_modules": "Missing packages. Check bridge/node_modules.",
    "请填写模型地址": "Enter the model service URL.",
    "model.base_url 不是有效的 API 地址": "Enter a valid API URL.",
    "model.base_url 必须是 HTTP(S) API 地址": "Enter an HTTP or HTTPS API URL.",
    "远程 API 地址需要 HTTPS": "Remote API URLs require HTTPS.",
    "在线模式需要 model.base_url、model.model 和 API Key": "Enter a URL, a model and an API key.",
    "在线模式需要有效的 model.base_url": "Enter a valid model service URL.",
    "在线模式需要 API Key": "Enter an API key for this online model.",
    "本地模型文件不存在": "Local model file not found.",
    "本地模型连接测试超时。": "The local model test timed out.",
    "请配置端口和授权玩家。": "Set the port and authorized player.",
    "机器人与授权玩家必须使用独立身份。": "Use separate accounts for the player and companion.",
    "后端仍在清理资源，请检查运行日志。": "Services are still shutting down. Check Logs.",
    "Agent 尚未运行。": "The companion isn’t running.",
    "游戏未确认取消。": "Minecraft has not confirmed the cancellation.",
    "请完成 Microsoft 设备登录。": "Complete Microsoft device sign-in.",
    "无法保存本地同行记忆。": "Couldn’t save companion memories on this device.",
    "已启动模拟会话。": "Mock session started.",
    "已连接世界。": "Connected to the world.",
    "启动或运行失败，请检查本地运行环境。": "The companion couldn’t run. Check your setup.",
    "Agent 遇到意外错误。": "The companion encountered an unexpected error.",
    "动作已停止": "Action stopped",
    "游戏面板尚未启动": "In-game panel inactive",
    "建筑任务正在占用游戏连接。": "Architect is using the game connection.",
    "Agent 已在启动或运行。": "The companion is already starting or running.",
    "首次连接正在从 npm 获取游戏组件 · Installing game components (27 MB)…": (
        "Installing game components from npm for the first time (27 MB)…"
    ),
    "模型响应超时": "The model timed out.",
    "模型服务连接失败": "Couldn’t connect to the model service.",
    "模型未返回有效的决策 JSON": "The model returned an invalid JSON decision.",
    "模型服务未完成决策": "The model service did not complete the decision.",
}


def message_text(message: str) -> str:
    """Translate recognized system messages only. Preserve unknown diagnostics verbatim."""
    if not is_english():
        return caption(message)
    if message.startswith("游戏面板已启用  ·  本机端口 ") and message.endswith("  ·  按 G 打开"):
        port = message.removeprefix("游戏面板已启用  ·  本机端口 ").removesuffix("  ·  按 G 打开")
        return f"In-game panel  ·  Port {port}  ·  Press G to open"
    provider, _, detail = message.partition(" ")
    if provider in {"Anthropic", "Gemini"}:
        if detail in _MESSAGES:
            return f"{provider} · {_MESSAGES[detail]}"
        if detail.startswith("模型返回 HTTP "):
            return provider + " " + detail.removeprefix("模型返回 ")
    if message.startswith("模型服务返回 HTTP "):
        return message.removeprefix("模型服务返回 ")
    if message.startswith("已加载 ") and message.endswith(" 并完成本地推理。"):
        name = message.removeprefix("已加载 ").removesuffix(" 并完成本地推理。")
        return f"Loaded {name} and completed local inference."
    if message.startswith("连接成功（") and message.endswith("ms）。"):
        name, sep, elapsed = message[5:-4].rpartition("，耗时 ")
        if sep and elapsed.isdecimal():
            return f"Connected to {name} in {elapsed} ms."
    return WORLD_MESSAGES.get(message) or _MESSAGES.get(message) or caption(message)


def brief(message: str) -> str:
    """Keep a full error in diagnostics while showing only the actionable part here."""
    message = message_text(message)
    first = message.strip().split("\n", 1)[0]
    if not first or first.startswith(("Traceback", "File ", "{")):
        return language(
            "操作未完成，请在日志中开启高级诊断。",
            "The operation failed. Turn on Diagnostics in Logs for details.",
        )
    if any(code in first.lower() for code in ("econnrefused", "connection refused")):
        return language(
            "连接被拒绝，请确认游戏或模型服务已开启。详情见日志。",
            "Connection refused. Check Minecraft or your model service. See Logs for details.",
        )
    if "timed out" in first.lower() or "etimedout" in first.lower():
        return language(
            "等待连接超时，请检查连接后重试。详情见日志。",
            "Connection timed out. Check your connection and retry. See Logs for details.",
        )
    limit = 112 if is_english() else 56
    if len(first) > limit or "\n" in message:
        return first[: limit - 6] + language("… 详情见日志。", "… See Logs for details.")
    return first


def overview(
    status: ControllerStatus,
    world: World,
    profile: LauncherProfile,
    *,
    files_ok: bool,
    preset: bool,
    issue: str,
    bridge_error: str,
) -> Overview:
    manual = profile.manual or preset
    joined = bool(status.game and status.game.connected)
    game = (
        world_message(world)
        if manual
        else language("已开放局域网", "Open to LAN")
        if world.port
        else language("等待连接", "Waiting to connect")
    )
    if status.simulated:
        if status.game and status.lifecycle == "running":
            g = status.game
            action = g.action.name if g.action else language("空闲", "Idle")
            return Overview(
                language("模拟伙伴已加入", "Mock companion joined"),
                language(
                    "模拟模式 · 生命 {} · 饥饿 {} · 任务 {}",
                    "Mock mode · Health {} · Food {} · Task {}",
                ).format(g.health, g.food, action),
                language("模拟连接", "Mock connection"),
            )
        if status.lifecycle == "idle":
            return Overview(
                language("未连接", "Disconnected"),
                language("模拟模式 · 不连接真实游戏", "Mock mode · No connection to Minecraft"),
                language("模拟模式", "Mock mode"),
            )
    if status.lifecycle == "stopping":
        return Overview(
            language("正在停止伙伴", "Stopping companion"),
            language(
                "正在断开连接并释放本次启动的服务。",
                "Disconnecting and closing services started for this session.",
            ),
            language("正在退出", "Disconnecting"),
        )
    if status.lifecycle in {"starting", "running"}:
        if status.auth == "device_login":
            return Overview(
                language("需要微软账号验证", "Sign in to Microsoft"),
                language(
                    "打开 Microsoft 登录页面，输入下方一次性代码。",
                    "Open Microsoft’s sign-in page and enter the one-time code below.",
                ),
                language("等待登录", "Waiting for sign-in"),
            )
        if status.lifecycle == "starting":
            if status.model == "loading":
                return Overview(
                    language("正在加载模型", "Loading model"),
                    language(
                        "准备好后，伙伴会自动加入你的世界。",
                        "Your companion will join your world automatically when ready.",
                    ),
                    game,
                )
            return Overview(
                language("正在加入 Minecraft", "Joining Minecraft"),
                language("连接成功后即可在游戏里聊天。", "You can chat in-game once connected."),
                language("正在连接", "Connecting"),
            )
        if not joined:
            return Overview(
                language("正在重新连接", "Reconnecting"),
                language(
                    "请确认世界仍对局域网开放。", "Check that the world is still open to LAN."
                ),
                language("连接中断", "Connection lost"),
            )
        return Overview(
            language("伙伴已加入世界", "Companion joined"),
            language(
                "回到 Minecraft，按 G 打开聊天，按 Y 快速发消息。",
                "In Minecraft, press G to open chat or Y to send a quick message.",
            ),
            language("已连接", "Connected"),
        )

    if bridge_error:
        return Overview(
            language("启动环境不完整", "Setup incomplete"),
            message_text(bridge_error),
            game,
            language("查看运行日志", "View logs"),
            1,
        )
    if not files_ok and not preset and profile.provider == "local":
        return Overview(
            language("还差一步", "One last step"),
            language(
                "下载推荐模型、导入已有文件，或选择在线服务。",
                "Download a model, import a file or choose an online provider.",
            ),
            game,
            language("配置模型", "Model settings"),
            2,
        )
    if not preset and profile.manual and not profile.owner_username:
        return Overview(
            language("需要玩家名称", "Username required"),
            language(
                "请填写主玩家名，或切回自动发现。",
                "Enter your Minecraft username or switch back to automatic discovery.",
            ),
            language("手动连接", "Manual connection"),
            language("设置游戏连接", "Set up connection"),
            3,
        )
    if issue or status.error or status.lifecycle == "error":
        reason = (
            issue
            or status.error
            or language(
                "请查看日志，确认游戏和模型状态。", "Check the game and model status in Logs."
            )
        )
        return Overview(language("伙伴尚未连接", "Companion disconnected"), brief(reason), game)
    if not manual and not world.port:
        if world.reason == "lan":
            return Overview(
                language("等待开放局域网", "Waiting for LAN"),
                language(
                    "在游戏里按 Esc，选择「对局域网开放」并确认。",
                    "In Minecraft, press Esc, select Open to LAN and confirm.",
                ),
                language("已进入世界", "In a world"),
            )
        if world.reason == "manual":
            return Overview(
                language("需要确认游戏连接", "Check game connection"),
                world_message(world),
                language("等待确认", "Awaiting confirmation"),
                language("设置游戏连接", "Set up connection"),
                3,
            )
        if world.reason == "menu":
            return Overview(
                language("等待进入世界", "Waiting for a world"),
                language(
                    "进入单人世界后，按 Esc 对局域网开放。",
                    "Enter a single-player world, press Esc and select Open to LAN.",
                ),
                language("游戏已打开", "Game running"),
            )
        return Overview(
            language("等待 Minecraft", "Waiting for Minecraft"),
            language(
                "进入单人世界，按 Esc 选择「对局域网开放」。",
                "Enter a single-player world, press Esc and select Open to LAN.",
            ),
            language("尚未发现游戏", "Game not detected"),
        )
    hint = language(
        "启动伙伴后，在 Minecraft 中按 G 聊天。",
        "Start your companion, then press G in Minecraft to chat.",
    )
    if profile.provider != "local" and not preset:
        hint = language(
            "使用在线模型可能产生费用。启动后按 G 开始聊天。",
            "Online models may incur charges. Press G in Minecraft to chat after startup.",
        )
    return Overview(language("一切就绪", "Ready to start"), hint, game)


def model_name(path: str) -> str:
    return Path(path).stem.replace("-Q4_K_M", "  Q4_K_M")
