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
  <a href="CHANGELOG.md"><img src="docs/assets/version.svg" alt="v0.1.0"></a>
  <a href="client-mod/README.md"><img src="docs/assets/minecraft.svg" alt="Minecraft Java 26.1 · Fabric"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" alt="MIT License"></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b>
  <br><br>
  <a href="#快速开始">快速开始</a>　·　<a href="#一起游玩">使用指南</a>　·　<a href="#技术架构">技术架构</a>　·　<a href="docs/README.md">文档</a>　·　<a href="CONTRIBUTING.md">参与贡献</a>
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

## 快速开始

**已经装好了？** 进入世界并开放局域网，打开 MineCompanion，点 **启动伙伴**，回游戏按 **G**。[查看操作指南](#一起游玩)。

当前提供**源码和构建脚本**。首次使用按下方步骤生成客户端 Mod 和启动器，暂无独立安装包。界面与主要验证用语为简体中文。

### 1. 准备环境

| 项目 | 要求 |
| --- | --- |
| 系统 | 已在 Apple Silicon macOS 验证。Windows x64 和 ARM64 提供推理程序下载，尚未完成整机验证。Linux 和 Intel Mac 需自行准备推理程序或选用在线模型。 |
| 游戏 | Minecraft Java **26.1**，Fabric Loader **0.20.1**（最低 **0.18.4**），Fabric API **0.145.1+26.1**。用 **JDK 25** 构建 Mod。 |
| 工具 | Git、curl 和 Conda（Miniconda、Miniforge 或 Anaconda）。[environment.yml](environment.yml) 已锁定 Python **3.12.16** 和 Node.js **22.23.5**。生成 macOS 应用还需 Xcode 命令行工具。 |
| 本地推理 | 参考设备为 M4、**16 GB** 统一内存。模型和推理程序建议预留 **4 GB** 磁盘，游戏、Conda 环境与 Gradle 缓存另计。内存紧张时可以用 Lite 接在线模型。 |

### 2. 安装项目依赖

在已初始化 Conda 的终端运行，Windows 可使用已启用 Conda 的 PowerShell。macOS 缺少命令行工具时先运行 `xcode-select --install`。后续步骤都在这个环境、仓库根目录执行。

```sh
git clone https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
conda env create -f environment.yml
conda activate minecompanion
python -m pip install -r desktop/requirements.txt
```

已有项目环境时跳过创建。如需更新锁定依赖，运行 `conda env update -f environment.yml` 后再安装桌面依赖。

**以下命令二选一。** 两者都用 `npm ci` 安装 Node Bridge，共用同一套智能体。

**Full** · 适合 Apple Silicon 或 Windows 本地运行。下载 [Qwen3.5-4B Q4_K_M](models/manifest.json)（3.03 GB）和 [llama.cpp b13065](runtime/manifest.json)。已有且通过校验的权重会直接复用。

```sh
python scripts/setup.py --edition full
```

**Lite** · 自备 GGUF 和 `llama-server`，或使用在线服务。跳过模型及推理程序下载。

```sh
python scripts/setup.py --edition lite
```

### 3. 安装 Fabric 客户端

用 [Prism Launcher](https://prismlauncher.org/) 或兼容启动器新建 **26.1** 实例，选择 Fabric Loader **0.20.1** 和 Java **25**。先运行一次再完全退出游戏。按所在平台构建 Mod。

**macOS**

```sh
export JAVA_HOME="$(/usr/libexec/java_home -v 25)"
(cd client-mod && ./gradlew --no-daemon build)
```

**Windows PowerShell** · 先将 `JAVA_HOME` 指向 JDK 25。

```powershell
cd client-mod
.\gradlew.bat --no-daemon build
cd ..
```

Linux 先将 `JAVA_HOME` 指向 JDK 25，再运行 `(cd client-mod && ./gradlew --no-daemon build)`。首次构建需要联网。

在 Prism 中选择实例，进入 **编辑 → 模组 → 添加文件**，加入下列两个文件，也可复制到实例的 `minecraft/mods/` 目录。只需装在玩家客户端。

- [Fabric API](https://modrinth.com/mod/fabric-api/versions?g=26.1) `0.145.1+26.1`
- `client-mod/build/libs/minecompanion-client-0.1.14.jar`

只保留一个 MineCompanion JAR，不要安装 `-sources.jar`。已有 `MineCompanion-Fabric-26.1` Prism 实例时，可在构建后退出游戏，通过 **设置 → 客户端 Mod → 备份并更新** 升级。[Mod 指南](client-mod/README.md)

### 4. 打开 MineCompanion

macOS 首次运行以下命令，再双击项目根目录的 **MineCompanion.app**。保留工程与运行环境，移动位置后重新生成。

```sh
python scripts/build_app.py
```

Windows、Linux 或希望直接运行的 macOS 用户，在已激活的环境中执行以下命令。

```sh
python -m desktop.app
```

### 5. 配置模型

进入 **设置 → 模型**，选择 **保存并返回**。下次启动会沿用上次的配置。

**本地运行。** 选择 **本地 llama.cpp**。Full 通常会自动填好两个路径。启动器优先复用已保存的路径，再查找 `models/` 下唯一的 `.gguf`，以及 `runtime/` 或 `PATH` 中的 `llama-server`。如果有多个模型，直接选定兼容的 GGUF 和可执行文件（Windows 为 `llama-server.exe`）。建议使用能按要求返回结构化结果的模型。启动时会自动检查就绪状态，无需提前测试。

**在线运行。** 选择 OpenAI、Anthropic Claude、Gemini、DeepSeek 或 OpenAI 兼容接口。核对 **模型名称**（Model ID），填写 **API Key** 和服务商提供的 **Base URL**。兼容接口填写 API 根地址，例如 `https://api.example.com/v1`。只连接可信服务。

> 在线测试和游玩可能收费，对话、游戏上下文与相关记忆可能发送给服务商。启动器优先使用 macOS 钥匙串。系统密钥服务不可用时，密钥可能只在本次运行中有效。不要把密钥提交到 Git。

### 6. 第一次加入世界

1. 在装好 Mod 的实例中进入单人世界。按 **Esc → 对局域网开放 → 创造一个局域网世界**。仅在可信网络开放，无需开启作弊。重新进入存档后需再次开放。
2. 打开 MineCompanion，核对首页的玩家和模型。Mod 会自动上报本机单人世界的 LAN 端口和玩家名。
3. 点击 **启动伙伴**。看到 **伙伴已加入世界** 后，回到游戏找到她。关掉其他菜单，按 **G** 打开面板。面板会自动连接，无需填写令牌。

**身份认证。** 主玩家名填写你的游戏内用户名。伙伴需要独立身份。桌面默认选择「离线局域网」，仅适用于明确允许离线身份的环境。需认证时，使用允许机器人加入的服务器和另一个已授权的游戏账号，先经[命令行](#命令行)完成首次微软设备登录，再到 **设置 → 游戏连接** 选择 **微软账号**。

**手动连接。** 同时打开多个世界、连接远程服务器或自动发现失败时，在 **设置 → 游戏连接** 勾选 **手动填写服务器和玩家信息**，输入地址（本机为 `127.0.0.1`）、本次端口和主玩家名。保存后重新启动伙伴。取消勾选即可恢复自动发现。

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

### 命令行

<details>
<summary>跳过桌面启动器，直接运行智能体</summary>

在项目根目录激活 `minecompanion` 环境。将 `51234` 替换为当前端口，`AlexSnow` 替换为你的游戏内名称。命令行默认微软认证，首次按提示完成设备登录。仅在允许离线身份的环境追加 `--auth offline`。

```sh
python main.py --edition full --provider local --host 127.0.0.1 --port 51234 --owner AlexSnow --client-port 0 --no-native-chat
```

使用 OpenAI 兼容服务时，在本机将 [.env.example](.env.example) 复制为 `.env`，填写 `MINECOMPANION_API_KEY`，替换示例地址及 `MODEL_ID`。

```sh
python main.py --edition lite --provider openai_compatible --base-url https://api.example.com/v1 --model MODEL_ID --host 127.0.0.1 --port 51234 --owner AlexSnow --client-port 0 --no-native-chat
```

`--client-port 0` 自动选择本机面板端口。未安装 Mod 时，可同时省略 `--client-port 0` 和 `--no-native-chat`，改用原版聊天。按 **Ctrl+C** 结束会话。
</details>

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 模型无法加载 | 核对两个文件路径、可用内存和程序平台。运行 `python scripts/download_model.py` 校验或续传默认 GGUF。详细原因见 **日志 → 高级诊断**。 |
| 一直等待游戏 | 确认已进入单人世界，再次开放局域网并关闭手动模式。多个实例时关闭多余实例或手动指定。 |
| 伙伴无法加入 | 核对本次开放的端口、服务器认证方式及机器人准入规则。伙伴不能与玩家同名。 |
| Fabric 报错或 G 没反应 | 核对实例、游戏、Loader 与 API 版本，退出游戏后检查是否重复安装。排查按键冲突，关闭其他菜单再按 G。 |

**使用边界。** 复杂地形、缺少资源或长时间中断可能让任务无法继续。小模型可能记错经历或回答不准，实时数据以状态面板为准。[验证范围](docs/release-0.1.0.md) · [反馈问题](https://github.com/Pawvelle/MineCompanion/issues)

`.local/` 和 `~/.minecompanion/` 包含本机私有数据。迁移前备份设置和明文记忆。反馈问题时请先脱敏，不要上传凭据、存档或个人记忆。

## 技术架构

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img src="docs/assets/architecture-light.svg" width="100%" alt="桌面与 Fabric 连接 Python 运行时，由后者调用模型并通过 Mineflayer 控制伙伴">
</picture>

[启动器](desktop/) 读取 [Fabric 客户端](client-mod/) 发布的本机世界信息并启动会话。[Python 运行时](companion/) 结合观察、记忆与模型决策，校验权限和动作结果。[Node Bridge](bridge/) 负责连接游戏、执行动作并返回实际结果。

[架构详解](docs/ARCHITECTURE.md) · [接口契约](contracts/) · [研究与评测](docs/README.md#research) · [开发测试](docs/DEVELOPMENT.md) · [贡献指南](CONTRIBUTING.md)

## 致谢

**运行依赖。** [Mineflayer](https://github.com/PrismarineJS/mineflayer) 与 [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder) 提供游戏连接和寻路，[minecraft-data](https://github.com/PrismarineJS/minecraft-data) 提供物品与配方数据。[Fabric API](https://github.com/FabricMC/fabric-api) 和 [Qt for Python](https://doc.qt.io/qtforpython-6/) 支撑两端界面。[llama.cpp](https://github.com/ggml-org/llama.cpp) 用于本机运行 [Qwen](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF)。

**移植与改写。** 资源规划、记忆与任务控制部分移植自 [Mindcraft](https://github.com/mindcraft-bots/mindcraft) 和 [Mindcraft CE](https://github.com/mindcraft-ce/mindcraft-ce)。上下文管理、环境观察与执行验证借鉴并改写了 [Voyager](https://github.com/MineDojo/Voyager) 和 [MineDojo](https://github.com/MineDojo/MineDojo) 的部分机制。[源码对应关系](docs/REFERENCES.md) · [版权声明](docs/THIRD_PARTY_NOTICES.md)

**研究参考。** 交互与寻路参考了 [Numen AI](https://github.com/Dwinovo/minecraft-numen) 和 [Baritone](https://github.com/cabaletta/baritone)。运行时设计研究了 [LangChain](https://github.com/langchain-ai/langchain)、[LangGraph](https://github.com/langchain-ai/langgraph)、[OpenAI Agents SDK](https://github.com/openai/openai-agents-python)、[AutoGen](https://github.com/microsoft/autogen)、[CrewAI](https://github.com/crewAIInc/crewAI)、[Pydantic AI](https://github.com/pydantic/pydantic-ai) 与 [Google ADK](https://github.com/google/adk-python)。这些项目仅用于研究，无需安装。[相关论文与设计取舍](docs/agent-v3/situated-research.md)

## 许可证

MineCompanion 采用 [MIT 许可证](LICENSE)。第三方组件各自保留原授权。本项目为非官方项目，与 Mojang 和 Microsoft 无隶属关系，未获其赞助或背书。
