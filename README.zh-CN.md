<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>一位能走进你的 Minecraft 世界的 AI 伙伴。</strong><br>
  聊聊天，一起找材料，下次回来还记得基地在哪儿。
</p>

<p align="center">
  <a href="#下载"><img src="docs/assets/version.svg" alt="v0.2.0-preview.1"></a>
  <a href="client-mod/README.md"><img src="docs/assets/minecraft.svg" alt="Minecraft Java 26.1 · Fabric"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" alt="MIT License"></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b>
  <br><br>
  <a href="#下载"><strong>下载安装</strong></a>　·　<a href="#一起游玩">使用指南</a>　·　<a href="#技术架构">技术架构</a>　·　<a href="docs/README.md">文档</a>　·　<a href="CONTRIBUTING.md">参与贡献</a>
</p>

<p align="center">
  <a href="docs/assets/launcher.webp"><img src="docs/assets/launcher.webp" width="41%" alt="macOS 启动器显示伙伴已加入世界"></a>
  <a href="docs/assets/meadow.webp"><img src="docs/assets/meadow.webp" width="55%" alt="Alex 和身穿官方皮肤的伙伴站在水边的草地上"></a>
</p>

MineCompanion 以独立角色加入 **Minecraft Java 版**。说一句「帮我做把石镐」，她会先看背包，再尝试补齐工具、寻找材料。路过喜欢的地方，告诉她「记住这里是基地」，下次回到同一个存档就能问她坐标。

![在游戏聊天面板里标记基地并查询坐标](docs/assets/chat.webp)

<details>
<summary>展开查看状态、背包和默认皮肤</summary>

<p align="center">
  <a href="docs/assets/status.webp"><img src="docs/assets/status.webp" width="49%" alt="任务、生命值、饥饿值、维度与坐标"></a>
  <a href="docs/assets/inventory.webp"><img src="docs/assets/inventory.webp" width="49%" alt="回忆出门带床的习惯，右侧是伙伴当前的空背包和装备栏"></a>
</p>

![日光下的官方 Slim 皮肤](docs/assets/companion.webp)

