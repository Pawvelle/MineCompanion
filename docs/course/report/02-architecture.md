# 系统架构、模块划分、数据流与调用关系

## 1. 总体结构

当前发行形态是“一个桌面进程组 + 一个游戏客户端 + 一个以 Mineflayer 身份加入的伙伴”。源码开发还可以从 `main.py` 启动同一套 Controller。

四层职责：

1. **交互层**：PySide6 启动器、Fabric 游戏内面板、源码 CLI。
2. **编排层**：`ApplicationController` 持有模型、Bridge、Agent、调度器和事件日志，对外提供状态、库存、日志和技能快照。
3. **智能体层**：`Agent`、`TaskRunner`、`WorldPolicy`、`ActionRuntime`、记忆、生存监视和验证器。
4. **执行层**：Python `SkillRegistry` / `TaskScheduler` → HTTP Bridge → `bridge/actions/` → Minecraft。

桌面发行版从 `scripts/desktop_entry.py` 进入 `desktop/app.py`。源码 CLI 从 `main.py` 进入。两条入口最终都创建 `ApplicationController`。

## 2. 模块划分

### 2.1 入口与生命周期

| 模块 | 职责 |
| --- | --- |
| `main.py` | 解析 CLI，支持 `play` / `mock` / `--probe`，可选打开客户端 API |
| `desktop/app.py` | Qt 窗口、设置、模型与 Mod 面板、启停伙伴 |
| `desktop/worker.py` | 独立线程里的 asyncio 循环；界面线程不持有后端事件循环 |
| `companion/controller.py` | 会话启动、轮询游戏快照、组装 Agent、清理子进程 |
| `companion/processes.py` | 只管理本次运行拉起的 Node Bridge 和 llama-server |
| `companion/mock_controller.py` | 与真实 Controller 同合同的内存替身，界面必须显示模拟标记 |

Controller 的公开方法见 `contracts/frontend-api.md`：`start`、`stop_agent`、`cancel_task`、`get_status`、`get_inventory`、`get_logs`、`get_skills`、`wait_until_ready`。生命周期取 `idle / starting / running / stopping / error`。在线模型在真正成功请求前只标记为 `configured`，本地模型在会话建立后可标记 `ready`。

### 2.2 智能体核心

| 模块 | 职责 |
| --- | --- |
| `companion/agent.py` | 聊天入口、停止/恢复/排队、记忆指令、任务运行、后台生存与自动跟随节拍 |
| `companion/task_manager.py` | 把一轮玩家发言分成停止、恢复、排队、补充、闲聊或命令 |
| `companion/planner.py` | 创建 `TaskPlan`，过滤工具，调用模型，处理内部目标，必要时进入确定性规划 |
| `companion/world_policy.py` | 按实时库存和观察执行物品获取、探索定位、矿井和返程 |
| `companion/action_runtime.py` | 统一的观察—执行—再观察—核验提交边界 |
| `companion/item_goal.py` | 配方依赖展开、批次共享产出和工具 |
| `companion/objectives.py` | `obtain` / `locate` / `recipe` 的参数模型 |
| `companion/verifier.py` | 技能结果与世界状态的客观核对 |
| `companion/survival.py` | 进食、避险、卡住检测、任务挂起与恢复 |
| `companion/context.py` | 有预算的双消息提示词 |
| `companion/memory.py` | 按身份和存档隔离的本地记忆 |
| `companion/models.py`、`providers.py` | 统一 `decide()` 接口 |

### 2.3 技能与调度

| 模块 | 职责 |
| --- | --- |
| `companion/registry.py` | 注册、权限、参数 Schema、技能超时、取消 |
| `companion/scheduler.py` | 动作互斥、动作 ID、代际、持续动作监控、停止确认 |
| `companion/skills/` | 单项能力封装，不在技能内部做多步规划 |
| `companion/client.py` | `GameClient` 协议及 HTTP 实现 |

技能模块只描述“这一项能力怎么做、失败怎么回报”。组合规划留在 Agent / TaskRunner。这是 `companion/skills/AGENTS.md` 的目录规则，也和当前代码结构一致。

### 2.4 Bridge 与感知

| 模块 | 职责 |
| --- | --- |
| `bridge/index.js` | 回环 HTTP、会话、动作 ID、幂等、互斥、取消、事件序号 |
| `bridge/perception.js` | 有限半径资源和实体采样 |
| `bridge/actions/*.js` | 每个动作独立校验参数、响应 AbortSignal、报告终态 |
| `bridge/actions/helpers.js`、`terrain.js` | 共享辅助与受限地形处理，不单独注册为动作 |

Bridge 监听 `127.0.0.1`。Python 从子进程 stdout 读取 `BRIDGE_READY <port>`。每个请求带进程专用 Bearer Token。动作状态从 `accepted` / `running` 进入 `succeeded` / `failed` / `cancelled` / `timed_out`。

### 2.5 游戏内客户端

`client-mod` 不负责规划。它发布本机世界状态文件，供启动器发现已对局域网开放的兼容世界；伙伴启动后读取 `active-client.json`，通过 HTTP/WebSocket v1 显示聊天、任务、生命和背包。v1 不提供任意技能调用，也不把原始模型输出直接交给面板。

## 3. 数据流

一次“帮我做石镐”的主路径如下。每一步的数据都有类型边界。

