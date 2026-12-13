# 第三方组件、开源参考与课程记录

## MineCompanion Architect（开发中）

本节记录 `feature/architect` 的新增工作。历史版本的 Agent Core 移植说明及版权声明继续适用。建筑工作台尚未正式发布。[上游来源表](architect/UPSTREAM_SOURCE_MAP.md)列出 16 个项目、18 份固定快照的完整提交 SHA、许可依据、关键文件和取舍。另见[安全审计](architect/UPSTREAM_SECURITY_AUDIT.md)、[依赖审计](architect/DEPENDENCY_AUDIT.md)、[逐项迁移矩阵](architect/FEATURE_PARITY.md)及[许可证与 NOTICE](THIRD_PARTY_NOTICES.md#minecompanion-architect)。

| 参考对象 | 在本项目中的用途与边界 |
| --- | --- |
| [Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77) · Apache-2.0 | 核心原型。`SKILL.md`、`references/` 的设计和审查方法转化为 [Python 领域建议](../companion/architect/knowledge.py)与[结构和光照检查](../companion/architect/inspection.py)。参考 `src/core.mjs` 的差异、预检与逆向回滚流程，独立编写 [Python 执行器](../companion/architect/executor.py)及 [Fabric 服务](architect/FABRIC.md)。仅在隔离审计时运行过 [Celestial Forge 几何示例](architect/FEATURE_PARITY.md#celestial-forge)和自写内存替身。 |
| [Minecraft Builder Skill](https://github.com/mattzh72/minecraft-builder-skill/tree/ce57d4804290d8dd2d9d4abbce564db09cd2bd92) · Apache-2.0 和 [Lodestone](https://github.com/mattzh72/lodestone/tree/66116aea2080c64ea09dd3a9f964baa8d8dfe321) · MIT | 参考构件组合、结构坐标、方块属性及观察视角。[声明式配方](../companion/architect/design.py)、[结构编解码](../companion/architect/formats.py)和 [Qt 预览](../desktop/architect_view.py)独立实现。未引入其脚本、执行器、浏览器资源包或 npm 模块。 |
| Arnis、GDPC、Trimesh | 研究投影、建筑轮廓、局部地形与三角网格。[地理轮廓](../companion/architect/geodata.py)和[体素化](architect/VOXEL.md)只处理受限格式。未采用上游地图、实测点云、地标成品、贴图或世界写入接口。 |
| Sponge 规范、WorldEdit、Litematica、Amulet | 参考数据布局、受限编辑、分类验收及工具边界。独立实现 Sponge v3 子集，未再分发规范正文、编辑器或插件。 |
| Voyager、Mindcraft、Mindcraft CE、MineAnyBuild、Minecraft Agentic Builder、mcbuild | 研究分步规划、真实回执、局部修正与评测设计。本次没有新增这些项目的源码移植、提示词库、数据集或模型。 |

### 直接引用核对

建筑增量中有意直接复制的上游实现代码为 **0 行（0%）**。该口径仅统计新增的 Python、Java 实现及测试，排除原有项目代码、外部依赖、许可原文、数据来源、测试测量值和文档。设计借鉴和方法改写按上表单独注明。未修改上游源码文件。

为复核该记录，选取 `7793e3fbf1848845a3e51e3f95db368e252a6517` 至 `d84c2d8c6e59ecfd3c25e4752a8b7c52300d4974` 的阶段增量。33 个 Python 和 Java 文件共新增 7,236 个非空行。对每个文件的新增行去掉首尾空白，连续五个非空行为一组，与上述快照中 3,287 个 Python、Java、Rust、JavaScript 和 TypeScript 源文件做同样的逐组精确比对。命中位置按本地文件和行号去重，共 23 行（0.32%）。逐项检查均为六面邻接的通用坐标写法或 Java 标准库导入。后续工作区复查也仅命中这两类内容。精确匹配不能识别跨语言改写，阶段统计不代表整个仓库的原创性比例。

### 资料和资产

* [地标档案](architect/LANDMARKS.md)分列尺寸来源、冲突、推测项、Commons 文件页及摄影者许可。[内置目录](../companion/architect/landmarks.py)存放自写摘要、数字和署名，[资料读取器](../companion/architect/research.py)保存限定缩略图的 SHA-256。联网查询只提取 [Wikidata 结构化数据](https://www.wikidata.org/wiki/Wikidata:Licensing)中的候选及米制字段。
* 本地 GeoJSON 需声明 `source` 和 `license`，使用 OpenStreetMap 数据应保留 [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) 及适用授权。模型、蓝图导入记录文件名和 SHA-256，未核实再分发许可。分享导出文件时需另附原始来源和适用许可，导出格式不自动携带完整档案。
* [实测记录](architect/VALIDATION.md)中的蓝图图集由本机渲染器生成，测量表只含筛选后的验证数据。第三方照片、地图、模型、蓝图及私人世界材料不随本次源码提交。

## v0.1.0 直接使用与研究参考

[项目 MIT 许可证](../LICENSE)覆盖本项目原创代码。下面按实际安装的包元数据和仓库锁文件列出主要组件，具体适用条款见各组件本身。源代码仓库没有捆绑 Qt、模型权重、推理服务、npm 依赖或游戏客户端。

| 组件 | 版本与许可 | 使用位置 |
|---|---|---|
| Mineflayer、mineflayer-pathfinder | 4.39.0、2.4.5 · MIT | [Bridge 直接依赖](../bridge/package.json) |
| minecraft-data、minecraft-protocol | 3.119.0 · MIT、1.68.0 · BSD-3-Clause | [依赖锁定](../bridge/package-lock.json)，游戏数据和协议 |
| PySide6-Essentials、keyring | 6.11.1 · LGPL-3.0-only 或 GPL-2.0-only 或 GPL-3.0-only，25.7.0 · MIT | [桌面依赖](../desktop/requirements.txt) |
| Pydantic、PyYAML、HTTPX、python-dotenv、aiohttp | MIT、MIT、BSD-3-Clause、BSD-3-Clause、Apache-2.0 AND MIT | [Python 依赖与版本](../requirements.txt) |
| [Qwen GGUF](../models/manifest.json)、[llama.cpp](../runtime/manifest.json) | 模型清单指定 Apache-2.0，llama.cpp b13065 · MIT | 本地推理，可单独准备 |
| Gradle Wrapper | 9.8.2 · Apache-2.0 | [Fabric 构建工具](../client-mod/gradle/wrapper/gradle-wrapper.properties)，保留原包装脚本与包内许可 |

Fabric Loader 0.20.1 和 Fabric API 0.145.1+26.1 的包内声明均为 Apache-2.0。两者及 Loom 的固定版本见[构建参数](../client-mod/gradle.properties)。游戏、模组平台、JDK 和在线服务各自遵循提供方条款。再分发打包后的依赖时需单独核对实际包含的文件及其声明。

十二个参考项目的固定提交、许可证、核心路径与采用范围见[运行架构研究](agent-v3/runtime-research.md)和[认知研究](agent-v3/situated-research.md)。[客户端说明](../client-mod/README.md)记录 Numen 的参考范围。下方保留开发阶段原始记录。

## 早期源码阅读记录

下表记录初期的接口和行为设计参考。后续 Python 模块对部分上游实现做了移植与改写，详见下方 Agent Core 表格及[上游版权与许可声明](THIRD_PARTY_NOTICES.md)。Mineflayer 和 Pathfinder 通过 npm 依赖使用。

| 项目 | 源码 / 提交 | 许可证 | 阅读与借鉴 |
|---|---|---|---|
| Mindcraft | [agent.js](https://github.com/mindcraft-bots/mindcraft/blob/e1c1fc3ffa481506c2445fc639e16dba504b5920/src/agent/agent.js)、`src/agent/action_manager.js`、`src/agent/library/{world,skills}.js`，`e1c1fc3ffa481506c2445fc639e16dba504b5920` | MIT | 原生聊天入口、动作控制、世界观察、动态目标跟随。 |
| Mindcraft CE | [action_runtime.js](https://github.com/mindcraft-ce/mindcraft-ce/blob/9da32467b2176eb2a91bdc90eca3e14f56e672b9/src/agent/action_runtime.js)、`src/agent/commands/tool_registry.js`、`src/agent/agents/structured.js`，`9da32467b2176eb2a91bdc90eca3e14f56e672b9` | MIT | 动作中断及工具注册与结构化决策边界。 |
| Voyager | [voyager.py](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/voyager/voyager.py)、`voyager/agents/{critic,skill}.py`、`voyager/env/bridge.py`，`55e45a880755d0c8c66ca7fb5fe7962ac8974f89` | MIT | 分离行为与环境，依据执行证据决定后续步骤。 |
| Mineflayer | [chat.js](https://github.com/PrismarineJS/mineflayer/blob/5a252e6d258882b042e60e21c37d552cdf3b3380/lib/plugins/chat.js)、`lib/{loader,version}.js`，`5a252e6d258882b042e60e21c37d552cdf3b3380` | MIT | 聊天事件、版本加载和连接。实际依赖使用锁定 npm 版本。 |
| Mineflayer Pathfinder | [index.js](https://github.com/PrismarineJS/mineflayer-pathfinder/blob/0eb15c14c441df8a93501430ff42c2130cc11ec9/index.js)、`lib/{goals,movements}.js`，`0eb15c14c441df8a93501430ff42c2130cc11ec9` | MIT | 动态跟随、同步取消目标和移动限制。 |
| minecraft-mcp-server | [bot-connection.ts](https://github.com/yuniko-software/minecraft-mcp-server/blob/240c8cec337ce152cc9e058ebdef511055808406/src/bot-connection.ts)、`src/tools/chat-tools.ts`，`240c8cec337ce152cc9e058ebdef511055808406` | Apache-2.0 | 连接状态与聊天工具的职责划分。 |
| MineDojo | [lifestats.py](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/minedojo/sim/handlers/agent/observations/lifestats.py)、同目录 `true_flat_inventory.py`，`2731bc27394269643b43828d9db8ab3a364601f0` | MIT | 观察字段与库存、生命、饥饿的机器可读表示。 |
| CraftJarvis MCU | [run_task.py](https://github.com/CraftJarvis/MCU/blob/9321ac9e4d1f4b23e1f444b65567ababcf79985c/MCU_benchmark/run_task.py)，`9321ac9e4d1f4b23e1f444b65567ababcf79985c` | GitHub 无识别出的仓库许可证 | 任务初始化、回合终止和录像验证的后续测试思路。 |

模型为 [ggml-org/Qwen3.5-4B-GGUF](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF)，Apache-2.0。使用 revision `8d43d974efc48399cb58957ad49c8b26bf5a109c` 的 Q4_K_M 文本模型，精确大小和哈希见 [模型清单](../models/manifest.json)。本地推理使用 [llama.cpp b13065](https://github.com/ggml-org/llama.cpp/releases/tag/b13065)，MIT，提交 `5bc3f57a4c96b5dc1e3537404643a969db190c2e`。官方包哈希见 [运行程序清单](../runtime/manifest.json)。游戏版本和 Java 要求参见 [Mojang 26.1 发布说明](https://www.minecraft.net/en-us/article/minecraft-java-edition-26-1)。

## AI 使用记录

使用 OpenAI Codex 协助项目初始化、上游源码调研、架构、实现、测试和文档。任务提示来自《MineCompanion v0.1 — Foundation Development》。其中代表性要求包括「JavaScript 仅负责 Mineflayer 底层游戏接口适配」「模型输出结构化决策并验证技能权限」「按 Minecraft 26.1 实际验证后记录兼容性」。通过依赖版本与源码核对、GGUF SHA-256、Ruff、pytest、真实模型回环推理和 Bridge 断线测试核验生成内容。真实 LAN 需要后续验收。

## Phase 2

沿用现有固定的 Mindcraft、Mindcraft CE、Voyager、Mineflayer 和 Pathfinder 参考。另检视 Mindcraft CE 的 `src/agent/agents/task.js` 与 Voyager 的 `voyager/agents/curriculum.py`。五个游戏插件的固定提交、依赖、实际方法及取消机制见 [开放源码集成计划](OPEN_SOURCE_PLAN.md)。本轮插件仅调研，直接复制第三方源码 0 行。可选桌面使用 [PySide6 Essentials 6.11.1](https://pypi.org/project/PySide6-Essentials/6.11.1/)，分发 Qt 库时保留适用的 Qt for Python 开源许可及通知。

Phase 2 使用 Codex 执行架构调整、测试和文档交接。主要输入是 Phase 2 工程与团队交接要求。使用源代码固定提交、系统依赖、实际本地模型和自动化输出交叉核验。贡献归属按 Git 提交作者和验收记录统计。当前阶段的实现与验证由项目负责人发起，队员实际贡献待其后续提交记录。

## Agent Core（feature/agent）

`feature/agent` 分支的 Agent Core 开发以 Mindcraft 为智能体能力基准，并复用或移植以下 MIT 许可的成熟开源实现及数据（均在对应 Python 文件头保留来源、提交及许可证声明）：

| 组件 / 项目 | 源码或版本 | 许可证 | 复用 / 移植模块与说明 |
|---|---|---|---|
| `minecraft-data`（本地锁定 npm 依赖） | `pc/26.1`（随 `bridge/node_modules` 锁定） | MIT | `companion/mcdata.py` 直接读取 `items.json`、`blocks.json`、`recipes.json`、`foods.json` 全量数据（1506 物品 / 1168 方块 / 887 配方 / 44 食物）。 |
| Mindcraft | `e1c1fc3ffa481506c2445fc639e16dba504b5920`（`src/utils/mcdata.js`, `src/agent/npc/item_goal.js`, `src/agent/modes.js`, `src/agent/action_manager.js`, `src/agent/memory_bank.js`, `src/agent/history.js`） | MIT | 移植 26.1 数据查询、`ItemGoal` 递归依赖求解、`SurvivalMonitor` 主动生存与安全恢复思路、`Memory` v2 地标/偏好/摘要机制。 |
| Mindcraft CE | `9da32467b2176eb2a91bdc90eca3e14f56e672b9`（`src/agent/agents/task.js`, `src/agent/library/skills.js`） | MIT | 移植 `TaskRunner` 预算/停滞防线、工具动态过滤、缺料诊断（`calculateLimitingResource` 思路）与结构化结果反馈。 |
| Voyager | `55e45a880755d0c8c66ca7fb5fe7962ac8974f89`（`voyager/agents/{action,critic}.py`, `voyager/voyager.py`） | MIT | 移植 2-message 无状态紧凑上下文窗口、核心物品优先级裁剪及客观 `critique` 反馈机制。 |
| MineDojo | `2731bc27394269643b43828d9db8ab3a364601f0`（`minedojo/sim/handlers/agent/observations/{lifestats,true_flat_inventory}.py`, `minedojo/tasks/meta/{harvest,tech_tree}.py`） | MIT | 借鉴生命/饥饿/扁平库存结构化表示及确定性库存增量成功谓词（`companion/verifier.py`）。 |

## v3 开发工具

`client-mod/gradlew`、`gradlew.bat` 和 `gradle/wrapper/gradle-wrapper.jar` 来自 Gradle 9.8.2，保留 Apache-2.0 脚本声明和 JAR 内的 META-INF/LICENSE。Wrapper JAR 的 SHA-256 与[上游校验值](https://services.gradle.org/distributions/gradle-9.8.2-wrapper.jar.sha256)一致。桌面在 macOS 上通过 keyring 25.7.0 使用系统钥匙串。模型、推理程序、Qt 和 npm 依赖均未纳入 Git 源码树。