[截图说明](docs/README.md#screenshots) · [启动动画](docs/client/refresh/intro.mp4)
</details>

## 伙伴能做什么

| 游戏中 | 伙伴能做的事 |
| --- | --- |
| 一起探索 | 跟随你，在附近寻找资源，记下你命名的地点。 |
| 采集与生产 | 根据配方反推前置材料，采集、合成、烧炼，再通过背包变化核对结果。 |
| 临时换计划 | 切换任务，暂停和恢复可继续的工作。缺少关键物资或找不到路时会向你求助。 |
| 留意生存状态 | 关注生命值和饥饿值，有合适的食物时进食，遇到危险时尝试避险。 |
| 下次再见 | 从聊天中记住喜好和习惯，按存档区分共同经历和地标。 |

## MineCompanion Architect 建筑工作台

**此功能仍在 `feature/architect` 分支开发，尚未正式发布。** 下方 v0.2.0-preview.1 安装包不含建筑工作台。运行本分支源码，打开 **建筑工作台**，选择「比萨斜塔」等地标，即可对照[原始尺寸与估算项](docs/architect/LANDMARKS.md)，旋转三维蓝图或逐层查看剖面。内置地标可以离线生成，无需 API 密钥。也可导入本地网格、GeoJSON 建筑轮廓、Java NBT 或 Sponge v3 蓝图。

启用联网资料后，工作台可下载带署名的 Commons 缩略图，也可能把未识别的建筑名称发送给 Wikidata。[模型辅助自由设计](docs/architect/DEEPSEEK.md)使用独立预算，发送需求和可选参考图前需要确认。

**施工请使用已独立备份的测试世界。** 先停止生存伙伴，使用本分支配套 Mod 和 Java 26.1 单人世界。房主需处于创造模式并拥有服务端管理员权限，无需开放 LAN。预览不会授权施工。批准前请核对世界、维度和范围。回滚可撤回计划内的落块，草方块变成泥土等自然变化可能保留。

[系统架构](docs/architect/ARCHITECTURE.md) · [实机验证与限制](docs/architect/VALIDATION.md) · [功能迁移矩阵](docs/architect/FEATURE_PARITY.md)

## 下载

**[下载 v0.2.0-preview.1](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1)** · [教师验收指南](docs/COURSE_ACCEPTANCE.md) · [发行说明](docs/release-0.2.0-preview.1.md#简体中文) · [SHA-256 校验值](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/SHA256SUMS)

三个平台使用同一款独立桌面客户端，内置本地推理引擎、Minecraft 客户端 Mod 和 Fabric API。**安装包不含模型权重，可在客户端按需下载。** 即使没有模型或网络，也能打开客户端。无需安装 Conda、Python、Node.js，也无需打开终端。Minecraft 和游戏启动器需自行准备。

| 电脑 | 预览版安装包 |
| --- | --- |
| Apple 芯片的 Mac，macOS 15 或更高版本 | [MineCompanion-0.2.0-macOS-arm64.dmg](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-macOS-arm64.dmg) |
| Windows 11，Intel 或 AMD 处理器，x64 | [MineCompanion-0.2.0-Windows-x64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-x64-Setup.exe) |
| Windows 11，Arm 处理器，ARM64 | [MineCompanion-0.2.0-Windows-arm64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-arm64-Setup.exe) |

### macOS

在 **苹果菜单 → 关于本机** 确认芯片为 Apple M 系列。打开磁盘映像，将 **MineCompanion** 拖入 **应用程序** 文件夹，再从那里双击启动。此版本仅有本地 ad hoc 签名，未使用 Developer ID 签名，也未通过 Apple 公证。[Gatekeeper](https://support.apple.com/zh-cn/102445) 可能阻止应用启动，请保持系统防护开启。

### Windows

在 **设置 → 系统 → 系统信息 → 系统类型** 查看处理器架构。运行对应的安装向导，为当前用户安装，按需创建桌面快捷方式。如果缺少 Microsoft Visual C++ 运行库，向导会提示从微软下载并校验。请阅读微软许可，按提示安装。此系统组件可能需要管理员批准或重启。安装后在开始菜单打开 **MineCompanion**。Arm 电脑通过 Windows 的 x64 仿真运行安装向导，客户端和内置运行环境按原生 ARM64 构建。

安装包未签名，[Microsoft Defender SmartScreen](https://learn.microsoft.com/zh-cn/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) 可能提示应用未经识别，请保持防护开启。两种架构均已在托管运行器上测试，仍需在 Windows 11 个人电脑上验证。

## 首次启动与模型选择

可以先浏览客户端，稍后再进入 **设置 → 模型**。选择适合你的方式即可。

<p align="center">
  <a href="docs/assets/model-manager.png"><img src="docs/assets/model-manager.png" width="680" alt="未下载模型时的设置页，显示 Qwen3.5-4B、存储目录和 GGUF 导入入口"></a>
</p>

| 使用方式 | 操作 |
| --- | --- |
| 推荐本地模型 | 选择 **本地 llama.cpp**，点击 **下载默认模型**。只有点击后才会下载 **Qwen3.5-4B**（Q4_K_M，GGUF，3.03 GB）。文件大小和 SHA-256 校验通过后自动选中，无需重启客户端即可离线推理。 |
| 已有本地模型 | 选择 **本地 llama.cpp → 导入…**，选取兼容的 `.gguf` 文件。客户端直接读取原文件，无需复制。将 **外部引擎（可选）** 留空即可使用内置引擎。 |
| 在线模型 | 选择 OpenAI、Anthropic Claude、Google Gemini、DeepSeek 或 OpenAI 兼容接口，填写模型名称和 API Key，核对服务商提供的 Base URL。无需下载本地模型。 |

点击 **保存并返回**。如果伙伴已在游戏中，停止并重新启动伙伴即可切换模型。

点击 **暂停** 可保留已下载的部分，重新打开客户端后仍可 **继续下载**。点击 **取消** 会清除未完成的下载。截图中的目录仅为示例。通过 **打开目录** 查看实际位置，或选择 **更改目录** 迁移模型。升级客户端通常无需重新下载。[Hugging Face 模型来源](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c) · [模型版本、校验值与 Apache-2.0 许可信息](models/manifest.json)

> 在线测试和游玩可能产生费用，对话、游戏上下文与相关记忆可能发送至服务商。密钥按供应商和服务地址分别保存在 macOS 钥匙串或 Windows 凭据管理器。首次从旧版本升级时，请核对地址并重新填写密钥。系统凭据服务不可用时，下次启动可能需要重新填写。

## 配置 Minecraft

1. 在游戏启动器中登录，新建独立的 **Minecraft Java 版 26.1** 实例，选择 **Fabric Loader 0.20.1** 和 **Java 25**。可使用 [Prism Launcher](https://prismlauncher.org/) 或其他兼容启动器。先运行一次，再完全退出游戏和其他 Java 程序。
2. 在 MineCompanion 中打开 **设置 → 客户端 Mod**，选中已识别的实例，或点击 **选择实例目录…** 手动定位。请核对路径，共用游戏目录的多个配置会共用同一组 Mod。
3. 若出现 **安装或修复**，点击即可安装内置的伙伴 Mod 和 Fabric API。客户端会先备份需要替换的文件，安装后自动校验。需要再次核对时点击 **重新检查**。
4. 启动同一实例，进入单人世界。仅在可信网络下按 **Esc → 对局域网开放 → 创造一个局域网世界**。无需开启作弊，每次重新进入存档后需再次开放。
5. 在 MineCompanion 首页核对自动识别的玩家和所选模型。若世界要求认证，请在 **设置 → 游戏连接** 选择 **微软账号**，为伙伴准备另一个拥有游戏授权的账号。点 **启动伙伴**，按提示完成微软登录。伙伴加入后，回到游戏，关闭其他菜单，按 **G**。

**第一次启动伙伴时请联网。** 客户端会直接从 npm 官方源获取并校验[三个连接组件](docs/BRIDGE_LICENSES.md)，下载约 27 MB，需预留 600 MB。之后可复用缓存，无需手动安装。

默认的「离线局域网」仅适用于允许离线身份和机器人加入的环境。模型可离线推理，Minecraft 的账号认证要求仍然适用。

> **预览版验证范围。** 已在 macOS 上的 Minecraft 26.1 中加载 Mod、打开 G 和 Y 聊天界面并识别局域网端口。测试世界要求账号认证，本版尚未验证伙伴使用第二个账号加入世界、实际对话及游戏内任务。

## 一起游玩

| 按键 | 操作 |
| --- | --- |
| <kbd>G</kbd> | 打开完整聊天。点 **资料** 查看任务、生命值、背包和装备。 |
| <kbd>Y</kbd> | 在游戏画面中快速输入，按 **Enter** 发送。 |
| <kbd>T</kbd> | 打开原版聊天，其他玩家可能看到内容。启动器默认将伙伴对话单独处理。 |
| <kbd>Esc</kbd> | 返回或关闭面板，后台任务继续。 |

可以从一句简单的话开始。任务遇阻时，面板会提示协作方式。你可以补给物资，或带她去找目标。

- 陪我去附近探索。
- 帮我找点吃的。
- 帮我制作一把石镐。
- 先停一下，过来跟着我。
- 继续刚才没有完成的事情。

**管理任务。** 有可恢复的任务时选择 **继续**。聊天里的 **停止** 会终止当前任务。启动器里的 **停止伙伴** 会让她离开世界，关闭本次由启动器启动的服务。

**管理记忆。** 试试「记住这里是基地」「基地在哪？」。说 `查看自动记忆`、`关闭自动记忆` 或 `清空自动记忆`，可以查看、暂停使用或清除自动印象。清除后手动笔记和历史记录仍会保留。偏好跟随玩家与伙伴的组合。共同经历和地点需要识别到本机存档才能跨次恢复，手动连接时仅在本次会话中有效。[记忆与隐私](docs/client/memory.md)

**更换皮肤。** 在 **设置 → 伙伴外观** 预览或导入 **64×64 PNG**，选择 **Classic** 或 **Slim**，也可以恢复官方 Slim 皮肤。绑定的离线伙伴可实时换装，仅本机 Mod 渲染，其他玩家不会收到该皮肤。[客户端指南](docs/client/client-refresh.md)

## 系统要求

- 使用[上表所列平台](#下载)、Minecraft Java 版 **26.1**、Java **25** 和 Fabric Loader **0.18.4** 或更高版本。桌面客户端提供 Fabric API **0.145.1+26.1**，游戏所需的 Java 和 Fabric Loader 由游戏启动器管理。
- 使用推荐本地模型时，建议配备 **16 GB 内存**，并为模型额外预留 **4 GB** 磁盘空间。在线模型对本机内存要求较低，使用时需要联网。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 下载中断或模型无法加载 | 检查磁盘空间，在模型设置里选择 **继续下载** 或 **重新校验**。关闭占用大量内存的程序，再点 **测试模型连接**。 |
| 一直等待游戏 | 确认已对局域网开放。若需手动连接，在 **设置 → 游戏连接** 勾选 **手动填写服务器和玩家信息**，填入地址（本机为 `127.0.0.1`）、本次端口及准确的主玩家名，保存后重新启动伙伴。 |
| 伙伴无法加入 | 核对本次开放的端口、服务器认证方式及机器人准入规则。伙伴不能与玩家同名。 |
| Fabric 报错或 G 没反应 | 退出游戏，重新检查实例与重复安装的 Mod。排查按键冲突，关闭其他菜单后再按 G。 |
| 从源码版迁移 | 直接导入已有 GGUF。若需导入记忆，先停止伙伴，在 **设置 → 高级选项 → 从源码版导入…** 选择旧项目目录。请保留备份。 |

复杂地形或物资不足可能让任务中断。模型也可能记错经历，实时数据以状态面板为准。[反馈问题](https://github.com/Pawvelle/MineCompanion/issues)前请先移除敏感信息，不要上传凭据、存档或明文记忆。

## 技术架构

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img src="docs/assets/architecture-light.svg" width="100%" alt="桌面与 Fabric 连接 Python 运行时，由后者调用模型并通过 Mineflayer 控制伙伴">
</picture>

[启动器](desktop/) 读取 [Fabric 客户端](client-mod/) 发布的本机世界信息并启动会话。[Python 运行时](companion/) 结合观察、记忆与模型决策，校验权限和动作结果。[Node Bridge](bridge/) 负责连接游戏、执行动作并返回实际结果。

[架构详解](docs/ARCHITECTURE.md) · [接口契约](contracts/) · [研究与评测](docs/README.md#research) · [源码开发与测试](docs/DEVELOPMENT.md) · [构建与发行](docs/DISTRIBUTION.md) · [贡献指南](CONTRIBUTING.md)

## 致谢

**建筑工作台。** 设计、预览、审批和验收流程的主要灵感来自 [Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench)。我们还研究了 [Minecraft Builder Skill](https://github.com/mattzh72/minecraft-builder-skill)、[Lodestone](https://github.com/mattzh72/lodestone)、[Arnis](https://github.com/louis-e/arnis)、[GDPC](https://github.com/avdstaaij/gdpc) 和 [Trimesh](https://github.com/mikedh/trimesh)。感谢[地标档案](docs/architect/LANDMARKS.md)中列出的摄影作者。[固定版本与来源](docs/architect/UPSTREAM_SOURCE_MAP.md) · [许可与资产署名](docs/THIRD_PARTY_NOTICES.md#minecompanion-architect)

**运行依赖。** [Mineflayer](https://github.com/PrismarineJS/mineflayer) 与 [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder) 提供游戏连接和寻路，[minecraft-data](https://github.com/PrismarineJS/minecraft-data) 提供物品与配方数据。[Fabric API](https://github.com/FabricMC/fabric-api) 和 [Qt for Python](https://doc.qt.io/qtforpython-6/) 支撑两端界面。[llama.cpp](https://github.com/ggml-org/llama.cpp) 用于本机运行 [Qwen](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF)。

**移植与改写。** 资源规划、记忆与任务控制部分移植自 [Mindcraft](https://github.com/mindcraft-bots/mindcraft) 和 [Mindcraft CE](https://github.com/mindcraft-ce/mindcraft-ce)。上下文管理、环境观察与执行验证借鉴并改写了 [Voyager](https://github.com/MineDojo/Voyager) 和 [MineDojo](https://github.com/MineDojo/MineDojo) 的部分机制。[源码对应关系](docs/REFERENCES.md) · [版权声明](docs/THIRD_PARTY_NOTICES.md)

**研究参考。** 交互与寻路参考了 [Numen AI](https://github.com/Dwinovo/minecraft-numen) 和 [Baritone](https://github.com/cabaletta/baritone)。运行时设计研究了 [LangChain](https://github.com/langchain-ai/langchain)、[LangGraph](https://github.com/langchain-ai/langgraph)、[OpenAI Agents SDK](https://github.com/openai/openai-agents-python)、[AutoGen](https://github.com/microsoft/autogen)、[CrewAI](https://github.com/crewAIInc/crewAI)、[Pydantic AI](https://github.com/pydantic/pydantic-ai) 与 [Google ADK](https://github.com/google/adk-python)。这些项目仅用于研究，无需安装。[相关论文与设计取舍](docs/agent-v3/situated-research.md)

## 许可证

本版以 LGPLv3 使用 Qt、PySide6 与 Shiboken 6.11.1。你可以替换兼容的修改版动态库，也可以为调试这些修改而对应用进行逆向工程。

MineCompanion 采用 [MIT 许可证](LICENSE)。第三方组件各自保留原授权，详见[发行许可与源码说明](docs/DISTRIBUTION_LICENSES.md)。本项目为非官方项目，与 Mojang 和 Microsoft 无隶属关系，未获其赞助或背书。
