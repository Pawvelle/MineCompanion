package com.minecompanion.client.core;

/**
 * Translates backend API v1 error codes and transport states into natural Chinese UI copy.
 */
public final class ErrorLocalizer {
    private ErrorLocalizer() {}

    public static String localizeApiError(int httpStatus, String errorCode) {
        if (errorCode != null) {
            return switch (errorCode) {
                case "unauthorized" -> "连接凭证已失效或权限不匹配，请重新选择或刷新本机凭证。";
                case "invalid_host_or_origin" -> "客户端安全校验未通过，仅允许本机回环连接。";
                case "session_changed" -> "智能体服务会话已刷新，正在同步最新状态。";
                case "id_conflict" -> "命令编号冲突，请稍后重新发送。";
                case "nothing_to_resume" -> "当前没有可继续的暂停任务。";
                case "queue_full" -> "消息队列已满，请等智能体处理完当前指令后再发。";
                case "too_many_subscriptions" -> "连接订阅数已达上限，请关闭多余客户端连接后重试。";
                case "agent_unavailable" -> "智能体核心尚未就绪，请等待后端完成游戏连接。";
                case "invalid_text" -> "消息不能为空，且长度不能超过 512 个字符。";
                case "invalid_config" -> "设置参数超出允许范围（最大步数 1–30，进食阈值 1–19）。";
                case "invalid_cursor" -> "事件同步游标无效，正在重新获取完整快照。";
                case "invalid_json", "invalid_command", "expected_json" -> "请求格式不被后端接受，请检查客户端版本。";
                default -> "服务端返回异常（HTTP " + httpStatus + "），请稍后重试。";
            };
        }
        return switch (httpStatus) {
            case 401 -> "连接凭证可能已失效，请检查最新 .local 凭证文件。";
            case 403 -> "本机连接校验被拒绝（403）。";
            case 413 -> "消息体超出后端限制（8192 字节）。";
            case 429 -> "请求过于频繁或队列已满，请稍后再试。";
            case 503 -> "智能体服务暂时不可用，请确认后端运行正常。";
            default -> "请求失败（HTTP " + httpStatus + "），请检查后端运行状态。";
        };
    }

    public static String localizeTransportFailure(String detail) {
        if (detail != null && detail.toLowerCase().contains("timed out")) {
            return "等待后端响应超时，请检查 MineCompanion Python 服务是否仍在运行。";
        }
        return "无法连接到 MineCompanion 后端，请确认 Python 服务已启动并生成了最新凭证。";
    }

    public static String localizeCredentialMissing() {
        return "未找到有效的 .local/client-v1-*.json 凭证文件，请先使用 --client-port 0 启动后端，或在设置中手动选择。";
    }

    public static String localizeLifecycle(String lifecycle) {
        if (lifecycle == null) {
            return "未知";
        }
        return switch (lifecycle) {
            case "idle" -> "空闲";
            case "starting" -> "启动中";
            case "running" -> "运行中";
            case "stopping" -> "停止中";
            case "error" -> "异常";
            default -> lifecycle;
        };
    }

    public static String localizeModel(String model) {
        if (model == null) {
            return "未知";
        }
        return switch (model) {
            case "idle" -> "未加载";
            case "loading" -> "加载中";
            case "configured" -> "已配置";
            case "ready" -> "就绪";
            case "error" -> "异常";
            default -> model;
        };
    }

    public static String localizeAuth(String auth) {
        if (auth == null) {
            return "未知";
        }
        return switch (auth) {
            case "idle" -> "未登录";
            case "connecting" -> "连接中";
            case "device_login" -> "等待设备登录";
            case "connected" -> "已认证";
            default -> auth;
        };
    }

    public static String localizeDimension(String dimension) {
        if (dimension == null || dimension.isBlank()) {
            return "未知";
        }
        String normalized = dimension.replace("minecraft:", "");
        return switch (normalized) {
            case "overworld" -> "主世界";
            case "the_nether", "nether" -> "下界";
            case "the_end", "end" -> "末地";
            default -> dimension;
        };
    }

    public static String localizeTaskStatus(String status) {
        if (status == null || status.isBlank()) {
            return "空闲";
        }
        return switch (status) {
            case "idle" -> "空闲";
            case "planning" -> "规划中";
            case "executing" -> "执行中";
            case "running" -> "运行中";
            case "paused" -> "已暂停";
            case "waiting_for_player" -> "等待玩家协助";
            case "completed" -> "已完成";
            case "failed" -> "已失败";
            case "cancelled" -> "已取消";
            default -> status;
        };
    }

    public static String localizeHelpKind(String kind) {
        if (kind == null) {
            return "请求协助";
        }
        return switch (kind) {
            case "tool" -> "需要工具";
            case "materials" -> "缺少材料";
            case "mine" -> "需要矿洞位置";
            case "route" -> "需要引路";
            case "player" -> "需要玩家协助";
            case "safety" -> "存在危险，等待处理";
            default -> "请求协助";
        };
    }
}
