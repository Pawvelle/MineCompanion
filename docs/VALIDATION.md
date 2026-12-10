# v0.1 验收记录

设备为 Apple Silicon macOS。开发环境为独立 Conda 环境 `minecompanion`。

| 组件 | 实际检查结果 |
|---|---|
| Conda / Python | Conda 26.9.4，目标环境 Python 3.12.16。 |
| Node.js / npm | 22.23.5 / 10.9.9，使用 `npm ci` 安装锁定的依赖树。 |
| Mineflayer / Pathfinder | 4.39.0 / 2.4.5。 |
| minecraft-data / minecraft-protocol | 3.119.0 / 1.68.0，Vanilla 26.1 正式版数据声明协议 775。 |
| Minecraft / Java | Prism Vanilla 26.1 的实际 LAN 世界，Temurin 25.0.3 ARM64。已完成下述联调。 |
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

2026-12-08 在 Apple Silicon macOS 上连接了玩家开放的 Vanilla 26.1 世界。服务端状态返回协议 775，直连端口为 `127.0.0.1:25565`。使用世界接受的独立 LAN 测试身份，另由临时客户端通过原生游戏聊天发指令并移动。模型使用 Full 版的本地 Qwen3.5。

| 检查 | 实测结果 |
|---|---|
| 登录和生成 | `MineCompanion` 成为独立玩家。Bridge 读到坐标、生命 20、饥饿 20 和库存。 |
| 中文聊天 | 临时客户端收到本地模型生成的「你好，我是 MineCompanion！」。Prism 客户端也记录了相同聊天广播。 |
| 跟随与状态 | 「过来陪我走走」触发 `follow`。目标移动后，机器人从 `(0.5, -60, -3.5)` 移到约 `(18.4, -60, 6.3)`。跟随期间询问位置，机器人回复了实际坐标和运行中的任务。 |
| 停止与恢复 | 停止指令令动作变为 `cancelled`。测试角色继续走约 7.6 格时，机器人原地位移小于 0.25 格。「继续跟着我」创建新动作并恢复移动。另用非快捷措辞验证模型选择了 `stop`。 |
| 基础跳跃 | 底层探针控制 `MineCompanion` 跳跃，独立客户端接收到服务端广播的坐标，高度从 `-60` 升至约 `-58.75`，随后落回原处。 |
| 自动重连 | 仅中断探针的 TCP 连接，Bridge 报告断线，随后以新会话重进同一世界并重新读到游戏状态。 |

本次覆盖基础跳跃。跟随跨障碍、Microsoft 设备登录及 Windows 实机仍待验证。

### 手动复测

1. 在 Vanilla 26.1 原版客户端打开独立测试世界，记录 LAN 端口及授权玩家用户名。用 `python main.py --probe --port <端口> --bot-username <机器人账号>` 验证独立角色登录、spawn、版本和快照。
2. 用 `python main.py --edition full --port <端口> --owner <玩家名> --bot-username <机器人账号>` 开始端到端测试。按 README 顺序输入中文；请同时观察状态、持久跟随、单格地形跳跃、停止和恢复移动。
3. 在跟随期间让房主继续询问状态。用授权与非授权账号各发一次停止指令，观察权限与停止情况。使连接短暂中断并在同一 LAN 端口恢复后，验证重连及旧目标是否已释放。若重新开放世界后端口改变，用新端口重启 Agent。

## Phase 2 架构回归

Phase 2 在本地 `feature/architecture` 开发，使用 macOS ARM64、Python 3.12.16、Node 22.23.5。上节记录属于 v0.1。下表是架构阶段的自动化与环境结果，最终 LAN 回归见后续交接验收。

| 检查 | 实际结果 |
|---|---|
| 原有基线 | 架构调整前 30 项 pytest 通过，核心 Python 行覆盖率 83.53%。 |
| Phase 2 自动化 | 39 项 pytest 与 4 项 Node 测试通过，核心 Python 行覆盖率 86.03%。覆盖 Controller 生命周期、桌面 Mock、导航、权限、取消、超时、注册、PR 修改路径及真实 Bridge 的断线 HTTP 合同测试。 |
| 工具检查 | Ruff、格式检查、Node 源码语法检查及 pip check 通过。 |
| 源码占比 | 生产 Python 1,581 行、JavaScript 380 行，Python 占 80.62%。包含脚本与测试后为 84.98%。排除空行、整行注释、依赖和生成物，直接复制第三方源码 0 行。 |
| 本地模型 | 实际 Qwen3.5 与 llama.cpp 完成七个场景，包括识别导航坐标。游戏侧为 MockBridge。 |
| 在线 Provider | 保留本机 HTTP 替身测试，实际外部服务待验证，未调用付费 API。 |
| macOS 桌面 | 安装 PySide6 Essentials / shiboken6 6.11.1，验证窗口入口及模拟连接、停止、断开、关闭。 |
| Windows x64 / ARM64 | 两个架构的 Conda 核心版本已有求解记录，Phase 2 下载验证两者的 PySide6 Essentials 和 shiboken6 二进制包。实际安装和运行仍待验证。 |
| 开源插件 | 查阅固定源码版本及许可证，除既有 Mineflayer 与 Pathfinder 外的候选尚未纳入依赖或实测。 |