1. **输入。** 面板把 `chat.send` 写入 Agent 收件箱，或原版聊天事件进入 `Agent.handle`。文本上限和去空白规则由客户端合同约束。
2. **分流。** `TaskManager.classify_turn` 与 Agent 内的停止正则、假设句判断、记忆指令先处理。能本地回答的记忆查询直接回复，不进模型。
3. **观察。** `GameClient.state()` 得到 `State`：连接、坐标、生命、饥饿、背包、玩家、动作、资源、实体、维度、装备等。
4. **提示。** `ContextBuilder.build_messages` 生成严格的 `[system, user]` 两条消息，附带压缩观察、允许的技能和相关记忆。
5. **决策。** `ModelClient.decide` 返回 `Decision(reply, tool, arguments, continue_task)`。
6. **目标绑定。** 若工具是内部目标 `obtain`，参数经 `InventoryObjective` / `TransferObjective` 校验，并与玩家原话中的物品和数量核对。
7. **执行。** `ActionRuntime.act` 调用 `SkillRegistry.run`。技能再调用 `TaskScheduler.start`，向 Bridge 提交带 32 位十六进制 ID 的动作。
8. **回执。** Bridge 返回动作快照。有限动作由调度器轮询到终态。
9. **核验。** 执行后再次 `observe`。`ExecutionVerifier.verify` 比较前后背包、坐标和回执字段，生成证据和可恢复性判断。
10. **反馈。** 核验结果写入 `TaskPlan.steps` 和短回执，供下一轮模型或确定性策略使用。最终聊天由 `task_reply` 等对话层根据真实终态生成，而不是直接朗读模型的完成宣言。
11. **呈现。** Controller 约每 0.5 秒刷新快照；客户端 API 发布任务事件；桌面和 G 面板分别消费这些快照。

记忆数据不走游戏服务器。个人偏好按“玩家名 + 伙伴名”保存；地点、笔记、任务和对话在识别到本机 `saveKey` 时按存档保存。手动连接缺少存档身份时，这些世界内记录只保留在当前连接。

## 4. 调用关系

```text
desktop/app.py 或 main.py
        │
        ▼
ApplicationController.start / _run
        │
        ├─ model_provider()  → llama-server 或在线适配器
        ├─ bridge()          → Node Mineflayer 子进程
        └─ Agent.run()
                │
                ├─ 轮询 Bridge 事件
                ├─ SurvivalMonitor.tick
                ├─ 自动跟随节拍
                └─ handle / _react_plan
                        │
                        ▼
                   TaskRunner.run_plan
                        │
          ┌─────────────┴──────────────┐
          ▼                            ▼
   模型 Decision                  WorldPolicy.pursue
          │                            │
          └─────────────┬──────────────┘
                        ▼
                 ActionRuntime.act
                        │
                        ▼
                 SkillRegistry.run
                        │
                        ▼
                 TaskScheduler.start
                        │
                        ▼
                 HTTPGameClient → Bridge → Minecraft
```

几条容易混淆的边界：

- **模型调用**也走 `TaskScheduler.run_for_generation`。停止发生时，在途推理会被取消，避免旧回复落地。
- **`get_state` 和 `scan_surroundings`** 读的是 Bridge 快照，不提交游戏动作。
- **客户端 API** 只能发聊天、停止、恢复和有限配置，不能绕过 Agent 直接 `craft_item`。
- **Mock** 替换的是游戏和/或模型，Controller、注册表和调度器路径保持同一套，便于在无游戏时检查权限和取消。

## 5. 进程与信任边界

一次真实会话至少涉及这些进程或运行时：

- Qt 桌面进程
- Python Controller / Agent
- 可选的 `llama-server`
- Node Bridge
- Minecraft 客户端 JVM 与 Fabric Mod

信任规则：

- Bridge Token、客户端 Token、模型密钥、Minecraft 账号分开管理。
- 本机 HTTP 只接受回环地址。客户端合同要求 Host 为 `127.0.0.1:<端口>`。
- 微软设备登录码只经父进程私有管道交给启动器或交互终端，禁止写入 HTTP、聊天、事件或模型上下文。
- 日志会脱敏 Bridge Token；状态接口不返回配置对象和密钥。
- `MINECOMPANION_HOME` 可把配置、发现文件和用户数据重定向到同一绝对路径，便于联调隔离。

## 6. 配置如何进入运行时

`load_settings` 按顺序合并：

1. `configs/default.yaml`
2. 非 desktop 且非冻结安装时，再合并 `configs/full.yaml` 或 `configs/lite.yaml`
3. 用户指定的 YAML
4. CLI 或界面覆盖项

默认 Agent 参数在 `AgentSettings`：`max_steps=28`（上限 30），`cognitive_mode` 默认为 `lightweight`，`context_max_chars=5200`，`eat_threshold=12`。模型默认 `temperature=0.3`、`max_tokens=512`、`context_length=4096`、`timeout=60`。

这些数字是配置默认值，不是本次整理实测出来的延迟或成功率。

## 7. 架构上已经落实、但仍需现场确认的部分

架构代码已经把“发现世界、安装 Mod、启动伙伴、面板通信、Agent 执行”连成一条链。公开预览说明确认了 Mod 加载、面板打开和端口发现，同时把第二账号加入和游戏内任务标为未验证。因此课程架构分析可以讲清调用关系，答辩时要把“系统设计上如何接通”和“当前预览包在某台电脑上是否已经跑通加入与制作”分开说。
