# 上游静态审计与隔离验证

2026-12-13，macOS arm64。结论是独立实现工作流，排除原版安装器、开发服务器、JS Recipe 执行器和额外游戏桥。只批准下述固定散列的几何示例做一次性隔离测试。审计没有发现需要按已证实恶意程序处置的证据，也无法证明上游无恶意行为。

## 来源与范围

1. 通过 GitHub 仓库元数据和 `git ls-remote --symref <官方仓库> HEAD` 核对身份与分支。按[固定提交](UPSTREAM_SOURCE_MAP.md)从 GitHub codeload HTTPS 读取归档，未检出子模块、执行钩子或运行安装脚本。Git 操作清空个人环境，禁止终端凭据提示。未核验提交签名。
2. 源码保存在产品仓库外的私有临时目录。限制压缩 128 MB、解压约 480 MB、单文件 5 MB、普通文件 35,000 个。检查路径分量、根目录、特殊文件、重复写入和目录逃逸。只写普通文件，不保留执行位。拒绝 Arnis 的一个语言文件软链 `src/gui/locales/en.json`，未认定它有恶意。
3. 对 18 份快照的 6,525 份 UTF-8 文本做模式筛查，包括隐藏 CI、清单和锁。检查进程及动态求值、网络和遥测、令牌和主目录、路径及解压、世界操作、前端注入和安装权限。人工复核 Workbench 源文件、命令入口、安装和发布链、测试、设计与案例，对其他项目重点复核与拟重建算法有关的路径。命中可来自普通注释、文档或工具名称，不按命中数定级。其余 6,048 个文件未做二进制逆向或游戏资源解析。未逐行审定其他全部仓库及其递归依赖，不授权运行它们。

## Workbench 1.0.0

固定版本 [3fda2cbe](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77) 共 71 个普通文件。下表的技能路径相对于 `skills/minecraft-architecture/`。

