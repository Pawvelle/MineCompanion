# Agent Core v2 源码审查与实施设计

基准为 `416c93536e3b285f060fd21b01f1d3cc0096e5c4`。`feature/agent-v2` 在单独的工作树开发。五个参考仓库分别以以下完整提交读取实际文件。第三方源码不随 MineCompanion 提交。

## Numen AI

[051c8e8efe982a6b3ef49a08af7b50262576d1bf](https://github.com/Dwinovo/minecraft-numen/tree/051c8e8efe982a6b3ef49a08af7b50262576d1bf)，根目录 LGPL-3.0。当前宿主是 Minecraft 1.21.1、Java 21 与 Fabric/NeoForge，行为代码直接操作宿主游戏类型。

- `agent/src/main/java/com/dwinovo/numen/api/agent/loop/` 的 `AgentLoop.java` 用单线程驱动阶段和回调。每个 `Run` 有递增标识和取消令牌，迟到的回调按运行标识丢弃。`Hold` 的解除原因显式列出，死亡等身体事实优先。 `HaltReason` 决定是否清待处理指令、是否停止身体和进入哪个等待状态。模型接口负责组请求、正文/思考流和结束回调。 `ToolPort` 与 `SerialCalls` 串行派发、逐项结算，紧急输入在调用边界打断程序。融合到 Python 的单任务目标生命周期与 Scheduler generation，Bridge 保留单动作槽。
- 同级 `inbox/EventQueue.java` 按急件、等待时间和条数判断何时可消费。`EventTypes.java` 定义投递类别，使聊天、世界事件和控制请求共享队列而保留不同处理语义。消费进记录时才移除队列条目。旧事件淘汰有显式标记。MineCompanion 的抢占走已验证停止路径，普通输入用有界队列，客户端重连有重放边界。
- `goal/GoalState.java` 与 `GoalSteward.java` 区分保存的长期目标和何时向模型评估或注入目标。目标在切断一次 run 后可保留。MineCompanion 将目标及 checkpoint 和单次模型决策分离，恢复前重新观察并核验；自然语言报告使用确定性证据。
- `conversation/Conversation.java`、`Transcript.java` 分离聊天记录与当前模型历史。`loop/MemoryPort.java`、`memory/Compactor.java` 在调用边界按窗口压力切历史，并在所有摘要成功后替换上下文。`numen-api/common/src/main/java/com/dwinovo/numen/api/mind/LoopHost.java` 转接记录、控制和 UI 事件，游戏中主动发言还有单独的消息工具。MineCompanion 沿用 Memory 有界历史并分开发送对话、任务事件和日志，当前 Qwen 预算内优先保留最近记录和结构化事实。
- `plugins/minecraft/common/src/main/java/com/dwinovo/numen/plugins/minecraft/tools/work/{WorkApi,MoveApi}.java` 公开移动和工作入口，`task/{dig,move,inventory}/` 将工作变为可检查的身体任务。`plugins/minecraft/common/src/main/resources/numen/modules/minecraft/{work,move,inv}.lua` 组合这些调用。`script/src/main/java/com/dwinovo/numen/script/ScriptEngine.java` 抽象脚本语言。`lua/src/main/java/com/dwinovo/lua/LuaSandbox.java` 限制宿主 API、指令量、字符串分配及墙钟，还能中断阻塞调用。v2 用注册技能、参数 Schema、静态依赖和预算实现组合。Lua 虚拟机与 Java 宿主不进入依赖树。
- `numen-api/common/src/main/java/com/dwinovo/numen/api/agent/tool/LookTool.java` 将场景请求经渲染端口变成结构化回执与按需图片。`plugins/minecraft/pathing/src/main/java/com/dwinovo/numen/plugins/minecraft/pathing/` 中 `search/AStar.java` 区分迅速筛选与精确移动判定，按改动预算和估价放松节点。`plan/{Pillar,Draft,TerrainPolicy}.java` 表示支撑、体位及预期改动。`drive/{Pilot,Lookahead,Watchdog}.java` 检查前方实时地形和停滞，按段接管。采用区分只走与获准改地形的分段执行、重新观察和进度检测。地形碰撞及移动仍由 Mineflayer 实际处理。
- `numen-api/common/src/main/java/com/dwinovo/numen/api/task/CompanionBrain.java` 的任务链与 `plugins/minecraft/common/src/main/java/com/dwinovo/numen/plugins/minecraft/task/chain/{BreathChain,FleeChain,MobDefenseChain,UnstuckChain}.java` 管理身体反射，`task/reflex/NumenReflexes.java` 可上报紧急事实。沿用无高频模型的生存抢占，分别处理饥饿、危险、死亡/断线和明确停止。
- `bench/game/src/main/java/com/dwinovo/numen/bench/{Arena,Attempt,Check,Meter,Scenario}.java` 设置场景和预算，按游戏事实判定 success、guard 和 subgoal，采集循环和运行终态。我们的对比只用独立世界或恢复到同一起点的可复现环境，实时动作保持 Vanilla 生存规则。

## 其他参考实现

| 上游与固定提交 | 读取的实现与融合决定 |
|---|---|
| [Baritone eb8894d660a440b1a8e1dd39263bcac475656ed0](https://github.com/cabaletta/baritone/tree/eb8894d660a440b1a8e1dd39263bcac475656ed0)，LGPL-3.0，目标 Minecraft 1.21.4 | `src/main/java/baritone/pathing/calc/AStarPathFinder.java` 以移动代价加估价排序，时间预算结束可选择最有进展的可用前缀。`pathing/movement/movements/MovementPillar.java` 检查站姿、支撑和方块库存后垫高；`MovementAscend.java` 处理支撑、头顶空间和辅助放置；`MovementDescend.java` 计算落脚和下落成本；`MovementTraverse.java` 处理桥接与侧方放置。`MovementHelper.java`、`CalculationContext.java` 计算通行、液体、破坏和放置成本。`behavior/PathingBehavior.java` 预计算后续路径，`pathing/path/PathExecutor.java` 随当前进度及实际地形重新检查代价与可取消性。`process/MineProcess.java` 用候选评分、工具、失败位置和重扫调度采矿；普通模式会扫描缓存矿石，legit 模式的可达判定也不同于玩家视线。采用动作成本、台阶和候选淘汰思路，保持自有可见性边界和 Mineflayer 适配。 |
| [Mindcraft e1c1fc3ffa481506c2445fc639e16dba504b5920](https://github.com/mindcraft-bots/mindcraft/tree/e1c1fc3ffa481506c2445fc639e16dba504b5920)，MIT | `src/agent/library/skills.js` 的 crafting/smelting、collect、give 与 goTo 函数使用可替换的 Mineflayer 插件。工作点选择和采集回执值得借鉴，技能内隐式采工作台、可选作弊分支和自动插件会改变权限与单动作所有权。`src/agent/action_manager.js` 控制并发和软中断，`modes.js` 与 `self_prompter.js` 分别执行规则行为和模型自主提示，`tasks/tasks.js` 管理任务与检查。 `src/mindcraft/mindserver.js` 和 `src/agent/mindserver_proxy.js` 区分游戏进程管理、消息输入和输出订阅。借用独立通信面和技能接口组合，保留已有 Python 验证与 26.1 依赖锁。 |
| [Voyager 55e45a880755d0c8c66ca7fb5fe7962ac8974f89](https://github.com/MineDojo/Voyager/tree/55e45a880755d0c8c66ca7fb5fe7962ac8974f89)，MIT | `voyager/agents/curriculum.py` 根据库存、环境和历史进度挑任务。`voyager/voyager.py` 反复执行、收集日志与观察、交给 `agents/critic.py` 验证、按反馈重写程序，成功后交给 `agents/skill.py` 存代码和向量检索索引。`voyager/env/mineflayer/index.js` 直接 eval，并在环境控制中用传送或发物品。采用可解释的反复观察与修复、只记录经核实的成功和可复现证据，保留确定性谓词与已注册技能，编排围绕玩家目标。 |
| [Mineflayer Pathfinder 0eb15c14c441df8a93501430ff42c2130cc11ec9](https://github.com/PrismarineJS/mineflayer-pathfinder/tree/0eb15c14c441df8a93501430ff42c2130cc11ec9)，MIT | 原依赖 npm 2.4.5。源码 `lib/astar.js` 按 tick 给 partial 前缀，`lib/movements.js` 提供一步抬高、落脚、塔、桥、方块库存、改动列表和排除策略。`index.js` 驱动实际装备、挖掘与放置，监听方块变动、区块更新和卡死并让路径失效。仓库快照有针对水中上浮和近岸上跳的改动，已安装的发布包须单独验证。直接复用现有依赖及其 MIT 声明，依靠锁定版本可用的 hooks 给有限动作增加策略。 |

## 工程审查与检查点

- 保留 `ModelClient`、严格 Decision、两种 Provider、授权路径、`Scheduler` generation 与 Bridge 的取消 tombstone、互斥和清理。保留 `SkillRegistry` 已验证的合成、烧炼、交付与 `ExecutionVerifier` 证据判定。
- Phase 4 全局禁挖、禁脚手架、限制下落一格。采集从已加载区块读取目标坐标，含浅埋目标。暴露面和探路目标可能位于不连通洞穴，未知相邻方块还被当作开放。工作点、探索结果与矿石发现应带实际可见性。用动作范围内的运动策略、有限阶梯开挖和实际返程证据替换面向隐藏目标的挖掘。
- `planner.py` 同时承载槽位提取、模型决策、确定性配方循环、恢复和答复。保留 `mcdata` 和 `item_goal` 的有界依赖求解，提取持久目标、空间证据和预算，按实际工作点与能力缺失重新选方案。第五阶段比较应检查工具破损后是否保持原交付目标和数量。
- 现有 `Agent.run` 每轮批量拉取 Bridge 事件，授权聊天通过任务和 generation 执行，但只把原版聊天当输入输出通道。`SurvivalMonitor` 的威胁主要提醒，停滞只记日志。目标暂停与回放、回合事件和跨连接复验需要独立接口。
- B 检查动作取消、实际可见资源、改动次数、危险排除、到点和返程。C 检查可恢复性、空间边界、资源依赖与无模型反射。D 检查独立认证、原生聊天开关、输入去重、事件序号、重连与秘密字段隔离。E 分开给出自动化、真实模型、真实服务器和历史 LAN 证据。

## 本地服务依赖

接口通过 [aiohttp 3.14.5](https://pypi.org/project/aiohttp/3.14.5/) 提供 HTTP 和 WebSocket，已安装包的许可证表达式为 Apache-2.0 AND MIT。依赖锁记录传递版本。服务使用独立回环绑定、有界重放和本地客户端令牌，客户端协议见 [API v1](../../contracts/client-api-v1.md)。

## 规划方法取舍

| 方法 | 对 MineCompanion 的影响 |
|---|---|
| GOAP | 动作前置、效果和代价适合表达附近工作点、工具变化和临时阻断。对开放世界实时枚举全局状态与坐标会把感知和分支规模耦合在一起。v2 保留可检查的前置条件、效果与失败类别，由执行验证推进状态。[Orkin，GDC 2006](https://www.gdcvault.com/play/1013282/Three-States-and-a-Plan) |
| HTN | 复合任务方法适合复用采集、制作和交付的分层结构。逐一写完所有游戏目标的方法会使材料组合依赖维护难以扩展。v2 将常见生产子目标从游戏配方和库存展开，用预算限制工作深度。[Erol、Hendler、Nau，AAAI 1994](https://cdn.aaai.org/AAAI/1994/AAAI94-173.pdf) |
| 资源依赖图 | 批量库存、材料、工作台、工具等级、熔炉和燃料的依赖可确定性处理。矿物发现、地形与危险在执行中变化，每步从可见事实重建当前前置计划，依赖图支持离线预估但不承诺资源和路径存在。[Helmert，Fast Downward 的因果图与状态搜索](https://arxiv.org/abs/1109.6051) |

最终采用模型识别意图与对话、配方和资源依赖确定性展开、执行反馈触发局部重规划的组合。模型只看到注册技能和当前可观察事实。Node 执行运动和游戏动作，Python 决定预算、下一步及目标达成。预算用尽或安全条件失效时保留失败证据。

## 当前维护边界

- `companion/world.py` 记录任务内区域、可见资源和可回走的阶梯检查点。世界维度或 Bridge 会话变化时舍弃地形坐标，保留可复查的语义目标。暂停目标和客户端事件保留在当前进程内。
- `bridge/actions/terrain.js` 复用锁定的 Pathfinder，走路、脚手架与阶梯挖掘有不同策略。用于返程的支撑保存到回到入口或重新生成。Python 优先尝试步行直返，再按实际经过的坐标倒序分段。
- `companion/dialogue.py` 从执行证据生成玩家回复，`companion/events.py` 记录面板可订阅事实。控制器日志不通过客户端接口发布。
