# MineCompanion 游戏内 Fabric 26.1 客户端

## 1. 概述与架构设计

`client-mod/` 为 MineCompanion v2.1 提供 Minecraft Java Edition `26.1`（Fabric）游戏内客户端。Java 仅负责游戏内界面、本机异步通信与交互逻辑；全部智能体规划、对话记忆、协作状态和技能执行仍由 Python 后端（基线 `fbddc0a`）及 Node.js Mineflayer Bridge 负责。客户端**不要求**服务端安装 Mod。

### 模块分层

1. **纯 Java 核心层 (`com.minecompanion.client.core.*`)**
   - `CredentialFile` / `SecretRedactor`：解析 `.local/client-v1-<端口>.json`，校验 `127.0.0.1` 回环地址，支持目录自动扫描、`-Dminecompanion.localDir` / `MINECOMPANION_LOCAL_DIR`、以及后端换端口重启后的父目录回退查找；`toString()` 与日志脱敏屏蔽 Bearer Token。
   - `ClientModels` / `ClientJsonParser` / `ErrorLocalizer`：不可变数据记录与容错 JSON 解析，严格区分 `null`（未知）与 `0.0`，忽略新增未知字段，将 HTTP/WS 错误码本地化为自然中文提示。
   - `CompanionStore`：线程安全单一状态仓库，为完整聊天、快捷对话、HUD、资料/背包面板与设置界面共享；独立维护 `lastAppliedWsSeq`、`lastSnapshotSeq` 与 `historySeq`；合并 `chat.received`、`chat.delta` 与 `chat.completed` 避免重复气泡；严格按 `inventory_slots`（0 合成输出、1–4 合成格、5–8 护甲、9–35 普通背包、36–44 快捷栏、45 副手）构造只读库存视图，缺失 `inventory_slots` 时降级为聚合库存列表。
   - `CompanionApiClient`：基于 JDK 25 `HttpClient`（HTTP/1.1）与异步 `WebSocket`，全部请求携带 `Authorization: Bearer <token>` 且省略 `Origin`；仅调用 `GET /v1/snapshot`、`GET /v1/chat/history`、`GET /v1/config`、`POST /v1/commands`（`chat.send`、`task.stop`、`task.resume`、`config.update`）和 `WS /v1/events`；命令携带 UUID 幂等 ID 与同请求安全超时重试；WebSocket 只读订阅并在跳号、会话变更或断连时按退避重连。
   - `HelpCardLogic` / `TextWrapper` / `ClientPreferences`：6 种 `help.kind` 协作卡片数据模型、CJK/英文/长 URL 断行、本地界面偏好持久化（绝不保存 `token` 或 `session`）。

2. **Minecraft 26.1 / Fabric 适配层 (`com.minecompanion.client.mc.*`)**
   - `MineCompanionClientMod` / `MineCompanionKeys` / `CompanionSessionController`：注册 `G`（完整面板）与 `Y`（快捷对话）快捷键（仅在 `mc.screen == null` 时响应，不影响正常移动/挖掘/物品栏），定时自动发现凭证并通过 `Minecraft.execute(...)` 回到渲染线程更新 UI。
   - `CompanionChatScreen`（`G` 键）：现代深色/浅色主题居中面板，支持欢迎建议、平滑滚动与滚动条拖动、回复气泡悬停复制、轻量文字呈现动画、思考中提示、无边框原生 `EditBox`（原生中文 IME 候选框支持）与 Enter 发送 / Esc 关闭（关闭后不取消后台任务）。
   - `QuickChatScreen`（`Y` 键）：快捷栏上方轻量输入胶囊，无背景模糊，Enter 发送并立即恢复游戏视角，Esc 取消。
   - `CompanionHudOverlay`（`HudElementRegistry`）：右上角紧凑任务状态条与自动淡出的最新回复卡片（可在设置中关闭，完整面板打开时自动隐藏）。
   - `CompanionProfilePane` / `CompanionInventoryView` / `HelpRequestCard`：可折叠侧栏（「状态」与「背包」页签），使用 `BuiltInRegistries.ITEM`、`ItemStack` 与 `GuiGraphicsExtractor.item/itemDecorations` 原生只读绘制伙伴库存（绝不读取本地玩家背包），展示已知剩余耐久，绝不伪造最大耐久、NBT、附魔或氧气值；`waiting_for_player` 时展示紧凑协作请求卡片（「跟我去」「继续任务」「停止任务」）。
   - `CompanionSettingsScreen`：连接/凭证管理（文件或 `.local` 目录）、HUD/主题/缩放偏好，以及冻结公开参数 `native_chat`、`max_steps`（1–30）、`eat_threshold`（1–19）实时更新。

