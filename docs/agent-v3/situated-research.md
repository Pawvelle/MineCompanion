# 具身认知第二轮源码研究与设计决策

起点为 `codex/embodied-runtime` 的 `c7d27aa`。本轮沿用[上轮研究](runtime-research.md)固定的版本，另读 13 个文件。链接固定到实际阅读的提交和行段。只借鉴机制，以下实现独立编写，未复制上游实现、权重或数据集，也未新增依赖。

## 审查结论

从 Agent 收消息、TaskManager 分流、TaskRunner 选择目标、ActionRuntime 调度与核验，一直检查到物品图、世界策略、合作等待、生存轮询、记忆、人格和客户端事件。现有检查点、停止代次、技能权限、配方数据、回执校验和两消息预算均可复用。主要证据如下。

* 旧策略在遇到路线阻断时直接发起移动。独立模拟中，同一地点另一种树木可用，制作碗仍调用探索。静态配方开销不能表达这个地点刚刚受阻的经历。
* 旧去重以动作、参数和状态指纹为准。在模拟合成云杉木板时，一次明确中断即导致同一步被拦截。相反，超时和未知失败的旧保护有效。四项诊断在开发前有两项失败。
* 上一轮完成库存存在 TaskPlan，下一轮只拿到文字回忆。原料数量、历史产量和当前持有量可能同时出现在提示内。库存问答还会从多个实体中只返回一种。
* 等待逻辑核对指定原料和最终产物。补给等价中间品后可直接合成，仍可能等原来那项。安全轮询已有世界观察，空闲时却没更新短期空间记忆。
* 这些问题能用既有状态、配方和回执解决。没有实际证据支持迁移整个运行时、并行部署模型、保存自由生成技能或给每一步再加一次语言反思。

## 新读的实现