代码、测试与复现方式见 [开发文档](DEVELOPMENT.md)。项目集成与真实游戏验收分开记录。

## Phase 2 最终交接验收

在 macOS 上实际连接了玩家开放的 Vanilla Java 26.1 测试世界，端口 `25565`。用该世界接受的独立 LAN 测试身份及本地 Qwen 驱动真实 Controller 和 Bridge。没有调用外部模型 API。

| 检查 | 实际结果 |
|---|---|
| 聊天、跟随、停止、查询 | 测试客户端收到原生中文聊天回复。跟随时机器人从 X 45.5 移至约 X 57.4。查询回复来自游戏快照。取消后测试客户端继续移动约 7.6 格，机器人停在原位，随后可恢复跟随。 |
| 断线重连 | 仅中断独立探针的连接。Bridge 先报告断线，再以新会话重进同一世界并读取状态。 |
| `navigate_to` | 到达目标方块 `(69, -60, 6)`，Bridge 返回实际位置。另实测行进中取消并静止，以及不可达目标触发动作超时。 |
| 库存 | 实际状态从空库存变为捡起一枚自然生成的鸡蛋，查询回报 `egg×1`。 |
| 环境感知 | 真实快照读到附近实体、位置及距离。测试区域没有匹配资源，返回空列表，与独立客户端扫描一致。命中资源和危险标记通过 Node 固定样本测试，真实命中场景待测。 |
| 多步执行 | 本地模型将一条自然语言指令拆成两次真实导航。先确认 X 72 到达，再导航到 X 75，两个动作均由 Bridge 记录为成功。 |
| 桌面 | 同一 PySide6 窗口分别用 MockController 和真实 Application Controller 验证启动、状态读取、停止跟随、断开和退出清理。真实会话使用房主作为授权玩家。 |
| 并行开发 | 从两个干净源码副本分别运行前端 Mock 测试与集成导航和 Node 测试。前端副本无需 Node 或本地模型，集成副本仅安装锁定的 Bridge 依赖。两人开发和单测可在各自模块内完成，生产注册清单由负责人审核并接入。 |

交接结论为通过。本提交作为团队 develop 基线发布，组员从远程 develop 的该提交检出个人功能分支。独立官方服务器 Test Mode 尚未部署。无游戏客户端的组员可以先独立运行 Mock，也可在有权限访问且接受该独立测试身份的现有 LAN 上运行 Python/Node 测试客户端。后者需要房主开服，当前不能作为组员独立自测的常驻服务。

最终 39 项 pytest、5 项 Node 测试通过，核心 Python 行覆盖率 86.04%，生产源码 Python 占 80.65%。Ruff 与 Node 语法检查通过。Windows 实机、Microsoft 认证、真实在线 API、候选插件与真实资源命中仍待验证。

## Agent Core 阶段验证（feature/agent）

`feature/agent` 分支完成了第一轮架构建设与第二轮能力强化。下列结果严格区分自动化模拟测试、真实本地模型回环测试与待联调的真实 Minecraft LAN 测试：

| 验证层级 | 范围与条件 | 实际结果 |
|---|---|---|
| **自动化模拟测试** | `pytest --cov=companion --cov-fail-under=60 -q`（Mock 游戏与协议替身技能）；`ruff check .`；`node --check`；`node --test tests/node/actions.test.cjs`；`scripts/check_paths.py lead` | 全部新旧单元测试通过，覆盖 `mcdata` 26.1 加载、`ItemGoal` 批处理求解、`ExecutionVerifier`、`ContextBuilder`、混合规划与重规划、`SurvivalMonitor` 抢占恢复、Memory v2、Persona 权限隔离与 `config.agent` 注入。 |
| **本地真实模型回环测试** | 真实 `llama.cpp` + `Qwen3.5-4B-Q4_K_M.gguf`（`context_length=4096`），游戏端使用 `SimulatedWorld` 替身；**未调用付费 API** | 空背包石镐制作与交付 **10/10** 通过（平均 1.0 次模型调用、8.0 次技能执行、499 输入 / 61.1 输出 token、耗时 2.39s）；15 项泛化与基础能力测试 **15/15** 通过（两把木剑、16 木板、工作台、8 圆石、熔炉、半成品石镐、白桦替代、缺石探索、箱子、石斧、4 火把、3 梯子、对话/查询/跟随）。 |
| **在线 API 与真实 26.1 LAN** | 在线 API 未经授权不调用；新增技能待 `feature/integration` 合入注册 | **待验证**。需待 `feature/integration` 的 `collect_block`、`craft_item`、`smelt_item`、`give_item`、`eat_food` 及 `feature/frontend` 审查合入后，在真实 Vanilla 26.1 LAN 环境完成最终实机验收。 |

## Phase 4 后端全面集成验证（feature/core-integration）

