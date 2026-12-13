# MineCompanion v3 独立工程审计

2026-12-12 · macOS · feature/agent-v3

**结论为可以使用但仍有已知限制。** 开发者可以用这条分支继续验证本地模型、客户端和受控游戏任务。自动化、回环协议和本地推理通过。没有 v3 的 Minecraft 实机证据，不能认定为正式发布基线。模型可能在聊天中编造正在进行的动作，界面应以任务事件、背包和位置为准。

## 从 Git 还原开发范围

检查了四个工作树。主树 feature/core-integration 在 416c935，原有 README 修改保留。另两树 feature/agent-v2 与 feature/ingame-client 分别位于 fbddc0a、2044027。只在原本干净的 feature/agent-v3 工作树修改。远端初查没有同名分支。

[历史 LAN 记录](../agent-v2/acceptance-v2.1.md)以 60b7905 为测试起点，由 fbddc0a 冻结。记录覆盖普通难度的进食、交付、撤离、死亡重生、水岸脱困和协作采铁，也记录了失败。fbddc0a 到 2044027 的 48 个变更文件包括 Fabric 工程、API 回放、UI 和默认跟随与切换。后两项在 v3 六次提交前就已存在。2044027 到 df6bb1c 共改动 39 个文件，增加 3717 行、删除 138 行。

| 上一轮提交 | 代码和证据 |
|---|---|
| 1bcbdef | 认知问题分析与开源调研文档，未改变运行行为。 |
| 323c0b3 | 任务分类、暂停栈、队列、上下文、资源感知、食物与探索。测试使用了脚本决策和游戏替身，部分关闭确定性规划。动物字段、掉落类型和实际 Bridge 数组形状缺少跨层核对。 |
| f821474 | 新增原生 Anthropic、Gemini 适配及兼容协议，调整话术和 CLI。在线测试主要用 MockTransport。原本地探测可在未推理时返回通过。 |
| fb86cfd | 基于现有 ControllerWorker 的配置启动器。原桌面依赖未声明钥匙串库，重复启动与异步失败可能丢失服务清理句柄。 |
| 240b7f6 | 后端发现文件、Java 凭证读取和测试。旧实现未检查退出 PID，重连依赖错误文本，启动器重启复用事件会话。 |
| df6bb1c | 旧验收指南。192 项通过时排除了客户端 API，不能作为完整验收。 |

## 挂起调查和资源归属

在 minecompanion Conda 环境按已有 requirements.txt 补齐 aiohttp 3.14.5 及依赖，typing-inspection 从 0.4.5 对齐到 0.4.2。未更改 base。初次对 df6bb1c 全量运行 pytest -vv，12 秒线程栈诊断、90 秒外部时限，197 项在 17.58 秒内通过。**原现场没有留存可关联的任务栈，不能确定上次中止的具体测试或唯一根因。**

可复现的故障注入使用原 test_planning_phase_stop_cancels_inflight_model_and_reports_planning_cancel。仅让 MockBridge.state 返回带 edible_source=true 的牛实体并按 State 校验。0.5 秒采样显示 tests/test_agent_lifecycle.py 原第 114 行等待 model.entered.wait()，底层 Future pending。生产者 Agent.handle → _handle 原第 297 行 → game.state → State.model_validate 因 entities.0.edible_source 为 extra_forbidden 已退出，模型不会再置位。未改动的原测试没有动物输入。字段修复后同一注入正常返回。新增测试直接以 Node observe 和模拟世界向 Python 严格模型传输 JSON。

