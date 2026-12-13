# 项目背景、设计目标、核心功能与技术选型

## 1. 项目要解决什么问题

MineCompanion 是一个在 Minecraft Java 版中与玩家共同出现的 AI 伙伴。玩家用中文或英文下达口头指令，伙伴以独立角色进入世界，完成跟随、探索、采集、合成等可落地的动作，并在下次进入同一本机存档时回忆部分偏好和地点。

这个问题同时具备游戏交互和智能体约束：

- 游戏状态是真实、连续、会失败的。路径不通、缺材料、工具损坏、死亡、断线都会发生。
- 语言模型擅长理解口语，不擅长稳定地输出可执行步骤，也不能代替游戏回执。
- 课程与预览发行强调可在个人电脑上运行。默认决策模型是本地 Qwen3.5-4B Q4_K_M，上下文窗口在默认配置中为 4096。
- 伙伴必须听授权玩家的话，不能把闲聊、假设句或访客发言当成施工命令。

仓库把实现重心放在 **Python 运行时**：模型只负责在受限候选中做决策；依赖求解、动作互斥、结果核验和记忆隔离由确定性代码完成。JavaScript 只承担 Mineflayer 适配，Fabric Mod 负责游戏内面板和本机世界发现，桌面端用 PySide6 管理生命周期。

## 2. 设计目标

结合 `AGENTS.md`、`contracts/`、`docs/ARCHITECTURE.md` 和核心源码，当前实现对应这些目标：

1. **本地优先。** 默认 `provider: local`。桌面端可以在没有模型时打开；用户明确下载或导入 GGUF 后，才启动本地推理。在线供应商是可选项，不是运行前提。
2. **模型不能直接操作游戏。** 模型输出必须符合 `Decision` 结构，只能点名已注册技能或内部目标（如 `obtain`）。真正移动、挖掘、合成都要经过技能注册表、调度器和 Bridge。
3. **结果以世界状态为准。** 采集、合成、烧炼、交付、狩猎、进食、导航在技能自称成功后，还要用前后背包、坐标和结构化回执核对。模型口头承诺不能单独作为完成证据。
4. **权限和代际优先于智能。** 只有配置中的授权玩家可以下达动作。停止会递增 `generation`，旧决策、旧模型和旧动作结果作废。
5. **Full / Lite / desktop 共用核心。** `configs/default.yaml` 提供公共默认值；`full.yaml` 与 `lite.yaml` 目前只改 `resources` 标记。桌面发行版统一加载 `desktop` 配置，并在冻结安装后把记忆路径改到用户数据目录。
6. **可诊断。** 源码保留 CLI、Mock Bridge、Mock Model 和 MockController。发行版面向普通用户，开发与课程分析仍可走源码入口。

这些是工程目标，不是“模型已经在所有电脑和所有世界里稳定通关”的结论。

## 3. 核心功能

### 3.1 已实现的产品能力

| 能力 | 实现位置 | 说明 |
| --- | --- | --- |
| 聊天与任务入口 | `Agent.handle` / `Agent.run`；Fabric 面板走客户端 API v1 | 原版聊天与游戏内 G/Y 面板都可以进入运行时。桌面默认把伙伴聊天与原版聊天分开。 |
| 跟随、停止、读状态 | `companion/skills/basic.py` | 跟随是持续动作；停止递增代际并取消当前动作；`get_state` 对非授权玩家也可读。 |
| 导航、采集、合成、烧炼、交付、进食、探索、狩猎 | `companion/skills/*.py` + `bridge/actions/*.js` | Python 技能封装超时、参数和调度；Bridge 动作直接调用 Mineflayer / Pathfinder。 |
| 观察周围 | `scan_surroundings` | 只读技能，汇总食物、木材、矿石、设施和威胁。 |
| 资源依赖规划 | `item_goal.py` + `world_policy.py` | 按 Minecraft 26.1 配方和库存展开采集、工具、工作台、熔炉等前置。 |
| 混合规划 | `TaskRunner` | 模型可选择内部目标 `obtain` / `locate` / `recipe`，也可直接选技能；物品目标随后进入确定性执行。 |
| 生存反射 | `SurvivalMonitor` | 约每秒检查饥饿、威胁、低生命和卡住迹象；可暂停生产任务再恢复。 |
| 协作等待 | `cooperation.py`、任务暂停与带路 | 缺工具、缺材料、路线受阻或需要安全时，任务可进入 `waiting_for_player`。 |
| 本地记忆 | `Memory` | 个人偏好与存档内地点、笔记、任务、印象分开保存。记忆指令由本地规则直接处理，不调用模型。 |
| 模型接入 | `LocalProvider` 与 `providers.py` | 本地 llama.cpp；在线侧实现了 OpenAI 兼容、Anthropic、Gemini、DeepSeek 等适配。 |
| 桌面生命周期 | `desktop/app.py`、`ApplicationController` | 发现局域网世界、下载/导入模型、安装 Mod、启动和停止伙伴。 |
| 游戏内客户端 | `client-mod/` | 面板读取快照、订阅事件、提交聊天/停止/恢复/有限配置更新。 |

生产技能由 `companion/skills/catalog.py` 显式注册，当前包括：

`follow`、`stop`、`get_state`、`navigate_to`、`collect_block`、`craft_item`、`smelt_item`、`give_item`、`eat_food`、`explore_area`、`hunt_food`、`scan_surroundings`。