| 上游与版本 | 源码与许可 | 机制及在本项目的选择 |
|---|---|---|
| Dwinovo/minecraft-numen `fceabd893` | [EventQueue.java](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/agent/src/main/java/com/dwinovo/numen/api/agent/inbox/EventQueue.java#L383-L408) · [LGPL-3.0](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/LICENSE) | 按紧急性、数量和年龄决定何时唤醒。这里沿用生存节拍和等待事件，库存有增量才重算，发现资源只在本地提示一次。 |
| Dwinovo/minecraft-numen `fceabd893` | [TripMemory.java](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/plugins/minecraft/pathing/src/main/java/com/dwinovo/numen/plugins/minecraft/pathing/search/TripMemory.java#L32-L96) · [LGPL-3.0](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/LICENSE) | 分开记录目标相关代价和走不通的边，并按变化生成冻结视图。我们的观察只有附近资源和回执，只给局部来源加短时偏好，无法推断一条永久不可通行的边。 |
| MineDojo/MineDojo `2731bc273` | [delta_inventory_wrapper.py](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/minedojo/sim/wrappers/ar_nn/delta_inventory_wrapper.py#L84-L113) · [MIT](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/LICENSE) | 每次动作保存旧库存和掩码并区分增减。用既有归一化差分核对预期产物，动作声称成功不足以形成正经验。 |
| MineDojo/Voyager `55e45a880` | [skill.py](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/voyager/agents/skill.py#L61-L136) · [MIT](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/LICENSE) | 写入技能描述与代码、按向量检索复用。当前可验证的是采集来源，存短期效果与位置即可，不执行动态生成的程序。 |
| crewAIInc/crewAI `a3bed5bab` | [recall_flow.py](https://github.com/crewAIInc/crewAI/blob/a3bed5bab0c9905644b5e0bd63b1ab06cf0bb150/lib/crewai/src/crewai/memory/recall_flow.py#L112-L292) · [MIT](https://github.com/crewAIInc/crewAI/blob/a3bed5bab0c9905644b5e0bd63b1ab06cf0bb150/LICENSE) | 先限定检索范围，根据置信和预算决定深搜。这里采用同世界、同维度、相近区域、可见、时效过滤，不新建嵌入服务。 |
| google/adk-python `1ae8dd33e` | [in_memory_memory_service.py](https://github.com/google/adk-python/blob/1ae8dd33ed91f2d3d3cd4cafbea8f98f16ff357e/src/google/adk/memory/in_memory_memory_service.py#L144-L179) · [Apache-2.0](https://github.com/google/adk-python/blob/1ae8dd33ed91f2d3d3cd4cafbea8f98f16ff357e/LICENSE) | 按应用和用户隔离会话，仅检索可见内容。可执行的指代额外受世界、时效、玩家和序号限制。 |
| langchain-ai/langchain `f2904444f` | [context_editing.py](https://github.com/langchain-ai/langchain/blob/f2904444fb3cb8fed68116f858ccfff21c9f152f/libs/langchain_v1/langchain/agents/middleware/context_editing.py#L88-L125) · [MIT](https://github.com/langchain-ai/langchain/blob/f2904444fb3cb8fed68116f858ccfff21c9f152f/LICENSE) | 按令牌阈值、保留数和排除项清理工具历史。指代场景只带最近一次对话和有序实体，保留现有上下文上限。 |
| langchain-ai/langgraph `288f4046d` | [_retry.py](https://github.com/langchain-ai/langgraph/blob/288f4046d72b2af31b1c5a9b3b8f5ce6a97ed0db/libs/langgraph/langgraph/pregel/_retry.py#L784-L824) · [MIT](https://github.com/langchain-ai/langgraph/blob/288f4046d72b2af31b1c5a9b3b8f5ce6a97ed0db/LICENSE) | 先区分取消、再匹配异常与尝试上限。游戏动作有外部效果，单个目标只给明确中断且静止无库存变化的采集合成一次机会。 |
| microsoft/autogen `839098510` | [_list_memory.py](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/python/packages/autogen-core/src/autogen_core/memory/_list_memory.py#L104-L149) · [MIT](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/LICENSE-CODE) | 简单列表把所有条目注入系统上下文。这里只将有限身份和即时数量作为数据，避免散乱聊天取得系统指令权限。 |
| mindcraft-bots/mindcraft `e1c1fc3ff` | [self_prompter.js](https://github.com/mindcraft-bots/mindcraft/blob/e1c1fc3ffa481506c2445fc639e16dba504b5920/src/agent/self_prompter.js#L56-L106) · [MIT](https://github.com/mindcraft-bots/mindcraft/blob/e1c1fc3ffa481506c2445fc639e16dba504b5920/LICENSE) | 自提示带空指令上限、冷却和中断。4B 持续生成命令会争用玩家对话时隙，保留事件驱动的唤醒，不开自提示线程。 |
| mindcraft-ce/mindcraft-ce `6cfb4c402` | [action_context.js](https://github.com/mindcraft-ce/mindcraft-ce/blob/6cfb4c402cb30e5179238666e482b62e1183abec/src/agent/action_context.js#L1-L49) · [MIT](https://github.com/mindcraft-ce/mindcraft-ce/blob/6cfb4c402cb30e5179238666e482b62e1183abec/LICENSE) | 异步上下文绑定持有者、取消信号及清理。复用 Python 现有任务代次、世界和停止序号，阻止旧等待者接管新任务。 |
| openai/openai-agents-python `f6a4ffba1` | [sqlite_session.py](https://github.com/openai/openai-agents-python/blob/f6a4ffba148ffb5383be51f3e37232db67352e0c/src/agents/memory/sqlite_session.py#L480-L513) · [MIT](https://github.com/openai/openai-agents-python/blob/f6a4ffba148ffb5383be51f3e37232db67352e0c/LICENSE) | 按会话在事务中领取记录并允许验证失败回滚。游戏世界无法用数据库回滚，因此在派发前后重读状态，完成后才登记实体。 |
| pydantic/pydantic-ai `40d71fd3e` | [_context_size.py](https://github.com/pydantic/pydantic-ai/blob/40d71fd3e05b5782d97efd25b4b3f1362d46e891/pydantic_ai_slim/pydantic_ai/_context_size.py#L118-L146) · [MIT](https://github.com/pydantic/pydantic-ai/blob/40d71fd3e05b5782d97efd25b4b3f1362d46e891/LICENSE) | 区分多次请求的累计成本和当前上下文长度。评测汇总实际输入输出用量，构造消息仍按逐次保守预算。 |

## 架构取舍

[SayCan](https://arxiv.org/abs/2204.01691) 用可行性约束高层意图。本项目的可行性来自配方、库存、可见来源和实际工具，未训练价值函数。参考 [Reflexion](https://arxiv.org/abs/2303.11366) 的经验反馈思路，将明确的拒绝和成功收获转成可丢弃的局部代价，只有决定改变时才执行新策略。参考 [Generative Agents](https://arxiv.org/abs/2304.03442) 对观察、记忆和规划的区分，把空闲观察、已完成实体和当前操作分开。这里只借鉴这些工作的问题定义，论文的实验结论不适用于本项目。

| 信息 | 写入证据 | 决策用途与失效 |
|---|---|---|
| 空闲观察点 | 复用已有生存检查，半径 12 格内的资源 | 最多 64 种，120 秒。原位置复查未见即撤销。只引导复查，不声称仍有资源 |
| 来源经验 | 成功且预期物品增加，或无库存变化且明确报告路线不安全 | 8×4×8 区域内可见来源，最多 64 条，90 秒，单个估价偏移 ±1/16。保留库存、工具、采集和探索约束 |
| 成品焦点 | 当前代次最新主玩家任务已完成且有核验库存，排除交付 | 仅上一组物品 ID，保留顺序，120 秒。数量按决策后库存重新绑定，过期、访客、切换维度不能使用编号。交付对象与授权不继承 |
| 中断记录 | 明确的中断码、健康安全、无在途动作、同指纹、无库存差分 | 每个任务至多一次，保留原步骤上限，检查点复制该预算。超时、未知失败及交付无此豁免 |
| 协作等待 | 原任务在等材料，新增库存足以覆盖全部剩余合成 | 空地条件下试算，不假定附近有工位。只允许纯合成链，排除交付、返程和井下。相同库存缓存试算。恢复仍走调度器安全检查 |

### 性能与适用范围

单模型串行推理，未新增模型进程、后台轮询或长期文件。语言模型继续负责不完整表述的解释、物品映射和数量语义。直接库存问句复用受权限检查的 get_state，模型可用于描述性或假设性问题。强模型仍走相同声明式目标和技能验证。上下文不足时会丢弃次要历史。环境证据仅存内存，登出或重启后不把旧区域视为当前事实。

交互示例是先让伙伴备好两种物品，再说「后者追加三件」或「后者凑够三件」。两种情况以实时数量为准。合成有批产余量，实际持有量可能高于请求。发现所等待的矿源且安全时，开启主动提醒的本地玩家会收到一次提示，仍需明确说「继续」。没有自动开服、扩大权限或更改游戏协议。

## 首轮结果引起的修正

第一候选与基线同为 9/18，基线和候选都把多个行动请求变成单纯的配方或位置回答。状态反馈机制因此没有被触发。另一条无具体物品、无前文的指令却启动了 14 步模拟动作。基于这些反例，在 030a3df 收窄行动和解释之间的边界。

1. 既有意图解析给出明确制作或获取任务时，声明式工具列表只留获得目标，仍允许模型不调用工具。模型偏离列表时，配方或位置查询不能再充当完成凭证。只有原有高置信指令可触发无工具回退。意图不明确的搜索仍允许定位。
2. 没有明确对象时，提示模型区分用途和指代。对于缺少名称或已验证指代的推断目标，在派发前按已有配方图预估原料单位加步骤数，超过剩余步数就询问。目的明确的低成本替代仍有空间。这是降低误操作影响的启发式约束，不保证所有含糊指令都能被识别。开放探索仍由原策略控制。
3. 假设性配方问答核对提及的其他物品和目录中全部直接原料变体。完全无交集时明确指出不能直接制作。存在交集并不证明材料足够，因而只给出一种配方。模糊指代、多重否定和目录缺失仍可能影响结果。

这些修正只计入回归及单列的新题。没有增加专用任务脚本、固定物品执行链、模型裁判或额外模型服务。沿用已有中英文动词和咨询识别机制，语序变化仍可能影响分流。
