# 架构

```mermaid
flowchart TD
    CLI["CLI"] --> Controller["Application Controller"]
    Qt["PySide6"] --> Worker["后台 asyncio Worker"]
    Worker --> Controller
    Controller --> Agent["Agent"]
    Agent --> Model["Model Gateway"]
    Model --> Local["本地 llama.cpp"]
    Model --> API["OpenAI-compatible API"]
    Agent --> Memory["JSON Memory"]
    Agent --> Registry["SkillRegistry"]
    Registry --> Scheduler["TaskScheduler"]
    Scheduler --> Game["GameClient"]
    Agent --> Game
    Game --> Bridge["Node.js Mineflayer Bridge"]
    Bridge --> Actions["独立游戏动作"]
    Actions --> World["Minecraft Java 26.1"]
```

`main.py` 和 `desktop/app.py` 仅组装参数与展示。Application Controller 统一持有 Agent 生命周期、模型和游戏连接及清理，并暴露状态、库存、日志和技能快照。Qt 主线程绘制，经 worker 调用 Controller；MockController 用同样的运行和调度路径，但连接的是内存替身。

Agent 将最新玩家消息、有限观察、技能描述和短期记忆交给统一 ModelClient。Python 负责感知整理、受限步骤规划、执行及反馈。当前感知包含库存聚合、周边资源和实体样本。人格、长期记忆、主动行为和更深入反思是后续职责。模型 JSON 决策只能选择已注册技能。成功可明确请求继续，失败可调整方案，持续动作启动后由后台监控。

Registry 校验严格参数、权限及技能超时。Scheduler 统一串行持有游戏动作 ID；停止递增 generation，让在途的旧决策失效。Bridge 处理 HTTP、会话、动作 ID、幂等、互斥、取消和超时，每项实际动作位于独立模块。Bridge Token 只用于本机回环通信。

Local 和 API 使用同一决策 Schema。Local 监管 llama.cpp，在线 API 在成功响应后才被标记 ready。Full 和 Lite 共用核心，差异仅在资源准备方式。接口见 [桌面合同](../contracts/frontend-api.md)、[Bridge 合同](../contracts/bridge-api.md) 和 [技能合同](../contracts/skill-protocol.md)。
