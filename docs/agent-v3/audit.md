# MineCompanion v3 — 认知系统工程审查与开源架构笔记

基准提交：`2044027`（基于 `fbddc0a` 与游戏内客户端基线）。

## 一、实测问题的具体源码根因定位

### 1. 开放式探索与找食物指令（如「去附近找点吃的」「随便转转」）反复要求指明方向或提前退出
1. **领域概念缺失（`companion/planner.py:173-205`, `companion/mcdata.py:84-167`）**
   - `parse_goal_intent` 仅依赖 `CRAFT_VERBS` + `data.resolve_item_alias(text)`。
   - `ITEM_ALIASES_ZH` 仅枚举了 8 种具体食物名（面包、苹果、牛排等），没有「吃的」「食物」「水果」「肉」「庄稼」等泛化资源类别，导致 `"去附近找点吃的"` 与 `"随便在周围转一转"` 解析得到 `target_item=None`。
2. **上下文剥离 Schema + 参数报错硬映射（`companion/context.py:165-174`, `companion/registry.py:72-75`, `companion/dialogue.py:278-284`）**
   - `ContextBuilder.build_messages` 向模型隐藏了技能参数类型、枚举与取值范围，只传字段名列表（`"params": ["target", "distance", "strategy", "heading"]`）。
   - `ExploreAreaParameters`（`companion/skills/explore.py:16-21`）基于 `StrictModel`（`extra="forbid"`）严格约束 `target` 匹配 `^[a-z][a-z0-9_]{1,63}$`、`heading` 为 `0..3` 整数。
   - 当模型输出 `target="吃的"`、`heading="north"` 或额外字段时，`registry.py` 仅返回笼统的 `"技能参数无效。"`；`verifier.py:58` 将其标为不可恢复；最终 **`dialogue.py:278-284`** 把 `explore_area` + `"参数无效"` 直接映射为固定文本：**`"我还没确定该往哪儿找。你能给我指个方向吗？"`**。即使玩家随后回复「随便找」，下一轮仍触发同一路径并重复相同话术。
3. **Turn-1 确定性劫持导致未移动即缺料求助（`companion/planner.py:652-705`, `companion/item_goal.py:336-346`）**
   - 当模型第一轮调用 `explore_area(target="apple")` 等参数时，`planner.py:652-667` 会逆向推导 `plan.target_item`，随后因 `"explore"` 位于 `ITEM_WORKFLOW_KEYWORDS`（`planner.py:103`）而直接劫持进入 `_run_deterministic_item_goal`。
   - 对非方块物品（如 `apple`、`beef`），`item_goal` 找不到 `source_blocks`，`planner.py:1052-1061` 直接进入 `waiting_for_player` 向玩家索要物品，角色一步未动。
4. **底层探索与食物获取能力缺失（`bridge/perception.js:3-37`, `bridge/actions/explore.js:11-25`, `companion/skills/eat.py`）**
   - `perception.js` 仅采样 24 种木材/矿石/功能方块，对 `sweet_berry_bush`、农作物（`wheat`/`carrots`/`potatoes`/`beetroots`/`melon`/`pumpkin`）与可食用动物分类完全盲视。
   - 缺少安全狩猎被动食物动物的技能（`hunt_food`）、缺少综合周边环境感知技能（`scan_surroundings`）、`eat_food` 只能消耗背包已有食物。

### 2. 暂停 / 求助锁死与机械复读（`companion/agent.py`, `companion/dialogue.py`, `companion/context.py`）
- **`help_needed` 期间强行剥夺指令权限（`agent.py:265-270`, `planner.py:481-485`）**：当处于 `waiting_for_player` 时，若玩家消息未命中 `NEW_ACTION` 的 12 个前缀词，就会被强制标记为 `concurrent_chat=True`（`owner=False`），剥离全部可行动技能，智能体只能留在原求助分支内重复回复。
- **固定模板覆盖与记忆丢弃（`dialogue.py:202-290`, `context.py:227-228`）**：`task_reply()` 用固定模板替换模型总结；当 Prompt 接近预算时 `context.py` 会直接将 `memory_context` 清空，导致模型失去短期对话记忆而重复发言。

### 3. 硬编码规则抢占与缺少任务栈/排队（`companion/agent.py:46-76, 260-355`）
- `STOP` / `QUIET_CHAT` / `RESUME` / `GUIDE` / `WAYPOINT` / `NEW_ACTION` / `mining_knowledge` / `_try_memory_command` 在模型决策前就截断或改写输入。
- `switch_from_follow` 在 `2044027` 之前仅处理 `parse_goal_intent` 与精确坐标；缺少 `paused_stack`（暂停栈保留多步阶段成果）与 `task_queue`（用于「顺便帮我……」），每次切换任务都会粗暴覆盖 `self.paused_task = None`。

### 4. 模型接入与产品启动流程繁琐（`companion/models.py`, `companion/processes.py`, `desktop/app.py`, `client-mod`）
- `models.py` 仅支持单一 OpenAI-compatible `/chat/completions` 接口，尚未适配 Anthropic `/v1/messages`、Gemini 原生接口、DeepSeek/OpenAI 能力差异、连接测试与本地轻量/在线高级模式切换。
- 缺少独立的配置与生命周期启动器，且游戏内客户端此前需要用户定位 `.local/client-v1-<port>.json`。

---

## 二、开源参考实现架构笔记（洁净室 MIT 适配边界）

| 参考项目 | 参考版本 / 许可 | 核心吸收的架构机制 | 洁净室实现约定 |
|---|---|---|---|
| **Numen AI** (`Dwinovo/minecraft-numen`) | `051c8e8efe982a6b3ef49a08af7b50262576d1bf` · LGPL-3.0 | 1) 两变量状态机与单一中断/边界清理；2) 声明式 Inbox（`STEER`/`FOLLOW_UP`/`CONTROL`/`AMBIENT`）；3) 3 协议适配器 + 数据驱动 `Compat` 表 + 预流重试与真实 `ping` 连接测试；4) 串行 Tool 调用与急件中断合成回执 | **零源码复制**；全部以 Python + `httpx` / `asyncio` / `PySide6` 独立编写（MIT） |
| **Mindcraft** (`mindcraft-bots/mindcraft`) | MIT | 1) 轻量/高级认知分层与自由多轮工具探索循环；2) 供应商默认配置矩阵；3) 失败反思反馈注入 | 结合 MineCompanion `TaskScheduler` / `ExecutionVerifier` 安全约束独立实现 |
| **Numen MCP** (`Dwinovo/numen-mcp`) | 参考协议思路 | 工具标准化输入/结构化回执解耦脑端推理与游戏端执行 | 保留 MineCompanion Python ↔ Node Bridge 与 `client-api-v1` 边界，不引入外部 MCP Server 进程 |
