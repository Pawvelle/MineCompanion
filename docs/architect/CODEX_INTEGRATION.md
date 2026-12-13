# Codex 专业模式

在「创造建筑」选择 Codex，点击「连接账号」或当前模型名，检测连接，登录自己的 ChatGPT 账号，选模型、推理强度、
单轮秒数和工具调用上限。系统浏览器只负责官方同意流程。日常设计、修改、预览和施工审批
都在 MineCompanion 中进行。没有安装 Codex 时仍可使用离线与 DeepSeek 路径。

## 本机接入条件

- 本轮实测 macOS Apple Silicon 的官方 CLI **0.177.4**。协议来自该程序导出的
  `codex app-server generate-json-schema --experimental --out <目录>`，并与
  [上游 rust-v0.177.4](https://github.com/openai/codex/tree/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs)
  交叉核对。动态工具和空环境选择仍属实验字段，因此仅接受 0.177.x，
  还会验证实际能力和生效配置。其他补丁版本、Windows x64 和 ARM64 尚未实机验证。
- 自动查找 ChatGPT、Codex、常见安装目录和 PATH。也可手动选择可信的原生程序。
  macOS 要求 OpenAI 开发者签名。Windows 选择原生 `.exe`，不能使用 `.cmd`。
  不下载 CLI，不修改 PATH，不打包或转发第三方运行程序。上游采用
  [Apache-2.0](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/LICENSE)。
- MineCompanion 采用 [App Server 官方登录](https://developers.openai.com/codex/app-server)
  和独立系统钥匙串条目。已有桌面登录的用户首次使用仍需单独授权。
  退出只调用本专用实例的 `account/logout`。退出不会删除已有设计和本地会话历史。
- [Sign in with ChatGPT](https://developers.openai.com/siwc) 的
  [开源项目 OAuth 动态注册](https://developers.openai.com/siwc/token-sharing-open-source)
  是另一种集成。该路径包含主机 ID、客户端注册、同意、令牌校验及刷新，
  并按[官方指南](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server)
  为 App Server 设置单独的 Responses 提供方。本工程没有注册或启用这条路径，
  也没有启用独立 API Key 收费路径。请勿将本机登录当成第三方应用授权凭证。

## 回合如何工作

[原生 Harness 的设计说明](https://developers.openai.com/blog/codex-as-a-platform)和
[协议指南](https://developers.openai.com/codex/app-server)给出了富客户端方案。
工作台需要双向工具调用、实时事件、取消和续接，因此由 Python asyncio 控制官方
stdio 子进程，无需额外 Node SDK、终端文本解析或 GUI 自动化。

| 步骤 | 实际行为 |
|---|---|
| 连接 | [codex_rpc.py](../../companion/architect/codex_rpc.py) 使用 `app-server --strict-config --listen stdio://`，每行一条 JSON。单独的读取任务按 ID 匹配响应，把服务器请求与通知分开。 |
| 身份与检测 | [codex.py](../../companion/architect/codex.py) 先发 `initialize`，报告 `minecompanion_architect`、产品名和项目版本。验版本及配置目录后发 `initialized`，再核对 `config/read`。 |
| 授权 | `account/read` 查状态。`account/login/start` 使用 `chatgpt`，浏览器打开官方地址，由官方进程接收回调。只接收匹配 loginId 的 `account/login/completed`，成功后再查状态。支持 `account/login/cancel` 及超时。 |
| 选型与用量 | 分页 `model/list`，由服务器提供模型名、推理强度和是否支持图片。每轮前读取 `account/rateLimits/read`。目录可能来自 CLI 内置数据，显示某个模型不代表有权调用。 |
| 开始 | [codex_turn.py](../../companion/architect/codex_turn.py) 创建持久 `thread/start`，附带与 [领域工具](../../companion/architect/tools.py) 相同的 JSON Schema。在 `turn/start` 前检查模型、权限、工作目录和 MCP 清单。 |
| 反馈 | 同一任务、账号和工具定义下用 `thread/resume` 恢复历史，再用 `thread/settings/update` 清空环境，提交新的 `turn/start`。每次生成或反馈发起一个原生回合。恢复失败会明确报错，不会自动另起一轮。尚无首轮记录时服务器可能没有可恢复的历史。 |
| 工具与图片 | 接收 `item/tool/call`，按 threadId、turnId 和 callId 核对，串行调用本会话的工具。响应沿原请求 ID 返回 `success` 及 `contentItems`。工具错误可由原生 Harness 处理。 |
| 进度 | 对外提供公开消息增量、计划变化、工具开始与结果、上下文压缩和回合状态。用量采用 `thread/tokenUsage/updated` 的 **线程累计值**，恢复后不能将每轮累计值相加。 |
| 停止 | 取消在途领域工具，发 `turn/interrupt`。尚未取到 turnId 或请求失败则关闭该连接。后台进程沿用项目的生命周期管理。 |
| 交付 | 只有 `turn/completed` 中状态为 `completed` 才结束推理流程。[CodexBackend](../../companion/architect/backends.py) 另查 `submit_blueprint` 的独立校验结果。缺少提交、修订没有实际改变方块或蓝图未通过检查都会阻止交付。施工仍需单独审批与真实回读。 |

支持图像的模型可收到用户批准的内联参考图，限 PNG、JPEG 或 WebP，最大 3 MiB。
渲染工具只接受领域层的内联 PNG。普通函数调用使用 `inputText` 和 `inputImage`。
实测此版本的 Code Mode 将两项合并为换行分隔的字符串，因此开发者指令要求分离
摘要和图片，调用 `image` 交回视觉内容。测试直接检查下一次模型请求的
`input_image`，防止模型只收到 Base64 文本。无视觉能力时保留文字和几何反馈。

## 验证与故障定位

1. `python -m pytest -q tests/test_architect_codex.py` 在内存中模拟协议事件，
   覆盖登录、拒绝请求、修订绑定、错误、超时、中断、并发响应和用量边界。
2. 将 `MINECOMPANION_TEST_CODEX` 设为受信任 CLI 的绝对路径，执行
   `python -m pytest -q tests/test_architect_codex_cli.py`。不设置该变量时这三项会跳过。
   实测新建独立空档案后官方 CLI 握手、未登录状态和模型目录读取通过。
   其余两项使用真实 CLI、临时档案及本机回环模拟 Responses。测试替身只在测试文件内把
   提供方指向回环端口并模拟已授权状态。两个回合各使用三次真实建筑工具，
   验证绘图、渲染、图片回传、蓝图提交和跨进程恢复。另一次在工具等待中实测中断。
   这些测试没有访问真实模型，不证明用户订阅、真实设计质量或游戏施工。
3. 第三阶段曾使用本机真实账号另行完成系统浏览器授权，已通过官方 `account/read` 与额度读取。
   真实模型设计、反馈与游戏施工的验收证据见[第三阶段报告](END_TO_END_VALIDATION.md)。
   在本机单独运行上述测试不会自动登录任何用户，不会发起付费推理。

如登录失败，`keyring` 对应系统钥匙串写入，`denied` 对应账号或工作区权限，
`network`、`exchange` 和 `callback` 分别指向网络、令牌交换和本地回调。
报错仅含固定分类。模型不可用时重新检测目录，额度未知时保持暂停。
如对话恢复失败，应打开同一版本任务，核对登录身份、目录和工具版本。

## 核对过的上游源码

- [App Server 的启动参数及配置加载](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/cli/src/main.rs#L1324-L1406)
  和 [v2 会话定义](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/app-server-protocol/src/protocol/v2/thread.rs)。
- [动态工具的直接及 Code Mode 测试](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/app-server/tests/suite/v2/dynamic_tools.rs)
  和 [从历史恢复工具的测试](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/core/tests/suite/sqlite_state.rs#L317)。
- [官方登录、账号和额度处理](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/app-server/src/request_processors/account_processor.rs)
  与 [v2 额度字段语义](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/app-server-protocol/src/protocol/v2/account.rs#L356-L388)。

另见[隔离和授权限制](CODEX_SECURITY.md)。

## 第四阶段稳定性复核

适配范围保持 0.177.x。第三阶段服务内部默认最多 96 次调用，而 App Server 回合最多 40 次。旧的 get_task_status 曾按前者报告剩余次数。本轮按玩家批准的上限统一计数，包含最后的 submit_blueprint。新设计交付最少需要编译、整体渲染和提交，勘测任务还需查询候选。低于这一下限或当前勘测世界不可写时，在推理前停止。实际修订往往还需要查询语法、读取旧稿及多视角检查，最低次数不能保证交付成功。

开始前会先复核历史程序和选定蓝图。会话内工具定义与参数校验使用同一份注册表快照。模型目录过滤不可用项并限制分页，在启动原生会话前再次核对账号。订阅窗口未知、账号切换、迟到或越权请求均不能触发新的建筑工具动作。工具参数错误可以在同一轮修正。工作区写入失败、内部错误、工具超时或取消时立即中断，避免重复调用不可用服务。恢复失败不自动另开计费回合。若需要变更工程代码，请先结束当前任务并重启应用，运行中的进程不支持热替换。

第四阶段的协议测试包括无用户配置的实签 CLI 握手、真实 App Server 与回环 Mock Responses 服务、恢复与取消。额度和账号切换等故障使用 [Mock App Server](../../tests/test_architect_codex.py) 验证。未调用真实模型。第三阶段的历史真实订阅结果不能证明第四阶段打包版推理通过。