## 2. 冻结接口映射 (`contracts/client-api-v1.md`)

| 客户端能力 | 后端端点 / 命令 / 事件 | 说明 |
|---|---|---|
| 初始化与状态同步 | `WS /v1/events` (`state.snapshot`), `GET /v1/snapshot` | 首连与会话切换重置光标，旧快照不覆盖更新状态 |
| 历史与公开配置 | `GET /v1/chat/history`, `GET /v1/config` | 历史仅按 ID 合并消息，不覆盖 WS 游标 |
| 聊天输入与快速指令 | `POST /v1/commands` (`chat.send`), `chat.received` / `chat.delta` / `chat.completed` | 去空白前 <= 512 码点；`chat.delta` 为整段非逐 Token 流式 |
| 任务控制 | `POST /v1/commands` (`task.stop`, `task.resume`), `task.*` 事件 | `task.stop` 后核对快照，绝不伪造任务状态 |
| 协作求助响应 | `task.help_requested` + `chat.send("跟我去")` / `task.resume` / `task.stop` | 仅展示后端真实 `help` 字段 |
| 运行配置更新 | `POST /v1/commands` (`config.update`), `config.updated` | 仅限 `native_chat`, `max_steps`, `eat_threshold` |

## 3. 构建命令

```bash
cd client-mod
JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home ./gradlew build test
```

产物：`client-mod/build/libs/minecompanion-client-0.1.0.jar`。

## 4. Prism Launcher 安装与连接说明

> 请新建独立 Fabric `26.1` 实例（例如 `MineCompanion-Fabric-26.1`），**不要修改**现有 Vanilla 实例（`MineCompanion`、`MineCompanion-Test`、`MineCompanion-V2-Bench`）及其世界存档。

1. **创建实例**：在 Prism Launcher 中点击「添加实例」→ Minecraft 版本选择 `26.1` → 模组加载器选择 `Fabric Loader`（`>= 0.18.4`，推荐 `0.20.1`）→ 名称填 `MineCompanion-Fabric-26.1`。
2. **Java 设置**：实例设置 → Java → 选择 JDK 25（本机已验证：`/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home/bin/java`）。
3. **安装 Mod**：打开实例的 `mods/` 目录，放入以下两个 JAR：
   - Fabric API `0.145.1+26.1`（本机 Gradle 已缓存：`/Users/joey/.gradle/caches/modules-2/files-2.1/net.fabricmc.fabric-api/fabric-api/0.145.1+26.1/88edb9dfcda202a8bdf4ea77b6a8ced41481734/fabric-api-0.145.1+26.1.jar`）
   - 本客户端 Mod：`client-mod/build/libs/minecompanion-client-0.1.0.jar`
4. **（推荐）配置自动读取后端 `.local/` 凭证目录**：
   - 在 Prism Launcher 实例设置 → Java → JVM 参数中添加：
     `-Dminecompanion.localDir=/Users/joey/Documents/Projects/MineCompanion/.local`
     （若从 `feature/agent-v2` worktree 启动后端，请指向对应启动目录的 `.local` 路径）；或者进入游戏后按 `G` →「设置」→ 填入该 `.local` 目录路径并点击「连接」。
5. **启动 Minecraft 并开放 LAN**：
   - 启动 `MineCompanion-Fabric-26.1`，进入或新建世界，按 `Esc` →「对局域网开放」，记录 LAN 端口号（例如 `63374`）。
6. **启动 Python v2.1 后端**：
   ```bash
   python main.py --edition full --provider local --auth offline --port <LAN端口> \
     --owner <你的Minecraft用户名> --bot-username MineCompanion --client-port 0 --no-native-chat
   ```
   后端将在启动目录生成 `.local/client-v1-<端口>.json`，客户端会自动扫描并连接（状态点变为绿色）。

## 5. 自动化测试与启动冒烟报告

### 自动化测试（Java / JUnit 5，JDK 25）

执行命令：
```bash
cd client-mod
JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home ./gradlew build test --offline --no-daemon
```

