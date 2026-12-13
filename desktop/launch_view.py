"""Translate observed lifecycle and beacon state into one next step for the player."""

from dataclasses import dataclass
from pathlib import Path

from companion.controller import ControllerStatus

from .discovery import World
from .profiles import LauncherProfile


@dataclass(frozen=True)
class Overview:
    title: str
    hint: str
    game: str
    fix: str = ""
    page: int = 0


def brief(message: str) -> str:
    """Keep a full error in diagnostics while showing only the actionable part here."""
    first = message.strip().split("\n", 1)[0]
    if not first or first.startswith(("Traceback", "File ", "{")):
        return "操作未完成，请在日志中开启高级诊断。"
    if any(code in first.lower() for code in ("econnrefused", "connection refused")):
        return "连接被拒绝，请确认游戏或模型服务已开启。详情见日志。"
    if "timed out" in first.lower() or "etimedout" in first.lower():
        return "等待连接超时，请检查连接后重试。详情见日志。"
    if len(first) > 56 or "\n" in message:
        return first[:50] + "… 详情见日志。"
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
    game = world.message if manual else "已开放局域网" if world.port else "等待连接"
    if status.simulated:
        if status.game and status.lifecycle == "running":
            g = status.game
            action = g.action.name if g.action else "空闲"
            return Overview(
                "模拟伙伴已加入",
                f"模拟模式 · 生命 {g.health} · 饥饿 {g.food} · 任务 {action}",
                "模拟连接",
            )
        if status.lifecycle == "idle":
            return Overview("未连接", "模拟模式 · 不连接真实游戏", "模拟模式")
    if status.lifecycle == "stopping":
        return Overview("正在停止伙伴", "正在断开连接并释放本次启动的服务。", "正在退出")
    if status.lifecycle in {"starting", "running"}:
        if status.auth == "device_login":
            return Overview(
                "需要微软账号验证", "打开 Microsoft 登录页面，输入下方一次性代码。", "等待登录"
            )
        if status.lifecycle == "starting":
            if status.model == "loading":
                return Overview("正在加载模型", "准备好后，伙伴会自动加入你的世界。", game)
            return Overview("正在加入 Minecraft", "连接成功后即可在游戏里聊天。", "正在连接")
        if not joined:
            return Overview("正在重新连接", "请确认世界仍对局域网开放。", "连接中断")
        return Overview(
            "伙伴已加入世界", "回到 Minecraft，按 G 打开聊天，按 Y 快速发消息。", "已连接"
        )

    if bridge_error:
        return Overview("启动环境不完整", bridge_error, game, "查看运行日志", 1)
    if not files_ok and not preset and profile.provider == "local":
        return Overview(
            "还差一步", "下载推荐模型、导入已有文件，或选择在线服务。", game, "配置模型", 2
        )
    if not preset and profile.manual and not profile.owner_username:
        return Overview(
            "需要玩家名称", "请填写主玩家名，或切回自动发现。", "手动连接", "设置游戏连接", 3
        )
    if issue or status.error or status.lifecycle == "error":
        reason = issue or status.error or "请查看日志，确认游戏和模型状态。"
        return Overview("伙伴尚未连接", brief(reason), game)
    if not manual and not world.port:
        if world.reason == "lan":
            return Overview(
                "等待开放局域网", "在游戏里按 Esc，选择「对局域网开放」并确认。", "已进入世界"
            )
        if world.reason == "manual":
            return Overview("需要确认游戏连接", world.message, "等待确认", "设置游戏连接", 3)
        if world.reason == "menu":
            return Overview("等待进入世界", "进入单人世界后，按 Esc 对局域网开放。", "游戏已打开")
        return Overview(
            "等待 Minecraft", "进入单人世界，按 Esc 选择「对局域网开放」。", "尚未发现游戏"
        )
    hint = "启动伙伴后，在 Minecraft 中按 G 聊天。"
    if profile.provider != "local" and not preset:
        hint = "使用在线模型可能产生费用。启动后按 G 开始聊天。"
    return Overview("一切就绪", hint, game)


def model_name(path: str) -> str:
    return Path(path).stem.replace("-Q4_K_M", "  Q4_K_M")
