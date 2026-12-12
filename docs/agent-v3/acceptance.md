# MineCompanion v3 验收与使用指南

- 分支：`feature/agent-v3`（基于游戏内客户端基线 `2044027` 分支建立）
- 工作树：`/Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3`

---

## 一、v3 核心升级总览

1. **LLM 主导的认知循环与常识决策（Phase A & B）**
   - [audit.md](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/docs/agent-v3/audit.md)：定位 v2.1 中由固定 `ITEM_WORKFLOW_KEYWORDS`、`help_needed` 12 动词锁定及方向提示模板造成的认知局限。
   - [knowledge.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/knowledge.py)：通用资源分类（食物方块/动物、燃料、木材、矿石）、周围环境摘要与开放式指令识别。
   - 新增通用感知与食物获取能力：
     - [bridge/perception.js](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/bridge/perception.js)、[bridge/actions/collect.js](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/bridge/actions/collect.js)（作物成熟度与 `sweet_berry_bush` 采摘）
     - [bridge/actions/hunt.js](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/bridge/actions/hunt.js) 与 [companion/skills/hunt.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/skills/hunt.py)（被动动物安全狩猎）
     - [companion/skills/perception.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/skills/perception.py)（`scan_surroundings`）
     - [bridge/actions/explore.js](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/bridge/actions/explore.js) 与 [companion/skills/explore.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/skills/explore.py)（`category=food/wood/ore/any` 开放探索）
   - [planner.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/planner.py) & [verifier.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/verifier.py)：开放式请求不被强制吞入固定 `ItemGoal`、支持 `cognitive_mode`（`lightweight` / `advanced`）、补充作物收获掉落校验，并在 `scan_surroundings` / `explore_area(category="food")` 后继续由模型决策下一步采集或狩猎。

2. **智能任务切换与协作队列（Phase B）**
   - [task_manager.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/task_manager.py) & [agent.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/agent.py)：
     - 区分 `urgent_stop`、`resume`、`queue`（如「顺便帮我…」）、`supplement`、`chat` 与 `command`。
     - 新任务抢占旧任务时，系统安全中止底层动作并保留未完成的 `TaskPlan` 到 `paused_stack`，不再要求玩家手动先发「停止」。
     - 跟随期间闲聊保持连续跟随不中断；支持「继续刚才没完成的事情」恢复此前暂存任务。

3. **统一多供应商模型接入与自然对话（Phase C）**
   - [providers.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/providers.py)：统一适配 `local`（llama.cpp）、`openai`、`anthropic`、`gemini`（使用请求头 `x-goog-api-key` 鉴权，不写入 URL）、`deepseek` 及 `openai_compatible`，并提供异步 `check_model_connection` 探测与耗时统计。
   - [dialogue.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/dialogue.py)：移除 `explore_area` 参数错误时的机械「你能给我指个方向吗？」模板，补充常见食材与作物中文标签。

