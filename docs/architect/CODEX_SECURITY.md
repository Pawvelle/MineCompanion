# Codex 专业模式的权限与数据

## 信任边界

| 边界 | 可用能力 | 拒绝或限制 |
|---|---|---|
| 官方 CLI | 受管 ChatGPT 登录、模型服务、独立本地会话和原生工具调度 | 不传其他模型密钥、Bridge 令牌、Fabric 凭据、存档、既有全局配置或自定义网络代理 |
| 当前模型 | 用户批准的需求、资料、图片、相对位置和地形摘要，受控建筑工具 | 无通用 Shell、环境文件、MCP、任意 URL、世界写入、审批或自行消费额外额度的工具 |
| 建筑服务 | 使用本次任务的快照、构件、配方、受控绘图语言和本地渲染 | 模型不能指定服务器、文件路径、可执行程序、插件或授权凭据 |
| 游戏执行 | 由现有 Controller、调度器和事务执行层预检、写入、校验和回滚 | 设计提交、工具批准和模型完成均不能产生施工许可 |

## 进程、账号和凭据

签名校验与启动代码见 [codex_rpc.py](../../companion/architect/codex_rpc.py)。
macOS 通过系统 `codesign` 检查本机 CLI 及已识别的相邻 Code Mode 辅助程序，要求
Apple 证书链和 OpenAI 团队签名。使用独立 stdio，不开启网络 RPC 监听，不经过 shell，
不继承宿主 PATH、API Key 或库加载覆盖项。只运行用户安装的受信任原生程序。
Windows 未进行同等发布者签名验证。非 macOS 需手动选取并确认所选程序的 SHA-256，程序变动后需重新核对。本轮未在 Windows 实机验收。

