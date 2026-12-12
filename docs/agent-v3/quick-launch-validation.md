# Quick Launch 3.0.1 验证报告

2026-12-13，macOS，本地分支 feature/quick-launch。基线 feature/agent-v3 的 7483653。原有工作树均保留。使用现有 minecompanion 环境、Node 22.23.5、Java 25 和本机依赖。没有下载模型、安装完整环境、调用付费模型或更改游戏实例。操作见[快速启动](quick-launch.md)。

## 检查范围

- scripts/QuickLaunch.swift、scripts/build_app.py 负责应用生成、路径、启动、重复打开和退出。桌面端沿用 QLockFile、ControllerWorker、现有 Keychain 和进程上下文。未改 Agent Core、CLI、Bridge 实现或客户端 API v1。
- desktop/app.py、profiles.py、discovery.py 负责主页、设置、日志、配置恢复和世界选择。启动时不额外探测模型，沿用受管服务就绪检查。API v1 继续在启动阶段发布本机凭证，伙伴加入状态独立取自 Controller。可通过兼容服务配置使用外部端点。
- WorldBeacon.java 由 Fabric 客户端采集当前 26.1 状态，后台原子替换本机 world-进程号.json。每秒更新，包含 Minecraft 与 Mod 版本、随机世界会话标识、玩家、集成服务器及 LAN 状态和端口。无存档名、账号凭据、密钥或控制令牌。对照本机 26.1 字节码确认 IntegratedServer.getPort() 读取 publishedPort。
- 只接受本机回环地址，检查进程、文件权限、类型、长度、时效、玩家和端口。超过 6 秒、多个候选或超过 64 份状态文件时拒绝自动选择。长时间卡顿也可能触发保护停止。同一系统用户有能力自行构造状态文件，这个机制没有为不可信的同用户进程提供身份认证。
- desktop/prism.py 只读识别至多 64 个 Prism 实例。仅允许指定实例中唯一的既有 MineCompanion JAR，核对元数据、类、版本、CRC 和 SHA-256。备份、临时文件校验、同目录原子替换、替换后复核。在备份前和替换前检查 Java 进程。为保护运行中的游戏，会保守阻止其他 Java 程序运行时的更新。与外部启动器没有共享启动锁，更新期间不要同时启动游戏。

## 最终结果

普通测试设置 MC_TEST_BRIDGE=1、QT_QPA_PLATFORM=offscreen、MINECOMPANION_NO_KEYRING=1 和独立 MINECOMPANION_HOME。使用外部超时并检查进程。以下为各自最后一轮，不累计重复运行。

| 命令或操作 | 时限 | 结果 |
|---|---|---|
| ruff check . 及修改的 Python 文件 ruff format --check | 工具执行时限 | 通过，8 个文件格式一致 |
| python -m pytest -q -ra -o faulthandler_timeout=15 | 300 秒 | 221 通过，0 跳过，16.81 秒，包含 13 个新增测试 |
| node --test --test-timeout=15000 tests/node/*.test.cjs | 75 秒 | 38 通过，0 跳过 |
| client-mod 目录 ./gradlew --offline --no-daemon test --rerun build | 300 秒 | 构建成功，JUnit XML 8 套 19 通过，0 跳过，含文件替换权限、API 回放与真实 Python 客户端服务联调 |
| python -m scripts.check_local_model | 240 秒 | 真实 Qwen3.5-4B GGUF 与 llama-server，模拟游戏 7/7 |
| python -m scripts.check_quick_launch | 200 秒 | 离屏 Qt、合成心跳与 TCP 占位监听器，真实模型和 Bridge，停止、切换世界、关窗 3/3 |
| python scripts/build_app.py 及带 --reuse-from 的重建，codesign --verify --strict | 子命令最多 120 秒 | 本地签名校验通过，未包含私有运行时或模型 |

## 本机实测及边界

- 在 Finder 双击应用并重复打开。核对只有一个包装进程、一个 Conda Python 启动器和对应锁，未使用终端启动。发送 SIGTERM 后两者及锁均消失。辅助功能接口未能读取 Python 窗口，未独立确认最小化后置前效果。界面布局另用离屏 Qt 截图检查。
- 本机模型、llama-server 和 Bridge 依赖通过工作树内忽略的链接复用，源分别来自主工程和原 v3 工作树。保留这些目录。每轮双击启动按钮后只观察到一个 llama-server 和一个 Node，三次会话标识不同。已验证保存并恢复配置，自动玩家信息未写入手动配置。结束时无受管进程或活动凭证。未测试强杀整个进程组、系统断电、第三方常驻模型或真实微软设备授权。本轮未写真实钥匙串。
- 识别 4 个实例，目标为 26.1、Fabric Loader 0.20.1、Mod 0.1.0。使用真实 mmc-pack.json、原 Mod 和 Fabric API 的临时副本执行更新，原 JAR 备份哈希一致，目标哈希与构建产物一致，Fabric API 与真实实例均未改变。另用模拟测试检查 Java 启动竞态、错误身份、源文件变动。安装包 minecompanion-client-0.1.1.jar 的 SHA-256 为 `5677c7a9f50a71b0fa13e820f090801446e279511d54b4aaa5a1be5bca54f0e2`。
- **待实机验收**。由玩家退出游戏后点击更新，重新进入目标世界并明确开放 LAN。确认真实玩家、端口、伙伴加入、G 面板自动连接和聊天。再验证重进存档、退出游戏、多实例冲突和停止。未连接真实 Minecraft，未主动开放 LAN。

## 开发期间发现的问题

初轮漏开两个 Bridge 测试，模拟界面也缺少原有任务信息。已恢复模拟模式的生命、饥饿及任务显示，启用完整 Bridge 测试。早期测试脚本非原子覆写心跳，触发拒绝启动，改为与客户端一致的原子替换后通过。副本更新首次使用 macOS 临时目录别名被路径保护拒绝，改用规范路径后通过。

原有并发测试单测通过、全量失败。诊断记录在第三个场景出现约 14 毫秒的二代 GC，超过固定 10 毫秒等待，模拟状态查询消费了采集动作。经用户批准，285de60 只在该项测试中对三个中断点等待采集开始事件，最长 5 秒，保留全部断言。未改生产逻辑。
