# v0.1 验收记录

设备为 Apple Silicon macOS。开发环境为独立 Conda 环境 `minecompanion`。

| 组件 | 实际检查结果 |
|---|---|
| Conda / Python | Conda 26.9.4，目标环境 Python 3.12.16。 |
| Node.js / npm | 22.23.5 / 10.9.9，使用 `npm ci` 安装锁定的依赖树。 |
| Mineflayer / Pathfinder | 4.39.0 / 2.4.5。 |
| minecraft-data / minecraft-protocol | 3.119.0 / 1.68.0，Vanilla 26.1 正式版数据声明协议 775。 |
| Minecraft / Java | Prism 实例配置为 Vanilla 26.1。本机检测到 Temurin 25.0.3 ARM64。游戏联调待完成。 |
| Windows | Conda 已求解 Windows x64 和 ARM64 环境，pip 已解析两者的 Python 3.12 二进制依赖。Windows 安装及运行仍待实机测试。 |
| llama.cpp | 官方 b13065 ARM64 构建，已校验下载包并检测到 Apple M4 Metal 设备。 |

## Mock、在线 API 替身和 Bridge 协议

运行 `MC_TEST_BRIDGE=1 python -m pytest --cov=companion --cov=main --cov-fail-under=60` 验证 Python Agent、事件并发、技能权控、跟随状态、停止、持久化和错误反馈。API 模式对本机 HTTP 替身验证鉴权、Schema 拒绝后的 JSON 回退、统一 Decision、超时及错误。未调用付费 API。真实 Node Bridge 使用本机受控 TCP 端点验证连接断开和自动重试，另验证回环认证、状态、动作幂等、取消先到以及事件序号。受控端点只接受并断开 TCP 连接，游戏登录和玩家动作在 LAN 阶段验证。

30 项测试全部通过。核心包 `companion` 行覆盖率 83.53%，计入 `main.py` 后为 76.62%。Ruff、Node 语法检查和 pip 依赖检查均通过。

生产源码 Python 1,070 行、JavaScript 234 行，Python 占 82.06%。计入脚本与测试后，Python 占 87.61%。按非空且非整行注释的源码行计数。直接引用第三方源码 0 行。

## 真实模型

运行 `python -m scripts.check_local_model`。该命令加载 GGUF 并走生产提示词、Local Provider、Decision Schema 和技能注册表，游戏侧使用 MockBridge。逐条检查中文交流、跟随、跟随期间聊天、状态报告、模型选择停止和恢复跟随。

`Qwen3.5-4B-Q4_K_M.gguf` 实际大小为 3,032,091,584 字节，SHA-256 为 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`。六个场景均通过。首轮推理曾生成字符串形式的 `"null"`，将工具限定为已注册名称或 JSON null 后复测通过。状态查询回复中坐标、生命和饥饿来自 MockBridge 快照。

## Minecraft 真实 LAN

本轮没有可供联调的开放世界。登录、spawn、游戏内中文聊天、移动、跳跃、持续跟随、实际取消与掉线后成功重连均待验收，26.1 保留为开发目标。

1. 在 Vanilla 26.1 原版客户端打开独立测试世界，记录 LAN 端口及授权玩家用户名。用 `python main.py --probe --port <端口> --bot-username <机器人账号>` 验证独立角色登录、spawn、版本和快照。
2. 用 `python main.py --edition full --port <端口> --owner <玩家名> --bot-username <机器人账号>` 开始端到端测试。按 README 顺序输入中文；请同时观察状态、持久跟随、单格地形跳跃、停止和恢复移动。
3. 在跟随期间让房主继续询问状态。用授权与非授权账号各发一次停止指令，观察权限与停止情况。使连接短暂中断并在同一 LAN 端口恢复后，验证重连及旧目标是否已释放。若重新开放世界后端口改变，用新端口重启 Agent。