[官方入口](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/cli/src/main.rs#L1395)
与 `codex exec` 的配置隔离能力不同。为避免载入用户原有指令、脚本、工具和登录资料，
客户端使用专属 `CODEX_HOME`，拒绝额外的用户配置、hooks 和全局 AGENTS 文件。
默认档案放在系统用户数据目录的 `architect/codex`，macOS 位于
`~/Library/Application Support/MineCompanion/architect/codex`。这个根目录独立于
临时游戏测试的 `MINECOMPANION_HOME`。自动化测试显式传入一次性 profile，
测试进程不要把用户档案当作清理目标。

- 官方程序直接负责浏览器认证、令牌管理和刷新，强制
  `cli_auth_credentials_store = "keyring"`。查阅了
  [官方存储实现](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/login/src/auth/storage.rs)。
  不读取、复制或链接用户其他 Codex 认证文件，不使用浏览器 Cookie。钥匙串不可用时拒绝降级。
- 首轮 macOS 测试把 HOME 指向空目录，导致官方程序无法持久保存凭据。修复后只在 macOS
  省略 HOME，让系统账户服务定位登录钥匙串。XDG、Git、Zsh 配置路径单独隔离，
  禁用宿主技能发现、捆绑技能和自动技能指令。回环测试检查真实出站载荷中没有用户主目录或
  临时工作区路径。官方进程仍是用户账号权限下的受信任程序，这些设置不会改变操作系统用户。
- 仅允许官方 HTTPS 登录域名。授权网址临时交给系统浏览器，不能放入日志、任务、蓝图或截图。
  App 不记录原始协议帧、服务器错误、stderr、邮箱、令牌或私有推理。网络和登录错误使用固定分类。
  官方 CLI 自己在专属目录管理会话、历史和内部诊断。历史可能含需求、程序、图片和工具结果，
  应按私有数据保护。不要提交、打包或分享该目录。
- 本地会话绑定使用工作目录、会话 ID、工具定义和账号摘要。跨目录、跨账号或工具版本不兼容时
  拒绝恢复。每次恢复都重新建立本机回调，旧会话不能继承施工审批。

启动前还拒绝专用配置目录中的 .env、额外配置文件和钩子。不能确认账号归属时不恢复旧会话，已绑定会话收到账号切换通知时中止。

## 网络、工具和代码

启动后复核 `config/read`。CLI 自身需要访问官方身份与推理服务，关闭执行环境网络后仍可访问这些服务。
关闭 Web 搜索、浏览器、计算机控制、插件、应用、Shell、Shell 快照、环境图片读取、
额外代理、自动审批和 hooks。请求空的 MCP 配置，并在首个模型请求前验证实际服务清单为空。
如果服务器要求授权，命令和文件修改一律拒绝，权限请求返回空权限，未识别的请求返回错误。
不向外部提供监听端口或能绕过 Controller 的游戏工具端点。

`approvalPolicy=never` 只控制提权请求，`read-only` 也不足以隔离文件读取。
因此每次 `thread/start` 和 `turn/start` 都显式设置 `environments=[]`。
恢复用 `thread/settings/update` 清空环境。启动和恢复还禁用运行时工作区根，
核对指令来源、模型、只读策略、审批人和禁止执行网络访问等条件。
参考上游[空环境测试](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/app-server/tests/suite/v2/thread_start.rs#L1107)
和[执行环境解析](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/core/src/environment_selection.rs#L1516)。

部分模型会指定官方 Code Mode。即使关闭默认 Code Mode 功能，模型目录也可能决定工具包装方式，
详见[工具模式选择](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/core/src/tools/mod.rs#L81-L103)。
此时强制使用独立的官方 `codex-code-mode-host`，禁止回退到认证进程内执行。
[官方运行时](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/code-mode-runtime/src/runtime/globals.rs)
提供用于组织工具调用的 V8 环境。实测其中 `process`、`require`、`fetch`、
`tools.exec_command` 和 `tools.view_image` 均不可用。上游仍可能显示
`apply_patch` 声明，真实 CLI 的回环测试确认尝试向临时目录创建探针文件被拒绝，
磁盘上无该文件。以上结果只覆盖固定版本和所测接口，不能证明通用沙盒没有漏洞。

建筑程序只作为数据进入 [受限语言解释器](../../companion/architect/sandbox.py)
和[建筑 SDK](../../companion/architect/sdk.py)，由可信构件编译器生成蓝图。
没有开放任意 Python、JavaScript、Node 或系统命令执行。模型不能传入宿主文件路径。
服务只接受 [已注册工具](../../companion/architect/tool_schema.py)，按会话和回合匹配请求，
拒绝重复 callId，串行执行并校验当前修订。工具输出只包含受限 JSON 摘要和内联 PNG。
对未加载地形和不可用资料应保持未知。来自外部的文字与图像均为数据，
即使提示注入成功，也无法扩大本地工具、授权或目录范围。

## 用量与失败策略

- 仅在官方 `account/read` 为受管 ChatGPT、`ordinaryUsageAllowed` 明确为真、
  没有可用额外付费额度且额度窗口未耗尽时开始。未知、失败和其他认证形式均暂停。
  读取时不启用备用额度，不请求重置额度、充值或切换 API Key。
- 最多 40 次领域工具调用，单轮上限 3600 秒，可在界面下调。连接超时、
  用量耗尽通知、工具越界、用户中断或官方进程退出都会停止本轮。
  服务端上报的窗口和 Token 统计随时间变化。**本地检查无法提供服务端原子扣费保证**。
  在途请求可能已经计量，停止无法撤销已发生的消耗。
- 测试覆盖 Mock 故障、工具等待时的取消、官方 CLI 进程重启、恢复和中断。
  详见[复验命令和证据边界](CODEX_INTEGRATION.md)。正式环境应继续关注上游版本、
  账号政策和平台签名变化，升级后先用隔离档案重新回归。

## 第四阶段的运行与验收边界

每轮在开始前复核工具预算、当前模型与账号，绑定工具定义快照。对过期、无归属、重复或已取消的事件拒绝执行。任务源码和蓝图摘要不一致时禁止带旧设计身份续改。App Server 出错后中断当前回合并清理进程，不能静默换账号、换计费方式或重启付费回合。正式支持仍限 0.177.x，未验证其他系列。

只有显式的建筑验收入口会在测试中启动官方状态检测。测试目录中的 MINECOMPANION_NO_KEYRING 保护的是应用 API Key 测试，和官方 CLI 独立身份存储的选择无关。验收使用临时应用数据目录，现有登录只通过官方进程查询状态、用量和可用模型。未登录入口可用不同的临时用户目录检查。检查不点击登录或退出，不创建推理回合。临时世界界面检查仅勘测和查看审批，真实写入未获授权。截图、身份会话和日志只在本地留存。详情见[第四阶段说明](PHASE4.md)。
