# Agent 架构审查与源码选型

基线 fcbd31e。Agent 负责输入仲裁与生存抢占，TaskRunner 同时扮演语言调度、配方执行和结果记录，Registry 与 Scheduler 负责权限、参数、超时及代际。Bridge、客户端 API v1 和桌面均通过现有接口工作。

发现三个跨层问题。两条工具路径重复处理状态和停止，恢复浅拷贝共享空间探索记录。Memory.snapshot_for 返回映射，而 ContextBuilder 只接受序列，导致实际任务提示丢失记忆。单个动作的参数常被当成最终目标，首个物品别名与语言模型的一次建议都可能遗漏后续条件。

## 核心实现逐项对照

以下链接固定到本次核查的源码版本。每项查阅仓库许可文件，AutoGen 以代码许可为准。新改动独立实现，未复制外部源码或引入运行依赖。原有移植归属见项目引用记录。

### Dwinovo/minecraft-numen LGPL-3.0

[AgentLoop.java](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/agent/src/main/java/com/dwinovo/numen/api/agent/loop/AgentLoop.java) [GoalSteward.java](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/agent/src/main/java/com/dwinovo/numen/api/agent/goal/GoalSteward.java) [Compactor.java](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/agent/src/main/java/com/dwinovo/numen/api/agent/memory/Compactor.java)

step 先检查运行与挂起状态，GoalSteward 在结束时判定且丢弃旧目标的回调，Compactor 按近期预算切分。沿用代际隔离，避免另外调用裁判模型。

### mindcraft-bots/mindcraft MIT

[item_goal.js](https://github.com/mindcraft-bots/mindcraft/blob/e1c1fc3ffa481506c2445fc639e16dba504b5920/src/agent/npc/item_goal.js)

getChildren 将工具加入前置，executeNext 会记住失败节点并移动。保留现有依赖求解器，增加候选成本比较。

### mindcraft-ce/mindcraft-ce MIT

[executor.js](https://github.com/mindcraft-ce/mindcraft-ce/blob/6cfb4c402cb30e5179238666e482b62e1183abec/src/agent/agents/executor.js) [skills.js](https://github.com/mindcraft-ce/mindcraft-ce/blob/6cfb4c402cb30e5179238666e482b62e1183abec/src/agent/library/skills.js)

executeTask 将上次错误带入有限重试，collectBlockResult 将选块和拾取分开。复用反馈设计，拒绝运行模型生成的程序。

### MineDojo/Voyager MIT

[voyager.py](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/voyager/voyager.py) [critic.py](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/voyager/agents/critic.py)

step 结合事件、箱子和裁判反馈，解析失败会消耗重试次数。用状态差分提供证据，避免执行生成代码和回滚世界。

### MineDojo/MineDojo MIT

[base.py](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/minedojo/tasks/meta/base.py) [sim.py](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/minedojo/sim/sim.py)

分别处理上次观测、当前观测与成功谓词。借鉴独立验收，保持现有实时 Bridge。

### langchain-ai/langchain MIT

[factory.py](https://github.com/langchain-ai/langchain/blob/f2904444fb3cb8fed68116f858ccfff21c9f152f/libs/langchain_v1/langchain/agents/factory.py)

compose_two 封装异步模型调用，重试时重置旧命令。无效工具调用也有对应错误结果。用统一执行边界处理验证。

### langchain-ai/langgraph MIT

[_loop.py](https://github.com/langchain-ai/langgraph/blob/288f4046d72b2af31b1c5a9b3b8f5ce6a97ed0db/libs/langgraph/langgraph/pregel/_loop.py)

tick 处理步数、中断和已完成写入，after_tick 才合并写入。采用进程内快照，游戏交付有外部副作用，不能直接重放。

### openai/openai-agents-python MIT

[turn_resolution.py](https://github.com/openai/openai-agents-python/blob/f6a4ffba148ffb5383be51f3e37232db67352e0c/src/agents/run_internal/turn_resolution.py) [tool_execution.py](https://github.com/openai/openai-agents-python/blob/f6a4ffba148ffb5383be51f3e37232db67352e0c/src/agents/run_internal/tool_execution.py)

先判断工具结果能否结束当前轮，取消清理也有进度上限。保留现有独占 Scheduler 和真实停止回执。

### microsoft/autogen MIT (LICENSE-CODE)

[_assistant_agent.py](https://github.com/microsoft/autogen/blob/8390985108cb1e3881f5f7297765758d8ad2540c/python/packages/autogen-agentchat/src/autogen_agentchat/agents/_assistant_agent.py)

_process_model_result 有工具迭代上限，反思可选。只在需要修复决策时再请求模型。

### crewAIInc/crewAI MIT

[agent_executor.py](https://github.com/crewAIInc/crewAI/blob/a3bed5bab0c9905644b5e0bd63b1ab06cf0bb150/lib/crewai/src/crewai/agents/agent_executor.py)

_create_todos_from_plan 维护依赖，过大的成功结果可延后读取。保留结构化短证据，避免落盘复制玩家数据。

### pydantic/pydantic-ai MIT

[_agent_graph.py](https://github.com/pydantic/pydantic-ai/blob/40d71fd3e05b5782d97efd25b4b3f1362d46e891/pydantic_ai_slim/pydantic_ai/_agent_graph.py)

consume_output_retry 独立记账，_unanswered 按调用标识剔除已应答项。沿用 Pydantic，单独限制意图修正。

### google/adk-python Apache-2.0

[base_llm_flow.py](https://github.com/google/adk-python/blob/1ae8dd33ed91f2d3d3cd4cafbea8f98f16ff357e/src/google/adk/flows/llm_flows/base_llm_flow.py) [runners.py](https://github.com/google/adk-python/blob/1ae8dd33ed91f2d3d3cd4cafbea8f98f16ff357e/src/google/adk/runners.py)

在事件之间检查 abort，恢复输入按调用标识匹配且不与新消息混用。保留任务 ID 与执行代际的区别。

## 选型

直接接入整套游戏 Agent 会引入新的世界执行端，无法直接承接当前技能取消回执。完整迁移至 LangGraph 适合多分支持久工作流，但需要额外处理世界变化与不可重放的动作。组合多个模型角色会串行占用同一推理服务。只引入单个 SDK 也要适配已有的多供应商 Decision 和流控。

选用现有 asyncio、Pydantic 与配方数据。在模型和技能之间加入可验证的目标表示，把执行与反馈收敛在一处。对可计算的步骤使用本地求解，保留模型逐步选择技能的开放路径。代价是自己维护生命周期、上限和兼容测试。上述成本是工程判断，未对外部框架进行同机性能排名。
