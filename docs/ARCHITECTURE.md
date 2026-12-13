# 架构

```mermaid
flowchart TD
    CLI["CLI"] --> Controller["Application Controller"]
    Fabric["Fabric Mod 0.1.14"] <-->|"本机 HTTP / WebSocket v1"| Controller
    Fabric -->|"本机世界状态"| Qt
    Qt["PySide6"] --> Worker["后台 asyncio Worker"]
    Worker --> Controller
    Controller --> Agent["Agent"]
    Agent --> Model["Model Gateway"]
    Model --> Local["本地 llama.cpp"]
    Model --> API["在线模型适配器"]
    Agent --> Memory["JSON Memory"]
    Agent --> Plan["TaskRunner / WorldPolicy"]
    Plan --> Runtime["ActionRuntime"]
    Runtime --> Registry["SkillRegistry"]
    Registry --> Scheduler["TaskScheduler"]
    Scheduler --> Game["GameClient"]
    Agent --> Game
    Game --> Bridge["Node.js Mineflayer Bridge"]
    Bridge --> Actions["独立游戏动作"]
    Actions --> World["Minecraft Java 26.1"]
```

`main.py` 和 `desktop/app.py` 仅组装参数与展示。Application Controller 统一持有 Agent 生命周期、模型和游戏连接及清理，并暴露状态、库存、日志和技能快照。Qt 主线程绘制，经 worker 调用 Controller；MockController 用同样的运行和调度路径，但连接的是内存替身。

Agent 将最新玩家消息、有限观察、技能描述和短期记忆交给统一 ModelClient。Python 负责感知整理（`ContextBuilder`）、基于 `minecraft-data` 26.1 的 `ItemGoal` 资源依赖求解、`TaskRunner` 混合多步规划与重规划、`ExecutionVerifier` 客观状态校验、`SurvivalMonitor` 生存抢占/恢复及按身份和存档隔离的记忆与人格。模型 JSON 决策只能选择已注册技能，非坐标类的物品合成/采集目标会过滤 `navigate_to` 与 `follow`，避免本地 4B 模型在首轮误调导航而跳过确定性依赖求解。

Registry 校验严格参数、权限及技能超时。Scheduler 统一串行持有游戏动作 ID；停止递增 generation，让在途的旧决策失效。Bridge 处理 HTTP、会话、动作 ID、幂等、互斥、取消、`registerDrain` 清理和超时，动作位于 `bridge/actions/` 独立模块，Python `catalog.py` 显式注册生产技能。Bridge Token 只用于本机回环通信。

Local 和 API 使用同一决策 Schema。Local 监管 llama.cpp，在线 API 在成功响应后才被标记 ready。Full 和 Lite 共用核心，差异仅在资源准备方式。接口见 [桌面合同](../contracts/frontend-api.md)、[Bridge 合同](../contracts/bridge-api.md) 和 [技能合同](../contracts/skill-protocol.md)。

## 客户端与记忆边界

Fabric 原子发布本机世界状态，启动器验证时效、进程和集成服务器状态。启动后按会话发布活动凭证，面板通过[客户端 API v1](../contracts/client-api-v1.md)读取快照并订阅事件。Bridge 控制凭证、客户端凭证、模型密钥与游戏账号分别管理。皮肤绑定和存档摘要仅在本机协作。

[规划与运行](agent-v3/embodied-runtime.md)将目标、前置条件和游戏动作分开。动作结果按观测、背包及回执核验，再用于后续决策。[长期记忆](client/memory.md)区分玩家偏好、玩家讲述的往事和可核验的活动。模型生成的回复不能作为活动证据。
