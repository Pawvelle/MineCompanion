# 架构

[建筑工作台](architect/ARCHITECTURE.md)在现有 PySide6 窗口内运行。它与下图中的生存伙伴共享
Controller 的调度槽。集成服务器负责受限建筑事务。资料查询、配方编译和预览不具备施工权限。

```mermaid
flowchart TD
    CLI["源码 CLI"] --> Controller["Application Controller"]
    Fabric["Fabric Mod 0.1.14"] <-->|"本机 HTTP / WebSocket v1"| Controller
    Fabric -->|"本机世界状态"| Qt
    Qt["PySide6"] --> Worker["后台 asyncio Worker"]
    Worker --> Store["ModelStore"]
    Store --> GGUF["用户目录中的 GGUF"]
    Worker --> Controller
    Controller --> Agent["Agent"]
    Agent --> Model["Model Gateway"]
    Model --> Local["本地 llama.cpp"]
    Local --> GGUF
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

桌面发行版从 `scripts/desktop_entry.py` 进入 `desktop/app.py`，源码 CLI 从 `main.py` 启动。Application Controller 统一持有 Agent 生命周期、模型和游戏连接及清理，并暴露状态、库存、日志和技能快照。Qt 主线程绘制，经 worker 调用 Controller。MockController 使用相同的运行和调度路径，连接的是内存替身。

Agent 将最新玩家消息、有限观察、技能描述和短期记忆交给统一 ModelClient。Python 负责感知整理（`ContextBuilder`）、基于 `minecraft-data` 26.1 的 `ItemGoal` 资源依赖求解、`TaskRunner` 混合多步规划与重规划、`ExecutionVerifier` 客观状态校验、`SurvivalMonitor` 生存抢占/恢复及按身份和存档隔离的记忆与人格。模型 JSON 决策只能选择已注册技能，非坐标类的物品合成/采集目标会过滤 `navigate_to` 与 `follow`，避免本地 4B 模型在首轮误调导航而跳过确定性依赖求解。

Registry 严格校验参数、权限及技能超时。Scheduler 串行调度游戏动作并持有动作 ID，停止时递增 generation，让在途的旧决策失效。Bridge 处理 HTTP、会话、动作 ID、幂等、互斥、取消、`registerDrain` 清理和超时，动作位于 `bridge/actions/` 独立模块，Python `catalog.py` 显式注册生产技能。Bridge Token 只用于本机回环通信。

本地与在线模型使用同一决策 Schema。LocalProvider 连接 llama.cpp，在线 API 在成功响应后才被标记 ready。桌面版统一加载 `configs/default.yaml` 和用户设置。Full、Lite 仅保留为源码兼容配置。接口见[桌面合同](../contracts/frontend-api.md)、[Bridge 合同](../contracts/bridge-api.md)和[技能合同](../contracts/skill-protocol.md)。

## 程序文件与用户数据

`scripts/freeze.py` 使用 PyInstaller onedir 打包 Python、Qt、PySide6、Shiboken 和应用代码。程序通过 `companion/paths.py` 定位运行时和资源。源码运行时从仓库读取资源并使用开发环境的 Node.js。安装后从下列位置读取文件，移动程序无需改写用户配置中的内置引擎路径。

| 用途 | macOS | Windows |
| --- | --- | --- |
| 只读资源 | `MineCompanion.app/Contents/Resources` | 安装目录下的 `_internal` |
| Node.js 和 llama.cpp | `MineCompanion.app/Contents/Frameworks/runtime` | 安装目录下的 `_internal\runtime` |
| 配置 | `~/Library/Application Support/MineCompanion` | `%APPDATA%\MineCompanion` |
| 用户数据 | `~/Library/Application Support/MineCompanion` | `%LOCALAPPDATA%\MineCompanion` |
| 缓存 | `~/Library/Caches/MineCompanion` | `%LOCALAPPDATA%\MineCompanion\Cache` |
| 日志 | `~/Library/Logs/MineCompanion` | `%LOCALAPPDATA%\MineCompanion\Logs` |

只读资源包含 `bridge/` 和生产依赖、`client-mod/build/libs/` 下的 Mod 与 Fabric API、配置、品牌资源、清单及[第三方声明](DISTRIBUTION_LICENSES.md)。`companion/processes.py` 使用内置 Node.js 启动 Bridge，按需启动并监管 `llama/llama-server`。高级用户可指定外部推理服务程序的绝对路径。

桌面端可以在没有模型时启动。用户明确选择下载后，`companion/model_store.py` 的 ModelStore 按[模型清单](../models/manifest.json)固定的仓库、revision 和文件名流式下载 Qwen3.5-4B Q4_K_M。下载、续传和校验在后台执行，未完成的文件以 SHA-256 区分并带有 `.part` 后缀。通过大小和 SHA-256 校验后才发布正式文件。默认存储位置是用户数据目录下的 `models/`，可更改或迁移。导入已有 GGUF 时直接引用原文件。升级客户端时，模型与程序目录相互独立。

发行版在配置目录保存 `launcher-config.json`。新配置缺失时从旧共享目录读取设置，保存时保留旧文件。在线模型密钥按供应商与规范化服务地址隔离，旧版只按供应商保存的条目不会自动填入新版。通过 macOS 钥匙串或 Windows 凭据管理器保存，系统凭据服务不可用时只在内存中保留。

## 客户端与记忆边界

[客户端 Mod](../client-mod/README.md) 与桌面端沿用同一用户的共享目录。macOS 使用 `~/.minecompanion`，Windows 使用 `%USERPROFILE%\.minecompanion`。开发联调如需隔离，可将 Java 与 Python 的环境变量 `MINECOMPANION_HOME` 设为同一个绝对路径。此变量也会重定向桌面端的配置、用户数据、缓存和日志目录。

- Mod 原子发布 `world-<pid>.json`。桌面端验证时效、进程和集成服务器状态，仅使用本机回环地址自动连接已对局域网开放的兼容世界。可选的 `saveKey` 在本机匹配存档记忆。
- 伙伴启动后，后端按会话发布 `active-client.json`。面板通过[客户端 API v1](../contracts/client-api-v1.md)读取快照并订阅事件。该文件含会话凭证，不能公开。Bridge 控制凭证、客户端凭证、模型密钥与游戏账号分别管理。
- `companion-skin.json` 和 `skin-session.json` 供本机渲染和会话绑定使用。

发行版的记忆文件位于用户数据目录下的 `memory.json` 和 `memory.json.d/`。源码模式默认使用仓库的 `.local/`。停止伙伴后，可在桌面发行版的「设置 → 高级选项 → 伙伴记忆 → 从源码版导入…」选择旧仓库根目录。确认后复制可识别的记忆文件，保留原文件并跳过已有目标。

[规划与运行](agent-v3/embodied-runtime.md)将目标、前置条件和游戏动作分开。动作结果按观测、背包及回执核验，再用于后续决策。[长期记忆](client/memory.md)区分玩家偏好、玩家讲述的往事和可核验的活动。模型生成的回复不能作为活动证据。