4. **轻量 PySide6 外部启动器与零配置游戏内发现（Phase D & E）**
   - [desktop/app.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/desktop/app.py)、[desktop/profiles.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/desktop/profiles.py)、[desktop/secrets.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/desktop/secrets.py)：提供供应商/模型/认知模式配置、系统钥匙串（Keychain）安全存储 API Key（不落盘 JSON）、本地 `.gguf` 与 `llama-server` 选择、异步「测试模型连接」、一键启动/停止/安全重启生效及运行诊断日志。
   - [client_discovery.py](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/companion/client_discovery.py) & [CredentialFile.java](file:///Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3/client-mod/src/main/java/com/minecompanion/client/core/CredentialFile.java)：后端与启动器原子写入 0600 权限 `~/.minecompanion/active-client.json`；Fabric 客户端优先自动发现并解析 `bot_username`，无需手动翻找 `.local/client-v1-*.json`。

---

## 二、自动化与本地实测验证结果

1. **Ruff 静态检查**：
   - `ruff check companion desktop main.py tests` -> **通过（All checks passed）**
2. **Python 测试套件**：
   - `MC_TEST_BRIDGE=1 QT_QPA_PLATFORM=offscreen MINECOMPANION_NO_KEYRING=1 pytest --ignore=tests/test_client_api.py -q` -> **192 passed**（含 `tests/test_v3_cognitive.py`、`tests/test_providers_v3.py`、`tests/test_launcher.py`、`tests/test_client_discovery.py`、`tests/test_frontend.py`）。
   - 注：`minecompanion` Conda 环境未安装 `aiohttp`，因此 `tests/test_client_api.py` 在该命令中被排除；`/opt/anaconda3/bin/python` 环境具备 `aiohttp 3.13.2` 与 `PySide6`，用于运行启动器与客户端 HTTP/WS 接口。
3. **Node.js Bridge 测试**：
   - `node --test tests/node/*.test.cjs` -> **37 passed / 0 failed**。
4. **Java Fabric Client Mod 构建与单测**：
   - `JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home ./gradlew test build --rerun-tasks --offline` -> **BUILD SUCCESSFUL**，JUnit XML 统计 **17 passed / 0 failed / 0 skipped**（含 `CredentialDiscoveryTest`）。
   - 最新制品已同步至 `PrismLauncher/instances/MineCompanion-Fabric-26.1/minecraft/mods/minecompanion-client-0.1.0.jar`。
5. **本地真实 `Qwen3.5-4B-Q4_K_M.gguf`（`llama-server` + `agent-v3`）实测样本**：
   - 第 1 轮「帮我砍 2 个橡木原木」：`model_calls=1`，执行 `collect_block`，回复：`2 个橡木原木已经准备好了，在我背包里。`
   - 第 2 轮「先跟我走一会儿」：`model_calls=1`，执行 `follow`，`action_running="follow"`，回复：`已开始跟随 Steve。`
   - 第 3 轮「你觉得这附近风景怎么样？」：`model_calls=1`，保持 `follow` 持续运行不中断，回复：`可见食物方块：甜浆果丛；附近动物：cow(9.0m)；可见木材：橡木原木。`
   - 第 4 轮「我有点饿了，去附近找点吃的吧」：`model_calls=2`，自主从 `follow` 切换并串联 `explore_area` -> `collect_block`，回复：`采集 甜浆果丛 成功，背包净增 64`。
   - 第 5 轮「随便在周围逛逛看看有什么好东西」：`model_calls=1`，执行 `explore_area`，未再索要方向或复读提示。

---

## 三、启动方式说明

### 1. 启动 MineCompanion Launcher（推荐）

使用带有 `aiohttp`、`PySide6` 与系统钥匙串支持的 Python 环境启动：

```sh
cd /Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3
PATH="/opt/anaconda3/envs/minecompanion/bin:$PATH" /opt/anaconda3/bin/python -m desktop.app
```

1. 在「模型配置」选择供应商（默认 `local`），按需填写模型/Key 并点击「测试模型连接」。
2. 在「游戏与伙伴」填写 LAN 端口、主玩家名（如 `Pawvelle`），建议取消勾选原版聊天栏冗余播报。
3. 点击「一键启动」即可自动拉起模型与 Bridge，并生成 `~/.minecompanion/active-client.json`。

### 2. CLI 后端启动方式（保留兼容）

```sh
cd /Users/joey/Documents/Projects/MineCompanion/.worktrees/agent-v3
PATH="/opt/anaconda3/envs/minecompanion/bin:$PATH" /opt/anaconda3/bin/python main.py \
  --edition full --provider local --auth offline --port <LAN端口> \
  --owner <主玩家ID> --bot-username MineCompanion --client-port 0 --no-native-chat
```

### 3. 游戏内使用

- 请确保重新启动 Prism Launcher 实例 `MineCompanion-Fabric-26.1` 以加载最新同步的 `minecompanion-client-0.1.0.jar`。
- 进入世界并开放局域网后，按 `G` 打开完整面板或 `Y` 快速对话，客户端会自动识别 `~/.minecompanion/active-client.json` 并连接。

---

## 四、已知限制与待续事项

- 在线模型供应商（OpenAI / Anthropic / Gemini / DeepSeek / OpenAI-compatible）在本轮自动化验收中均通过本地回环 HTTP Stub 验证；**未在未经授权的情况下调用真实付费 API**。若需进行线上强模型与本地 4B 的真实世界对比测试，可在 Launcher 中填入已授权 API Key 后直接切换运行。
- 当前更新的 Mod JAR 需玩家重启一次游戏内的 `MineCompanion-Fabric-26.1` 实例并重新开启局域网端口后生效。