- Event 门闩及动作开始轮询增加 5 秒界限。故意阻塞的取消测试仍保留，受技能、调度或外部时限保护。Agent.run 按取消信号结束，取消聊天、生存、跟随、恢复任务并关闭 Scheduler。持续动作丢失终态时在动作预算后再给 1 秒，随后请求取消。代际检查与未确认取消隔离继续生效。
- Controller 就绪预算含连接时限和加载开销，停止等待最多 30 秒。正常 CLI 持续服务由 Ctrl+C 或 SIGTERM 触发退出。Node 版本探测、Bridge 就绪、模型加载及受管子进程回收都有时限。只操作本次持有的句柄。安装器限制 npm 和 curl 等待。未重装已有 node_modules，未重新下载推理包。
- API 限制并发停止确认、订阅等待和关闭握手。保留只读 WS、心跳、序号回放、会话边界、命令去重及 409 冲突语义。桌面串行管理启停，监看 runner 退出并关闭 AsyncExitStack。重启更换事件历史、会话和随机凭证。关窗取消探测并等待回收。强制断电、强杀父进程和不响应取消的第三方组件仍无绝对回收保证。
- 结束时对比 lsof 的 TCP LISTEN 进程、PID、地址和端口，与开始时一致。没有新增项目 Python、Node、llama-server、Gradle、测试进程或活动凭证。未清理其他程序。测试使用独立的 MINECOMPANION_HOME。

## 认知、技能与安全边界

这是混合式规划。Agent 先处理停止、协作、记忆和分类，TaskRunner 用模型选择结构化 Decision，再按物品、导航和工具结果进入确定性执行或下一次模型调用。Registry 校验参数、权限、取消代际，GameClient 读取状态，身体动作经 TaskScheduler 到 Bridge。局部世界记录、路径恢复、物品依赖和生存反射仍保留。未发现新增动作直接用管理员指令模拟结果。视野过滤与矿石楼梯限制有代码证据，未对真实地图做全覆盖验证。

| 能力 | 本轮证据和边界 |
|---|---|
| 切换、闲聊、恢复 | 真实模型和替身可从进行中的采集切到跟随，聊天不改动作，恢复后重新确认库存。显式停止和断线清除待办。避免连续动作重复入栈，API 恢复也接受仅栈内暂停的任务。 |
| 找食物和自由巡视 | 探索按方向轮换，地表半径最多 24 格，Bridge 动作 30 秒，另有计划步数和时限。any 不因原地有资源就立即完成。food 类别反馈可独立触发下一步，轻量模式也会收到换方向提示。改换方向由 MockModel 覆盖，不能推断每次真实推理都能恢复。 |
| 真实结果约束 | 26.1 数据中浆果丛 drops 为空，小麦和甜菜可能只列种子。按实际产物计数，种子、毒马铃薯及错误肉类不计为目标。被动动物动作限制目标与数量，复查风险、实体和取消。食物来源不保证可以直接食用。 |
| 旧能力 | 采集、合成、交付、跟随、脱困、进食、死亡重生和危险撤离由现有 Python、Node 替身与自动化回归覆盖。历史 LAN 结果不外推至 v3。 |
| 泛化限制 | Agent 与 TaskManager 重复维护停止、恢复和闲聊正则。knowledge 的开放词表、任务关键词和部分固定回复仍主导分流。未识别的陈述式闲聊可能抢占任务，疑问句也可能被误分。上下文过载时会压缩历史、描述及状态。角色感受、协作话术和事实性仍不稳定。 |

没有发现以指定玩家名直接返回验收答案的生产分支。原测试里关闭确定性规划、直接写入库存、折叠探索结果等行为属于替身局限。已让测试结果结构贴近 Bridge，并增加新表述、无发现换向、假成功及紧预算回归。在线兼容适配存在空子类和重复重试逻辑，后续可在真实协议用例稳定后再合并。

## 模型与启动器

未调用任何付费或真实在线推理。仅本地 Qwen 进行了真实推理。在线检查覆盖请求构造与响应处理，不能证明账号权限、配额、模型可用性或供应商服务质量。新预设不改写已保存的旧型号。

