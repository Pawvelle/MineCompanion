# 系统架构图、Agent 工作流图与模块关系图

下列图按当前源码绘制，节点名称尽量与模块或类型一致。它们描述调用和数据关系，不表示某次实机演示已经跑通全部路径。

## 1. 系统架构图

```mermaid
flowchart TD
    Player["玩家"] --> MC["Minecraft Java 26.1 客户端"]
    Player --> Desktop["PySide6 桌面启动器"]

    MC --> Fabric["Fabric 客户端 Mod"]
    Fabric -->|"本机世界状态 world-pid.json"| Desktop
    Fabric <-->|"HTTP / WebSocket v1 回环"| ClientAPI["companion.client_api"]

    Desktop --> Worker["ControllerWorker 后台线程"]
    Worker --> Controller["ApplicationController"]
    CLI["main.py 源码入口"] --> Controller

    Controller --> ModelGW["ModelClient / providers"]
    ModelGW --> Llama["本地 llama-server"]
    ModelGW --> Online["在线模型适配器"]
    Llama --> GGUF["用户目录 GGUF"]

    Controller --> Agent["Agent"]
    ClientAPI --> Agent
    Agent --> Memory["Memory JSON"]
    Agent --> Runner["TaskRunner"]
    Agent --> Survival["SurvivalMonitor"]

    Runner --> ModelGW
    Runner --> Policy["WorldPolicy"]
    Runner --> Runtime["ActionRuntime"]
    Policy --> Runtime
    Runtime --> Registry["SkillRegistry"]
    Registry --> Scheduler["TaskScheduler"]
    Scheduler --> Game["HTTPGameClient"]
    Agent --> Game

    Game <-->|"回环 HTTP + Bridge Token"| Bridge["Node Mineflayer Bridge"]
    Bridge --> Actions["bridge/actions 动作模块"]
    Actions --> World["Minecraft 世界中的伙伴角色"]
```

阅读要点：

- 桌面和 CLI 共用 Controller，不各自实现一套 Agent。
- Fabric 面板不能直接调用技能，只能走客户端 API 进入 Agent。
- 模型输出不能直接到达 Bridge。
- 本地推理和在线适配器共用 `decide()`，但进程和费用边界不同。

## 2. Agent 工作流程图

```mermaid
flowchart TD
    Start["收到玩家消息"] --> Who{"是否授权玩家"}
    Who -->|否| ChatOnly["仅对话或只读查询"]
    Who -->|是| Classify["TaskManager 分类本轮发言"]

    Classify --> Stop{"停止或紧急停止?"}
    Stop -->|是| DoStop["scheduler.stop 递增 generation"]
    Stop -->|否| Hypo{"假设句?"}
    Hypo -->|是| ChatOnly
    Hypo -->|否| Mem{"本地记忆指令?"}
    Mem -->|是| MemReply["直接读写 Memory 并回复"]
    Mem -->|否| Resume{"恢复或带路?"}
    Resume -->|是| ResumeTask["核对条件后恢复暂停任务"]
    Resume -->|否| Plan["创建 TaskPlan"]

    Plan --> Observe["读取 State 并压缩观察"]
    Observe --> Filter["按任务过滤工具和内部目标"]
    Filter --> Decide["模型返回 Decision"]
    Decide --> Null{"tool 为空?"}
    Null -->|是| Ground["grounding 核对口头承诺"]
    Ground --> Reply["按核验结果生成回复"]

    Null -->|否| Internal{"obtain / locate / recipe?"}
    Internal -->|recipe| Recipe["只读配方回答"]
    Internal -->|locate| Survey["WorldPolicy.survey"]
    Internal -->|obtain| Bind["绑定物品与数量"]
    Bind --> Pursue["WorldPolicy.pursue 确定性执行"]

    Internal -->|注册技能| Act["ActionRuntime.act"]
    Pursue --> Act
    Survey --> Act
    Act --> Skill["Registry 校验权限参数超时"]
    Skill --> Sched["Scheduler 提交 Bridge 动作"]
    Sched --> After["再次观察"]
    After --> Verify["ExecutionVerifier 核验"]
    Verify --> Done{"目标完成或需等待/失败?"}
    Done -->|继续| Observe
    Done -->|结束| Reply

    DoStop --> Reply
    ChatOnly --> Reply
    MemReply --> Reply
    ResumeTask --> Reply
    Recipe --> Reply
```

图中省略了生存监视、自动跟随和待办队列。它们与主循环并行，按节拍读取状态；一旦抢占，会推进代际并使当前计划失效或进入暂停栈。

## 3. 模块关系图

```mermaid
flowchart LR
    subgraph ui [交互]
        App["desktop.app"]
        Mod["client-mod"]
        Main["main.py"]
    end

    subgraph core [编排与智能体]
        Ctrl["controller"]
        Ag["agent"]
        TM["task_manager"]
        PL["planner"]
        WP["world_policy"]
        AR["action_runtime"]
        VF["verifier"]
        CX["context"]
        MEM["memory"]
        SV["survival"]
        IG["item_goal"]
        MD["mcdata"]
    end

    subgraph exec [执行边界]
        REG["registry"]
        SK["skills.catalog"]
        SCH["scheduler"]
        CL["client GameClient"]
        PR["processes"]
        MO["models / providers"]
    end

    subgraph game [游戏侧]
        BR["bridge/index.js"]
        ACT["bridge/actions"]
        PER["perception.js"]
    end

    App --> Ctrl
    Main --> Ctrl
    Mod --> Ctrl
    Ctrl --> Ag
    Ctrl --> PR
    Ctrl --> MO
    Ag --> TM
    Ag --> PL
    Ag --> MEM
    Ag --> SV
    Ag --> CX
    PL --> WP
    PL --> AR
    PL --> MO
    PL --> CX
    WP --> IG
    WP --> AR
    IG --> MD
    AR --> REG
    AR --> VF
    REG --> SK
    SK --> SCH
    SCH --> CL
    CL --> BR
    BR --> ACT
    BR --> PER
```

## 4. 一次动作的时序

```mermaid
sequenceDiagram
    participant P as 玩家
    participant A as Agent
    participant R as TaskRunner
    participant M as ModelClient
    participant W as WorldPolicy
    participant X as ActionRuntime
    participant S as SkillRegistry
    participant D as TaskScheduler
    participant B as Bridge
    participant V as ExecutionVerifier

    P->>A: 制作请求
    A->>R: create_plan / run_plan
    R->>M: decide(过滤后的工具)
    M-->>R: Decision obtain
    R->>W: pursue
    loop 每一步
        W->>X: observe
        X->>B: GET /state
        B-->>X: State
        W->>X: act(collect/craft/...)
        X->>S: run
        S->>D: start
        D->>B: POST /actions
        B-->>D: 动作终态
        D-->>S: SkillResult
        X->>B: GET /state
        X->>V: verify(前后状态)
        V-->>X: 证据与是否可恢复
    end
    R-->>A: TaskPlan 终态
    A-->>P: 基于证据的回复
```

若模型选择的是 `follow` 这类持续技能，时序在 Bridge 返回 `running` 后结束本轮规划，后续由调度器监控，而不是在 `pursue` 循环里等待玩家停下。

## 5. 使用这些图时要注意

- 图中的在线模型适配器表示代码路径存在，不表示课程任务调用过付费 API。
- `recipe` 只回答做法，不能代替 `obtain` 完成制作。
- 预览版公开说明仍把伙伴加入世界和游戏内任务标为未验证；图中的 Bridge 到 Minecraft 是设计路径，现场是否接通要单独确认。
