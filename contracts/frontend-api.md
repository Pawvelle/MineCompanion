# 桌面 Controller 合同

生产对象为 `companion.controller.ApplicationController`，独立开发使用 `companion.mock_controller.MockController`。二者提供以下合同，Mock 会在连接后模拟已有跟随任务。窗口必须显示模拟标记。

| 方法 | 输入与输出 |
|---|---|
| `await start(config, *, connect_timeout=180)` | 输入已验证的 `companion.config.Settings`。排队启动后返回。重复启动或缺少端口、授权玩家时返回 ValueError。Mock 可省略 config。 |
| `await stop_agent()` | 清理随会话创建的后台任务、Bridge 和本地模型。可重复调用。 |
| `await cancel_task()` | 返回 SkillResult。会递增 generation 使在途旧决策失效。 |
| `get_status()` | 独立 ControllerStatus 快照。包括 lifecycle、model、auth、simulated、game、error。game 为 State 或 None。 |
| `get_inventory()` | 返回独立库存快照，列表元素包括 name、count。 |
| `get_logs()` | 最多 200 条内存日志。LogEntry 包含 time、kind、text、可空 player。 |
| `get_skills()` | 返回已注册技能描述、参数 Schema 和权限标记。 |
| `await wait_until_ready()` | 适合 CLI 和测试。等待首次连接、错误或主动停止。GUI 应通过状态刷新。 |

lifecycle 取 idle、starting、running、stopping、error。model 取 idle、loading、configured、ready、error。API 客户端组装后为 configured，成功完成实际请求后为 ready。auth 取 idle、connecting、device_login、connected。设备登录验证码只在交互终端或启动器临时显示，由单独的 device_prompt 回调传递；日志只给提示。重连期间 game.connected 为 false 或快照暂不可读。当前任务取 game.action，暂无动作时为 None。

界面用 `desktop.worker.ControllerWorker.submit(method, *args)` 调用这些方法，在 Qt 主线程用 QTimer 消费已完成 Future。禁止在界面线程等待未完成的 Future。关闭窗口前提交 stop_agent，完成后停止 worker。配置由 `load_settings` 合并，输入游戏和模型覆盖项。API Key 只通过环境变量或 Settings 的 SecretStr 传递。状态和日志不会返回配置对象、Bridge Token 或 Microsoft 验证码。

安装 `python -m pip install -r desktop/requirements.txt` 后启动 `python -m desktop.app --mock`。使用 `python -m desktop.app --config play.local.yaml` 可按预设配置走真实 Controller。完整的连接设置、库存布局和交互样式留给桌面模块实现。

## 建筑工作台

`desktop.architect.Workbench` 经同一 worker 调用 `Architect.prepare / place / revise / reopen`。
输入为建筑需求、尺寸及用户选择的资料，返回 `Project`。勘测只读。MockController 可在本地
预览和保存蓝图，不能勘测或写入世界。联网查询默认关闭，在线设计单次另行确认。

施工与撤回由专用确认框分别批准，后台调用 `Architect.run(project, approval, controls, rollback)`。
真实 `ApplicationController.architect_session(game)` 提供异步上下文管理器，借用唯一
`TaskScheduler` 槽。生存任务运行、启动中或已有施工时拒绝并行启动。退出上下文时关闭调度器。
UI 通过 `Controls.progress` 显示进度，用 `pause`、`cancel` 请求在批次边界停止。
关窗先等待当前施工或导出收尾，再关闭 worker。断线后不自动重放审批。

建筑档案仅保存在本机，界面不将其注入生存聊天、技能目录或模型记忆。建筑模型密钥按
用途、供应商和地址存储，不能放进项目、日志或前端状态。详见[架构说明](../docs/architect/ARCHITECTURE.md)。