Bridge 动作 allowlist 在 `bridge/actions/index.js`：`follow`、`navigate_to`、`collect_block`、`craft_item`、`smelt_item`、`give_item`、`eat_food`、`explore_area`、`hunt_food`。`scan_surroundings` 和 `get_state` 只在 Python 侧读取状态，没有对应的持续游戏动作。

`contracts/skill-protocol.md` 仍以较早的 10 项清单叙述。课程材料以当前 `catalog.py` 为准，并在报告中标明合同文档与源码之间的这处差异。

### 3.2 明确不做或尚未作为当前承诺的能力

`docs/agent-v3/embodied-runtime.md` 写明：当前不支持任意代码执行、任意建筑规划、离线长期自主任务和跨世界自动重放。Bridge 动作规范禁止用管理员命令模拟玩法，也禁止攻击其他玩家。

`docs/ROADMAP.md` 仍把“主动生存、危险处理”“跨平台集成与发行”等列为阶段目标。后续预览版已经做了桌面分发，但这份路线图没有被改写成完成证明。课程报告把路线图当作历史规划，不把它当作当前验收清单。

### 3.3 验证状态

**仓库已记录的历史验证**（当时环境，不能自动外推到本次 Windows 整理环境）：

- `docs/VALIDATION.md`：v0.1 / Phase 2 在 macOS 上做过 Mock、本地模型配合 Mock Bridge、以及真实 LAN 的聊天、跟随、停止、导航等。
- `docs/agent-v2/acceptance-v2.1.md`：受控生存场景的历史 LAN 记录，审计文档声明这些结果不能直接当作 v3 实机证据。
- `docs/agent-v3/runtime-validation.md`：macOS 上的自动化测试、本地模型配合模拟世界的情景评估；该记录明确写了本轮没有进入 Minecraft。
- `docs/agent-v3/independent-audit.md`：v3 审计结论是“可以使用但仍有已知限制”，当时没有 v3 的 Minecraft 实机证据。

**当前公开预览版的限制**（README 与 `docs/release-0.2.0-preview.1.md`）：

- 在 macOS 独立生存存档中，Mod 能加载、G/Y 面板能打开、桌面端能识别局域网端口。
- 测试世界要求账号认证。
- **伙伴用第二个授权账号加入、现场对话和游戏内任务，在该预览说明中仍标为未验证。**
- Windows 11 的两个安装包在托管运行器上检查过，消费级个人电脑仍待实测。
- 安装包未签名；macOS 仅有 ad hoc 签名。

课程演示如果要声称“伙伴已经加入世界并完成制作”，必须以现场观察为准，不能只引用 README 中的玩法说明。

## 4. 技术选型

选型以当前依赖文件和入口为准，而不是以 README 致谢列表中的每一个研究项目为准。致谢中的 LangChain、LangGraph、Voyager 等被文档标明为研究参考，运行时并没有把它们当作应用框架导入。

| 层次 | 技术 | 依据 |
| --- | --- | --- |
| 语言与版本 | CPython 3.12 / 3.13 | `pyproject.toml`：`requires-python = ">=3.12,<3.14"`；开发文档写明源码支持这两档 |
| Agent 与后端 | 标准库 `asyncio`、`httpx`、Pydantic v2 | `companion/agent.py`、`companion/models.py`、`requirements-runtime.txt` |
| 配置 | YAML + Pydantic `StrictModel` | `companion/config.py`、`configs/*.yaml` |
| 游戏数据 | 仓库内 26.1 数据加载器 `GameData` | `companion/mcdata.py` |
| 本地推理 | llama.cpp `llama-server` + OpenAI 兼容 Chat Completions | `companion/processes.py`、`companion/models.py` |
| 默认权重 | Qwen3.5-4B Q4_K_M GGUF，约 3.03 GB | `models/manifest.json`，含固定 revision、大小和 SHA-256 |
| 游戏连接 | Node.js + Mineflayer + Pathfinder | `bridge/index.js`、`bridge/package.json` |
| 游戏内界面 | Fabric Mod，Java 25，Minecraft 26.1 | `client-mod/README.md` |
| 桌面 | PySide6 Essentials / Shiboken 6.11.1，Windows/macOS 钥匙串 `keyring` | `desktop/requirements.txt` |
| 本机协议 | 回环 HTTP，Bridge 与客户端 API 均要求 Bearer Token | `contracts/bridge-api.md`、`contracts/client-api-v1.md` |
| 持久化 | 本地 JSON 记忆文件 | `companion/memory.py` |
| 测试 | pytest、Node `node:test`、Gradle | `docs/DEVELOPMENT.md` |

并发模型是单进程 asyncio 事件循环，而不是多进程 Agent 集群。桌面把这个循环放到 `ControllerWorker` 的后台线程，Qt 主线程只消费已完成的 Future。

## 5. 和“直接调大模型玩游戏”的差别

如果只把聊天记录丢给模型，再让模型自由输出动作，小模型容易出现三类问题：编造已经完成的结果、选错中间步骤、在 4K 上下文里被背包和历史淹没。MineCompanion 的做法是把“理解玩家想要什么”留给模型，把“现在缺什么、能不能做、做完有没有真的发生”交给 Python。

这一点在代码里表现为混合规划，而不是单一 ReAct 循环：模型先在过滤后的工具和内部目标里做一次决策；一旦目标被绑定为具体物品，`WorldPolicy.pursue` 按实时库存反复重算下一步。模型仍可在开放请求、跟随、探索或确定性规划回退时继续参与，但不再被要求独自记住整条科技树。