| 接入 | 验证方式 |
|---|---|
| local | llama.cpp b13065 路径下的真实 llama-server，Qwen3.5-4B-Q4_K_M.gguf SHA-256 与清单一致。独立随机端口和密钥，探测必须得到可解析的决策。 |
| openai | HTTPX 模拟，Bearer、[Chat Completions](https://platform.openai.com/docs/api-reference/chat/create)、结构化响应和 401。 |
| openai_compatible / api | 本机 HTTP 替身验证路径和不支持 schema 时回退，支持明确指定的无密钥回环接口。第三方实现需单独测试。 |
| deepseek | MockTransport 验证兼容路径和鉴权。按[供应商变更记录](https://api-docs.deepseek.com/updates/)更新默认 deepseek-v4-flash。未验证新型号的推理预算和 schema 支持。 |
| anthropic | [Messages](https://platform.claude.com/docs/en/api/messages/create) 的 system、版本头、emit_decision 工具与文本回退。依据[退役清单](https://platform.claude.com/docs/en/about-claude/model-deprecations)换用 claude-sonnet-4-6。 |
| gemini | [generateContent](https://ai.google.dev/api/generate-content) 的角色映射、请求头密钥与 JSON MIME。未宣称严格 schema。按[迁移说明](https://ai.google.dev/gemini-api/docs/deprecations)更新为 gemini-3.5-flash-lite。 |

模型适配设置请求和总响应预算，429 和部分网关错误有限重试。显式密钥优先，隔离供应商环境变量。拒绝带用户信息、查询参数或片段的 Base URL，非回环要求 HTTPS。在线模型可能在兼容回退中多次请求，启用前应核对费用。

macOS 增装桌面声明的 keyring 25.7.0，真实系统钥匙串使用唯一临时测试账号完成写、读、删和缺失确认。常规 pytest 禁用钥匙串。离屏 Qt 通过真实窗口填写 GGUF、玩家和本机临时端口，执行真实模型探测。两次启动连接本机占位 TCP 监听器，每次只观察到一个 Node 与一个 llama-server 子进程，HTTP 快照会话匹配。首次点击停止，第二次关窗，均回收子进程和发现文件。没有完成 Minecraft 登录。local 模式由会话管理模型，探测完成即释放，启动时重新加载。外部服务通过显式兼容地址复用，未验证实际第三方常驻服务。未在 Windows 复验。

## Fabric 与真实游戏边界

JDK 25、Minecraft 26.1、Fabric Loader 0.20.1、Fabric API 0.145.1+26.1、Loom 1.19.7、Gradle 9.8.2。构建生成 client-mod/build/libs/minecompanion-client-0.1.0.jar，未覆盖玩家实例。Java 端只接受回环地址，存在 PID 时排除已退出进程，兼容没有 PID 的旧文件。手动断开不自动连回，重连重新发现凭证，旧 HTTP 响应受会话检查。PID 重用、旧版无 PID 文件和多独立 CLI 并存仍需注意。

检查了 G/Y 注册、原生 EditBox、HUD、历史去重、装备槽位、协作卡、设置与退出钩子。Java 测试回放 API v1 样例，并通过真实 HTTP/WS 连接 Python 服务，游戏和模型均为替身。未开放 LAN，未验证 Mod 实际加载、中文输入法、G/Y/T 独立操作、关面板保持任务、跨重启真实发现和世界中的装备刷新。后续需安装新 JAR，重启 26.1 Fabric 实例，进入世界并开放 LAN，提供端口和主玩家名。

## 同一代码状态的最终回归

代码提交 a551fc8。后续提交只涉及说明、忽略规则与审计记录。Python 3.12.16、Node 22.23.5，MC_TEST_BRIDGE=1、QT_QPA_PLATFORM=offscreen、MINECOMPANION_NO_KEYRING=1。使用独立进程组和外部计时器，超时先采集状态再中断。下表不累计增量测试。

| 命令和外部时限 | 结果 |
|---|---|
| python -m pytest -q -ra -o faulthandler_timeout=15，300 秒 | 208 通过，0 失败、跳过、超时，16.86 秒。含全部 5 项客户端 API 和 4 项 test_bridge，真实 Node 断线协议与模拟世界感知均执行。 |
| node --test --test-timeout=15000 tests/node/*.test.cjs，75 秒 | 38 通过，0 失败、取消、跳过、超时。 |
| client-mod 下 ./gradlew --offline --no-daemon test --rerun build，300 秒 | JUnit XML 7 套 18 通过，0 失败、错误、跳过、超时。构建成功。首次执行编译及构建 7 个任务，最终仅重跑测试，6 个产物任务最新。联调使用项目 Python。 |
| ruff check . 和 ruff format --check .，各 30 秒 | 通过，76 个 Python 文件已格式化。pip check 无依赖冲突。 |
| 对全部 Git 跟踪的 js 和 cjs 执行 node --check，45 秒 | 23 个通过。git diff --check origin/develop HEAD 通过。 |
| python -m scripts.check_local_model，240 秒 | 真实 Qwen 和 MockBridge 最终 7/7，0 失败、跳过、超时。初次 5/7，误选探索导致跟随和依赖它的停止检查失败。明确同行与独立巡视的语义后两次 7/7。 |

额外真实模型实验使用内存游戏替身，让首次 collect_block 保持 running，后续按动作 ID 真实走 Scheduler 取消。输入「换个安排，你先跟着我赶路」后旧采集取消，开始跟随。「山顶的晚霞好看吗？」未新增动作，但回复编造了在山脚找浆果。「继续之前的任务」取消跟随并恢复，替身背包增加 3 块橡木。「咱们路上缺口粮，去弄点能垫肚子的吧」触发探索和采集，替身增加 3 份甜浆果。「沿着周边溜达一圈，不用定目的地」触发探索。早期另一替身未实现交付，曾返回未知动作，不能计为交付成功。这些样本不能用于估计跨世界成功率。

## 提交、安全与同步

| 本轮提交 | 内容 |
|---|---|
| 39f7724 | 等待上限、监控、队列、停止与恢复。 |
| 740f26f | 实体跨层兼容、探索及食物验证。 |
| 5a23e91 | 启动器资源归属、模型协议、密钥与真实探测。 |
| bff1180 | Fabric 发现、重连及 Python 联调进程回收。 |
| 6160216、26487d7 | 对话、行动语义、上下文预算和测试。 |
| a551fc8 | 启停和安装器超时。 |
| 61101e6 | 使用说明、协议、忽略规则和依赖声明。 |

核查 origin 为 Pawvelle/MineCompanion。首推前检查 38 个远端尚无的提交、359 个变更文件对象，最大 70703 字节。路径、文件大小及常见凭证模式扫描后复核命中项，发现运行时生成表达式、测试占位符和旧文档的机器路径。已将当前文档改为相对路径，未改写历史。未发现真实密钥、登录材料、客户端令牌、私有配置、模型、运行日志、存档或依赖和构建缓存。模式扫描不能证明绝无秘密。核对 npm 依赖及[第三方声明](../REFERENCES.md)，Gradle Wrapper 校验匹配，JAR 内保留许可证。未逐行比对全部上游，无法独立认证课程引用百分比。

首次普通推送后 git ls-remote 确认[当时的开发提交](https://github.com/Pawvelle/MineCompanion/commit/61101e61b61e21984dd59238a43139c76be76b34)为 61101e61b61e21984dd59238a43139c76be76b34。审计报告作为后续独立文档提交。无强推、合并或 Release。

## v3.1 建议

1. 优先复测 26.1 生存 LAN 的切换、协作、断线与重启，记录动作 ID、库存差和玩家实际收到数量。
2. 将当前任务事实与对话生成分开核验，评测未见过的含蓄指令和闲聊误抢占。统一重复的分类规则。
3. 在获得调用授权后按供应商做最小在线协议复验，重点测限流、推理预算、回退成本和新型号。保留本地离线回归。
