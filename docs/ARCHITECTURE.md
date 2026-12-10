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

Agent 将最新玩家消息、有限观察、技能描述和短期记忆交给统一 ModelClient。Python 负责感知整理（`ContextBuilder`）、基于 `minecraft-data` 26.1 的 `ItemGoal` 资源依赖求解、`TaskRunner` 混合多步规划与重规划、`ExecutionVerifier` 客观状态校验、`SurvivalMonitor` 生存抢占/恢复及 Memory v2 / Persona。模型 JSON 决策只能选择已注册技能，非坐标类的物品合成/采集目标会过滤 `navigate_to` 与 `follow`，避免本地 4B 模型在首轮误调导航而跳过确定性依赖求解。

Registry 校验严格参数、权限及技能超时。Scheduler 统一串行持有游戏动作 ID；停止递增 generation，让在途的旧决策失效。Bridge 处理 HTTP、会话、动作 ID、幂等、互斥、取消、`registerDrain` 清理和超时，8 项动作位于 `bridge/actions/` 独立模块，Python `catalog.py` 显式注册对应的 10 项生产技能。Bridge Token 只用于本机回环通信。

Local 和 API 使用同一决策 Schema。Local 监管 llama.cpp，在线 API 在成功响应后才被标记 ready。Full 和 Lite 共用核心，差异仅在资源准备方式。接口见 [桌面合同](../contracts/frontend-api.md)、[Bridge 合同](../contracts/bridge-api.md) 和 [技能合同](../contracts/skill-protocol.md)。