在 Apple Silicon macOS（Python 3.12.16、Node.js 22.23.5、Mineflayer 4.39.0、Pathfinder 2.4.5、`minecraft-data` 3.119.0）完成 Phase 4 全部后端技能集成，严格区分自动化测试、真实 Bridge 协议、本地模型与真实 Vanilla 26.1 LAN 结果，**未调用任何付费 API**。

| 验证层级 | 命令与范围 | 实测结果 |
|---|---|---|
| **Python + 真实 Node Bridge 协议** | `MC_TEST_BRIDGE=1 pytest --cov=companion --cov=main --cov-fail-under=60 -q` | **157 passed**（核心覆盖率 **84.73%**），含 `test_real_bridge_disconnected_contract` 对 8 项真实 Bridge `/capabilities`、400 参数拒绝与断线失败返回校验，以及 `test_integration_skills.py` 对 10 项生产技能、不可达工作台自动便携制作重规划、`blackstone` 主世界屏蔽与`"停止当前动作。"`快停回归校验。 |
| **Node.js 动作单元测试** | `node --check bridge/index.js bridge/perception.js bridge/actions/*.js` 与 `node --test tests/node/*.test.cjs` | **28/28 passed**（覆盖 `collect_block`、`craft_item`、`smelt_item` 关窗后背包同步、`give_item` `block_dig` 朝向投掷、`eat_food`、`explore_area` 参数校验与 `registerDrain`）。 |
| **代码规范与格式** | `ruff check .`、`ruff format --check`（修改 Python 文件） | 全部检查通过，无格式偏差、无 Lint 告警。 |
| **本地真实模型回归** | `python -m scripts.check_local_model`（真实 `Qwen3.5-4B-Q4_K_M.gguf` + 10 项生产技能） | **7/7 passed**（聊天、跟随、状态、停止、恢复、坐标导航在注册全部 10 项技能后无回归）。 |
| **本地真实模型 Level 1–4 评估** | `.local/phase4/local_model_eval.py`（真实 `Qwen3.5-4B-Q4_K_M.gguf` + `create_registry()` + `FakeBridge`） | **13/13 passed**（平均耗时 **3.66s**、输入 **676.2** / 输出 **55.3** token；「从零做石镐并交付」1 次模型调用 + 8 个确定性步骤，耗时 5.4s）。 |
| **真实 Vanilla 26.1 LAN 实测（普通夜间初测 + 和平难度专项验收）** | 连接本机 Prism Vanilla 26.1 生存世界（`127.0.0.1:25565`，`auth: offline`，配对测试客户端 `MineLANTester` + 本地 `Qwen3.5-4B`，**未使用任何作弊或管理员指令**） | **前期 Level 1 与基础生产（普通夜间）**：Level 1 全部 5 项、原木/石头采集、2×2/3×3 合成木镐、`SurvivalMonitor` 真实僵尸距离预警。<br>**和平难度专项验收（`MinePeace11`/`MinePeace12`/`MinePeace13`/`MinePeace15`）**：<br>1. **空背包做石镐并交付**：`MinePeace11` 从空背包采桦木/橡木、合成木板/木棍/木镐、采石、自动制作放置工作台、合成 `stone_pickaxe×1`，通过 `block_dig` 朝向投掷交付，`give_item` 返回 `confirmed_received: true`（`confirmed_picked_up`），`MineLANTester` 真实背包确认收到 `stone_pickaxe×1`。<br>2. **自主制作熔炉**：`MinePeace15` 自主采石 `stone×8` 并合成 `furnace×1`（`MinePeace12` 亦采石 `×12` 并合成 `furnace×1`）。<br>3. **真实熔炉烧炼**：`MinePeace15` 采沙后调用真实熔炉烧炼 `sand -> glass×1`，`smelt_item` 返回 `succeeded`（`placed_furnace: true`）；`MinePeace12`/`MinePeace15` 执行「帮我烧炼铁矿石。」时完成石镐、熔炉准备并探索寻矿，如实报告深层 `iron_ore`（位于地表以下 10–19 格 `y=48..57`）被掩埋无法安全挖掘，未作弊伪造。<br>4. **资源缺失与动态重规划**：`MinePeace6`/`MinePeace12`/`MinePeace13` 请求采集不存在的 `sponge` 诚实失败并随后成功采集 `birch_log×2`。<br>5. **紧急停止与任务恢复**：`MinePeace6`/`MinePeace12`/`MinePeace13` 在采集运行中接收「停止当前动作。」，快捷停止立即取消 `collect_block` 并回复「动作已停止。」，随后「帮我采集 2 个橡木原木。」正常完成并净增 `oak_log×2`。<br>**已知限制与延后项**：深地下矿道竖井下挖采集 `iron_ore`（`y=48..57`）、多轮反复开挖后的出生点峭壁/水岸局部脱困（受 `maxDropDown=1` 安全约束）仍为已知边界；低饥饿进食（`eat_food`）、生存抢占与敌对生物夜间战斗按计划延后至普通难度再验。 |


## Agent Core v2

[Phase 4 对照与 v2 验收](agent-v2/benchmark.md)记录实机对照、真实模型与替身游戏回归、客户端接口和仍未通过的场景。旧验收记录对应历史提交。