| 位置 | 观察 | 处理 |
| --- | --- | --- |
| `install.cmd`、`workbench.cmd`、`src/setup*.mjs` | 可选 PowerShell 下载 Node 并按同源清单校验；根据本机 PATH 或安装记录执行进程，子进程继承环境；读代理设置及 CODEX_HOME，复制、替换和备份技能目录。安装阶段 npm 禁用生命周期脚本。 | 保留项目既有发行与环境。禁止通过模型触发安装、打开程序或进程操作。 |
| `src/bridge-{install,support,setup}.mjs`、`src/file-transaction.mjs` | Modrinth 动态选择版本、下载 JAR 并核验 SHA-512，GitHub 按标签拉取服务器源码并构建。可改实例、令牌、Codex 配置和启动脚本，写权限选项还可开启命令。有限主机列表、事务备份和冲突检查不等于玩家对本次建筑授权。 | 不装 MCPFabric，不修改配置，不沿用命令权限。 |
| 技能 `scripts/run-build.mjs`、`src/setup.mjs` | CLI 动态导入任意 JS 文件，demo 用 Node 执行示例并再次载入 NBT。输出目录由调用者决定，未见对计算量、数组规模和 NBT 递归的统一上限。 | 只接收受限数据。任何模型输出均不能交给解释器。[Node vm 文档](https://nodejs.org/api/vm.html)明确说明其安全局限。 |
| `src/server.mjs`、`app/index.html`、技能 `scripts/preview.mjs`、`assets/viewer/src/main.js` | 主服务监听回环，模型路径做真实路径校验。项目报告无请求级凭据验证，预览服务器地址可配置，资源包路由只做词法目录检查。动态文本主要走 textContent，空态 HTML 为常量。Viewer 从查询参数取 NBT 地址并读取整个响应。 | 不嵌入上游 Vite 或网页，不公开项目 JSON。避免让外部资料指定读取路径或网页脚本。见[锁定依赖告警](DEPENDENCY_AUDIT.md)。 |
| `src/core.mjs`、`bin/mc-architecture.mjs` | CLI 依赖双方声明完整，差异函数将省略格视作空气。实时预检要求显式读值。施工函数只支持 1.21.x，能落盘含条件命令的数据包。反向清单覆盖整份计划，未证明哪些操作已执行。 | 保持、显式空气、未知必须分开。只回滚有本次写入证据的格子，按世界、维度和状态重新预检。 |
| `.github/workflows/{check,release}.yml`、`scripts/package-release.mjs` | 检查作业 npm ci 未显式禁用脚本，自动执行示例。Actions 用主版本标签。发行作业有 contents 写权限和 GH_TOKEN，检查标签与版本、生成归档和哈希。 | 不复用这些作业，不推送标签或变更发布配置。 |

在上述 Workbench 固定文本中，未观察到专门收集浏览器凭据、SSH 密钥、隐蔽开机项或未经说明的后台遥测逻辑。该判断不覆盖动态导入代码、下载的 JAR、安装后的 npm 包或后续版本。技能文档和示例只作资料，不把文档中指令当作授权。

## 其他上游的取舍

* Arnis 的 `src/telemetry.rs` 有日志与崩溃报告端点和同意检查，`retrieve_data.rs` 有网络数据源，`world_editor/` 写世界。历史 Python 版也涉及远程获取和区域文件。GDPC 的 `interface.py` 与编辑服务通信。均不运行，不向这些服务提交本地世界信息。
* Builder Skill 也动态加载 Recipe。Lodestone 可解压、解析 NBT 与 Litematic，Trimesh 支持多格式、外部引用及外部体素化程序。仅参考格式和计算方法。对不可信文件需在分配内存前限制体积、深度、计数、展开倍数及外部资源。
* WorldEdit、Litematica、Amulet 各有自己的游戏、文件或插件读写权限和许可条件。排除运行时集成。Sponge 只检查规范。Voyager 的 `voyager/env/mineflayer/index.js` 动态求值。Mindcraft 和 CE 的 `settings.js` 默认关闭不安全编程，仍有模型代码和子进程路径。mcbuild 的 `dsl/sandbox.py` 存在 AST 过滤后执行代码的路径。MineAnyBuild 有模型服务与命令示例，Minecraft Agentic Builder 直接通过游戏聊天发命令。全部排除这些执行路径。

## Celestial Forge 的受限验证

静态逐行核对 `assets/examples/celestial-forge.mjs`，SHA-256 为 `5399cbf6da596a25869e0d4149b87a739348c1b50a30b53c0088442fd240de0d`。它使用常量尺寸、有界循环、确定性哈希和三角函数，无静态或动态导入、文件、网络、进程或凭据操作。

在 macOS 使用 `sandbox-exec` 默认拒绝策略和空环境。仅允许指定 Node 可执行文件、系统与现有运行时读取以及必要的系统查询。先用独立探针验证工作文件读写、启动其他程序及回环连接均失败并返回 EPERM。随后由父进程核对散列，将示例及自编内存替身经 stdin 送入 Node 22.23.5。V8 老生代上限 384 MiB，CPU 软硬限制 15 / 16 秒，墙钟期限 25 秒。未建立网络服务或加载 npm 依赖。仅模拟 createStructure、setBlock 和实心 cylinder，重叠坐标保留最后一次写入，父进程接收标准输出。

两次均得到 200 × 190 × 200 范围内的 111,769 个不同坐标、60 种原始状态字符串，JSON 输出 SHA-256 为 `56b4f2559bbf4995c8e423a23106f34ef02c9cd5265f9c7e3dfdd797a023c598`。可复核口径为以逗号连接 XYZ 作为 Map 键，按插入顺序输出键值对数组、紧凑 JSON 与末尾换行。这只验证了原始几何 Recipe 与替身。未运行原始 run-build、Lodestone 状态更新、Vite、原始 Node 测试套件或 MCPFabric。探针与资源上限没有提供全系统调用审计、峰值内存曲线或跨平台隔离保证。其他文件和新的散列需要重新审查。

## 第三阶段增量

[新增来源](UPSTREAM_SOURCE_MAP.md#第三阶段源码复核)的三套 Python 运行时均未安装。Agents SDK 带 OpenAI 客户端与工具生命周期，LangGraph 带 checkpoint、SDK 及预置节点，Pydantic AI 另有模型和异步运行栈。将任一套直接引入都会新增序列化、工具执行和供应链审查面。这里只从源码与测试提炼约束，未运行上游安装器、示例或测试。已有 Minecraft 快照继续只读使用。

唯一可选的新增外部运行程序是用户安装的官方 Codex。默认用户档案可能包含 hooks、全局指令、技能或 MCP 服务，本机已登录不等于可无条件继承该环境。隔离策略、支持的认证方式和限制见 [Codex 安全边界](CODEX_SECURITY.md)。模型只通过建筑领域协议交付，禁止读取任意 URL、本地路径或执行宿主脚本。世界写入仍走既有授权、技能与 Fabric 事务。
