# MineCompanion 0.2.0 候选发行验证

2026-12-13 · `feature/distribution` · 基线 `304ab5c52627d12b329b2b50ad920df44fb7b784`

本次交付用于测试。尚未合并 main、创建标签或发布 GitHub Release。正式发布仍需要签名、公证、再分发许可复核、干净终端和真人游戏验收。

## 交付文件

以下路径相对于本地仓库。安装包、模型、运行时和构建缓存均不进入 Git 历史。每个安装包都有同目录的 `.sha256`、`.cdx.json` 和清单校验文件。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `dist/release/MineCompanion-0.2.0-macOS-arm64.dmg` | 148,973,755 | `83f808959173c445407a1b3b3cdc0ea51fdd2717bf503d965c9a94b26b4658cf` |
| `dist/release/MineCompanion-0.2.0-Windows-x64-Setup.exe` | 88,283,843 | `fe62c448b17fbfb63fb734b151ab69607f8ebbda1abf948fd3b180a834b6a3ea` |
| `dist/release/MineCompanion-0.2.0-Windows-arm64-Setup.exe` | 75,186,103 | `e48fc7fd77324aa3fd4f77038a4d2d5f98aa2c1caf6caeddcf52254fbe536e92` |

全部安装包均小于 2,147,483,648 字节，展开资源检查也已通过。Mac 文件是经本机真实推理验收的独立 CPython 3.13.17 版本（应用代码来自 `2833906`），展开应用为 `dist/MineCompanion.app`。Windows 文件来自 [3d3fd93 的原生矩阵](https://github.com/Pawvelle/MineCompanion/actions/runs/49065455409)。不同任务重建的安装包可能有不同哈希，核验时须使用同一构建的校验文件。

[同一矩阵的 macOS 构建](https://github.com/Pawvelle/MineCompanion/actions/runs/49065455409/job/150926804059)另有 `MineCompanion-macOS-arm64/MineCompanion-0.2.0-macOS-arm64.dmg`，149,392,984 字节，SHA-256 为 `3ce3479026b924a5adf8b31ed93c850f13a37d8fb1d5b188eabed334f11b2731`。该映像完成无模型安装与移动验证，本地交付目录保留实测 Metal 推理的版本。

## 工程审查与实现

原工程面向源码运行。Swift 快捷入口引用工作树、解释器和本机 Node，图形界面与 CLI 复用的路径中混有开发目录、PATH 搜索及相对模型路径。安装和下载脚本依赖开发机工具。Full 与 Lite 影响默认配置。Mod 更新入口假设固定 Prism 实例和 macOS 进程查询。模型、日志和记忆还存在于源码目录。只复制旧应用无法满足异机启动、升级保存数据和安装后离线推理。

本次保留 Python Controller、Agent、LocalProvider、游戏协议及原版界面。采用 PyInstaller onedir，独立部署 Qt 动态库和原生子进程。避免每次启动解压全部资源，可在打包前后检查依赖和替换组件。使用单一桌面配置，源码开发仍兼容旧 CLI。完整选型、依赖分组、版本固定、构建命令、签名参数及手工验收见[构建手册](DISTRIBUTION.md)。

- 运行时包括 CPython、PySide6 Essentials / Qt / Shiboken 6.11.1、平台插件、Agent、桌面、系统凭据后端、Node 22.23.5、Bridge 和 92 个生产依赖包、llama.cpp b13065 及相关库。JAR 包括伙伴 Mod 0.1.14 与 Fabric API 0.145.1+26.1。带配置、清单、图标、界面图片、两套皮肤、第三方声明和 SBOM，完整版本按附件清单核对。
- 构建使用开发工具链，安装后无需预装 Python、Node、npm、Conda、Git、JDK、Gradle、curl 或编译器。用户通过游戏启动器准备合法游戏、Java 25 和 Fabric Loader。避免自动改写启动器配置、账号或其他实例。Windows 使用 CPU 后端。CUDA 需要适配驱动和 GPU，Vulkan 也需要兼容驱动，未完成实机验证，均未启用。
- [路径层](../companion/paths.py)分离程序资源、运行时和[平台用户目录](ARCHITECTURE.md#程序文件与用户数据)。沿用 Java 同用户 v1 发现与皮肤路径。缺少新配置时读取旧配置，经允许字段过滤并保留旧文件，首次保存写入 schema 2。记忆导入只接收识别出的旧数据，不覆盖目标，发生冲突时回滚本轮新增文件。程序安装与升级均独立于模型、记忆和配置目录。
- 本机服务绑定回环地址并使用会话令牌。Windows 以无控制台方式挂起创建子进程，加入 Job 后恢复执行。macOS 使用专属进程组监督。在线密钥按供应商与规范化地址隔离，系统凭据不可用时仅在内存中保存。旧版密钥不自动套用到新地址。微软登录提示只传给当前窗口。
- 桌面检测 Prism、Modrinth 和官方启动器元数据，支持手选。安装前检查版本、进程、目标文件与 SBOM，拒绝不明冲突和隐式降级，修改前备份，校验失败尝试恢复。进程检测保守，其他 Java 进程可能阻止更新。重复 JAR 需要用户先确认，程序不会擅自移除。

## 模型管理

[固定清单](../models/manifest.json)指定 [ggml-org/Qwen3.5-4B-GGUF](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c)，revision `8d43d974efc48399cb58957ad49c8b26bf5a109c`，`Qwen3.5-4B-Q4_K_M.gguf`，3,032,091,584 字节，SHA-256 为 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`。模型独立版本管理。安装包未包含权重。

[ModelStore](../companion/model_store.py)与[设置面板](../desktop/model_panel.py)共用真实任务状态。只有显式下载才请求网络。后台 HTTPX 流式读取，验证 HTTPS 和重定向域名，支持标准代理、跨进程锁、空间检查、重试、暂停和取消。按摘要隔离临时文件，检查 206 区间，服务器返回 200 时从头写，校验大小、SHA-256、GGUF 头和文件身份后才发布正式文件。Qt 显示进度、速度与有足够样本时的剩余时间。

macOS 默认位于 `~/Library/Application Support/MineCompanion/models/`，Windows 位于 `%LOCALAPPDATA%\MineCompanion\models\`。重开会复核已有模型，无需重复下载。切换目录会复用目标有效文件或复制并验证，保留原件。导入直接引用用户文件，外部 GGUF 的头部检查不能保证架构可加载，最终以引擎测试为准。删除须确认且匹配应用管理记录。目录不可用或文件被移走时可重新选择。

## 实测记录

| 类别 | 操作和结果 |
| --- | --- |
| 静态检查 | `python -m ruff check .`、对改动的 Python 文件执行 `ruff format --check`、`git diff --check origin/main`、`python scripts/check_paths.py lead --base origin/main --head HEAD` 通过。Bridge 入口、perception、actions 逐个 `node --check` 通过。 |
| Python 和 Qt | `QT_QPA_PLATFORM=offscreen MC_TEST_BRIDGE=1 MINECOMPANION_NO_KEYRING=1 python -m pytest -q -ra --tb=short`，隔离 MINECOMPANION_HOME。本机 3.12.16 和 3.13.17 均为 485 通过、4 个 Windows 专用项跳过。3.12 加 `--cov=companion --cov=main --cov-fail-under=60`，结果 85.88%。 |
| Windows 原生子集 | 两种架构分别 116 通过、4 跳过，含真实 Job 后代进程、崩溃清理、随机测试凭据写读删除、CRT 和 Bridge 测试。4 项跳过均需要创建符号链接的权限，macOS 覆盖了对应逻辑。 |
| Node | `node --test --test-timeout=15000 tests/node/*.test.cjs` 40/40。修复了交付测试固定等待造成的竞态，改为等待完成回调并设上限。游戏动作代码保持原样。 |
| Java | JDK 25 下在 `client-mod` 执行 `./gradlew --offline --no-daemon build --rerun-tasks`，JUnit XML 合计 34/34。含真实 Java/Python v1 通信和模拟游戏端。CI 另行在线构建。 |
| 模型服务 | 完整下载中途暂停并从新 Store 续传，官方 CDN 返回 206。大小及 SHA-256 均匹配。旧工程内已有文件另行只读复核，同一摘要。 |
| 桌面下载 | `python -m scripts.check_model_ui --download` 真实按钮暂停、重开、恢复、取消。加 `--full` 独立完整下载，4,125,820 字节处暂停，重建窗口后续传。校验及自动选中通过，立即运行真实连接测试成功。再次打开验证复用，真实对话框选择否保留文件。引用另一份独立测试模型后选择是，只移除本次重复下载的托管副本，外部引用仍可用。此项使用源码 Qt 界面。 |
| 下载异常 | `tests/test_model_store.py` 和 `tests/test_model_panel.py` 使用合成 GGUF、隔离文件及模拟 HTTP，检查空间不足、锁、网络重试、损坏、Range、残片、换目录、文件身份与误删防护。未以这些结果替代真实下载。 |
| macOS 打包 | 原生 M4，macOS 27.2.1。执行 `python -m scripts.release --model <外部已验证的GGUF>`。签名结构、动态加载、映像校验、只读挂载、复制安装、中文空格路径、移动、无模型启动及移动后推理通过。根据 Mach-O 最低版本设为 macOS 15.0。 |
| macOS 离线 | 对应用副本限制外网访问，仅允许回环，禁止读取源码，PATH 指向不存在的目录。原生 Cocoa 窗口启动，真实 Bridge 进入未连接状态，实际推理通过。Metal 识别 Apple M4，全部 33 层均在 GPU 上运行。另以 LaunchServices 两次无模型启动，正常入口再次激活共用一个进程，退出释放锁。 |
| Windows 安装 | 两个原生运行器实际编译 Inno，安装到中文空格路径，启动 Qt、Node、Bridge 和引擎，覆盖修复后再启动，静默卸载，隔离目录中的占位模型、配置和记忆保留。安装向导在 ARM64 上使用 x64 仿真。随后各自执行 `python -m scripts.check_windows_model --download`，由 ModelStore 将完整 GGUF 下载到中文临时路径。均验证 3,032,091,584 字节及指定摘要，重新安装相同候选包并通过真实 CPU 推理。 |
| 引擎与游戏替身 | `python -m scripts.check_local_model` 7/7，真实模型配合模拟游戏完成聊天、跟随、状态、停止、恢复和导航。`python -m scripts.check_quick_launch` 通过停止、切换和关闭，使用真实本机进程及模拟游戏与信标。 |
| 实际 JAR | 将应用内 JAR 安装到隔离 Prism 目录并验哈希。用空白 Loom 项目和本地已缓存 Minecraft 26.1 执行 `gradle --offline --no-daemon runClient`，仅开放回环。Loader 0.20.1 加载两个真实 JAR，伙伴 Mod 初始化，观察到 3 次主菜单心跳。按计划终止测试进程后 Java 返回 143，Gradle 返回 1，确认无进程残留，过期心跳被忽略。未进入世界或执行账号登录。 |

## 运行器与发布边界

[首轮](https://github.com/Pawvelle/MineCompanion/actions/runs/49063372905)暴露 Windows 的超长 pytest 用例标识。[第二轮](https://github.com/Pawvelle/MineCompanion/actions/runs/49064010932)暴露 Node 回调竞态和 ARM64 卸载器异步自删除。保留输入、断言和失败检查并修复后，[完整矩阵](https://github.com/Pawvelle/MineCompanion/actions/runs/49064797739)全部通过。[最终矩阵](https://github.com/Pawvelle/MineCompanion/actions/runs/49065455409)也全部通过，包括 [Windows x64](https://github.com/Pawvelle/MineCompanion/actions/runs/49065455409/job/150926804049) 和 [Windows ARM64](https://github.com/Pawvelle/MineCompanion/actions/runs/49065455409/job/150926804178) 的真实模型验收。用 `gh run view 49065455409 --log` 可核对两次 Verified GGUF 和对应安装后的 `inference: True`。公开任务仅使用标准运行器，临时模型在验收后清理。

Apple Silicon 有本机和 macos-15 运行器结果。新增下载控件与引导按系统语言显示中英文，历史界面仍有中文固定文案。Windows x64 使用 windows-2025 服务器运行器，ARM64 使用 windows-11-arm。宿主预装开发工具，隔离 PATH 与目录测试无法覆盖全新消费级机器。尚未认证稳定支持。高 DPI、深浅主题、物理键鼠、长时间运行、重启、非静默清理、跨版本安装和回滚仍需[实机验收](DISTRIBUTION.md#负责人验收步骤)。未调用收费在线接口，未测试真实微软授权、真人 LAN、存档内采集制作或重进后的游戏记忆。请在独立测试存档按[游戏清单](client/acceptance.md)检查。

未发现可用 Developer ID。Mac 为 ad hoc 完整性签名，未完成 Developer ID、Hardened Runtime 发布签名或公证。Windows 未提供证书，安装程序无发布者签名。请勿降低系统安全设置。

[第三方声明](DISTRIBUTION_LICENSES.md)及安装目录 licenses 内含实际组件清单、授权文本、上游来源和待复核文件。四份匹配的 Qt 源码归档保存在 `build/distribution/downloads/qt-sources/`。公开再分发前须核实 Qt LGPL 对应源码交付和替换能力、MSVC 可再分发权、两个 vec3 版本缺失的 BSD 变体文本以及 minecraft-data 数据来源条款。SBOM 不能替代这些审查。

## 提交索引

| 范围 | 提交 |
| --- | --- |
| 路径、运行时、部署 | `c2b6d05`、`cd51d5f`、`af501bf`、`7566455` |
| 组件清单、授权 | `6fdac9d`、`c9cd148`、`0ea8595` |
| 模型管理及 UI | `b1c55f8`、`2c7dd66`、`d69735d` |
| 登录、凭据、Mod 和记忆 | `76e3a30`、`a49537a`、`a30fda8`、`5fc4937` |
| CI 与验收 | `37dc971`、`a2f1b9d`、`2833906`、`3d3fd93` |
| 双语指南与维护文档 | `9a588c7` |

完整变更可用 `git log --oneline 304ab5c..feature/distribution` 和 `git diff --stat 304ab5c...feature/distribution` 复核。本地 `dist/verification/` 保留附件摘要、Python、Node、Java 输出、模型下载、重开测试、离线推理、菜单信标和 CI 摘要。安装包与验收日志均在 Git 忽略目录内。