| 测试类 | 用例数 | 状态 | 覆盖内容 |
|---|---:|---|---|
| `ContractExamplesReplayTest` | 3 | 通过 | 完整回放 `contracts/client-api-v1.examples.json` 主例、`equipment_session`（无重复计数与耐久 131/47）、`return_session.journal` |
| `CompanionStoreSyncTest` | 6 | 通过 | 序号跳号/去重、历史 seq 隔离、旧快照拒绝、`chat.delta+completed` 合并、`null` vs `0.0`、缺失 `inventory_slots` 降级、Token 脱敏、目录与父目录凭证回退 |
| `CompanionApiClientIntegrationTest` | 2 | 通过 | Loopback HTTP/RFC6455 WS 服务器、Bearer 认证、无 Origin 头、4 种冻结命令及 409 本地化提示 |
| `InventoryAndHelpViewModelTest` | 2 | 通过 | 槽位 0–45 映射与主手引用不重复计数、全部 6 种 `help.kind` 协作逻辑 |
| `TextWrapperTest` | 2 | 通过 | 中英文混排换行、代理对 Emoji 与超长 URL 截断 |
| `RealPythonClientApiE2ETest` | 1 | 通过 | 启动真实 `companion.client_api.serve_client` + `ApplicationController(simulated=True)` + `.local/client-v1-*.json`，验证中文 `chat.send`、任务状态、`task.stop`、`config.update` 与重连 |
| **合计** | **16** | **16/16 通过** | **0 失败，0 跳过** |

### Minecraft 26.1 Fabric 启动冒烟测试

执行命令：
```bash
cd client-mod
JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home ./gradlew runClient --no-daemon
```

实测日志（`client-mod/run/logs/latest.log`）：
- `Loading Minecraft 26.1 with Fabric Loader 0.20.1`
- 加载 `fabric-api 0.145.1+26.1` 与 `minecompanion_client`（共 50 个模组）
- `[Render thread/INFO] (minecompanion_client) MineCompanion client mod initialized.`
- 成功完成资源加载、OpenAL 初始化与贴图图集构建，无 `minecompanion_client` 报错。

## 6. 真实 Minecraft LAN 验收清单（19 项）

> 以下清单需在真实 Prism Launcher Fabric 26.1 实例 + 开放 LAN 世界 + 本地 Qwen v2.1 后端环境下逐项实测并附截图：

- [ ] 1. Minecraft 正常启动并加载 Mod（Prism Launcher 实例实测待验证；`./gradlew runClient` 启动冒烟已通过）
- [ ] 2. 能够连接真实 v2.1 Python 后端
- [ ] 3. G 键正常打开完整聊天界面
- [ ] 4. Y 键正常打开快捷对话
- [ ] 5. 能够正确输入中文并发送消息
- [ ] 6. 本地 Qwen 智能体通过游戏内独立面板回复
- [ ] 7. 原版 T 键聊天栏不会重复收到智能体私聊（`--no-native-chat`）
- [ ] 8. 玩家能够通过面板让智能体跟随
- [ ] 9. 关闭面板后智能体继续执行任务
- [ ] 10. 跟随期间可以继续聊天
- [ ] 11. 停止与恢复按钮控制真实游戏动作
- [ ] 12. 生命值、饥饿值、坐标与真实游戏状态一致
- [ ] 13. 背包、快捷栏、主副手及工具耐久正确显示
- [ ] 14. 实际给予智能体物品后库存界面刷新
- [ ] 15. 智能体请求石镐或玩家带路时正确展示协作信息
- [ ] 16. 后端断线后正确提示并支持重连
- [ ] 17. 重新打开界面时无重复消息及错误状态
- [ ] 18. 不影响原版 Minecraft 游戏操作
- [ ] 19. 不同 GUI Scale 和窗口尺寸下界面无明显布局问题

## 7. 已知限制与参考声明

- **冻结 v1 接口边界**：不支持运行时切换模型或供应商；`chat.delta` 为完整回复后发出的整段文本而非逐 Token 流式输出（客户端仅做轻量局部呈现动画）；不提供氧气值、最大耐久、NBT、附魔列表与选中快捷栏索引。
- **第三方参考**：界面分层与交互设计参考了 `Dwinovo/minecraft-numen`（提交 `051c8e8efe982a6b3ef49a08af7b50262576d1bf`，LGPL-3.0）及 `docs/adr/ui/`；`client-mod/` 为 MIT 独立洁净室实现，未复制任何 Numen 源码。
