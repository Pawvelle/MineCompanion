<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>在 Minecraft 里一起探险，也一起造房子。</strong><br>
  一款面向 Minecraft Java 版的双模式 AI 伙伴应用，支持本地模型、在线模型和离线建筑工具。
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b>
  <br><br>
  <a href="#快速开始">快速开始</a> · <a href="#下载">下载</a> · <a href="#生存陪伴">生存陪伴</a> · <a href="#创造建筑">创造建筑</a> · <a href="#模型与费用">模型与费用</a> · <a href="docs/README.md">文档</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-zh-companion.png">
    <img src="docs/assets/app/light-zh-companion.png" width="49%" alt="生存陪伴首页与模型、世界和玩家连接状态">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-zh-entry.png">
    <img src="docs/assets/app/light-zh-entry.png" width="49%" alt="创造建筑首页的地标选择、导入与建筑档案">
  </picture>
</p>

**生存陪伴**会作为独立角色加入世界。说一句「帮我做一把石镐」，伙伴会检查背包、分解配方、寻找缺少的材料。**创造建筑**可以先在桌面推敲蓝图，再到自己的世界勘测地形。你可以比较不同朝向的入口和地基，确认范围后再授权施工。

<p align="center">
  <a href="docs/assets/meadow.webp"><img width="49%" src="docs/assets/meadow.webp" alt="草地上的玩家与伙伴"></a>
  <a href="docs/architect/showcase/cathedral.png"><img width="49%" src="docs/architect/showcase/cathedral.png" alt="在起伏地形上建成的巴黎圣母院"></a>
  <br>
  <sub>Minecraft Java 26.1 实机画面 · <a href="docs/README.md#screenshots">伙伴联机记录</a> · <a href="docs/architect/SHOWCASE.md">巴黎圣母院与星潮观测馆</a></sub>
</p>

## 快速开始

**先用一分钟看看蓝图。** 打开应用，进入「创造建筑」，选择「离线设计」，在「设计选项」中关闭「自动勘测」和「联网查资料」。点击「导入蓝图」，从项目目录选择 [observatory.nbt](docs/architect/showcase/observatory.nbt)。转动这座由 4,368 个方块组成的星潮观测馆，拖动楼层滑条查看内部。预览无需打开游戏、下载模型或登录账号。

### 从源码运行双模式应用

准备好 Git、Conda 和 JDK 25。项目环境包含 Python 3.12 和 Node.js 22。在已启用 Conda 的终端中执行以下命令。

```sh
git clone https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
conda env create -f environment.yml
conda activate minecompanion
python -m pip install -r desktop/requirements.txt
python scripts/setup.py
(cd client-mod && ./gradlew --no-daemon build)
python -m desktop.app
```

Windows 用户请进入 `client-mod` 目录执行 `.\gradlew.bat --no-daemon build`，再返回项目根目录启动应用。Gradle 负责编译配套 Mod，只看桌面预览时可以跳过。如果要让生存伙伴在本机推理，还需在[支持的环境](docs/DEVELOPMENT.md)执行 `python scripts/setup.py --runtime-only` 或手动指定兼容引擎。在「设置 → 界面设置」切换中英文或主题。

## 下载

已发布的 [v0.2.0-preview.1](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1) **仅含生存陪伴**。两种模式都要使用时，请按上方步骤从源码启动，或使用配套的开发版。两版沿用相同版本号，安装 Mod 前请确认主页上有「生存陪伴」和「创造建筑」两个入口。

<details>
<summary>生存陪伴预览版安装包、校验值和平台要求</summary>

| 系统 | 预览版安装包 |
| --- | --- |
| Apple 芯片的 Mac，macOS 15 或更高版本 | [MineCompanion-0.2.0-macOS-arm64.dmg](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-macOS-arm64.dmg) |
| Windows 11，Intel 或 AMD 处理器，x64 | [MineCompanion-0.2.0-Windows-x64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-x64-Setup.exe) |
| Windows 11，Arm 处理器，ARM64 | [MineCompanion-0.2.0-Windows-arm64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-arm64-Setup.exe) |

请核对 [SHA-256 校验值](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/SHA256SUMS)。Mac 用户打开磁盘映像，将应用拖入「应用程序」。Windows 用户在「系统 → 系统信息」核对处理器架构后运行对应安装程序，按需安装 Microsoft Visual C++ 运行库。安装包内置推理引擎、客户端 Mod 和 Fabric API。模型权重可按需另行下载。

Mac 版为临时签名，未经 Apple 公证。Windows 安装包未签名。请保持系统安全防护开启。[预览版说明](docs/release-0.2.0-preview.1.md#简体中文) · [发行许可](docs/DISTRIBUTION_LICENSES.md)
</details>

### 连接 Minecraft

1. 创建独立的 **Minecraft Java 版 26.1** 实例，使用 **Java 25** 和 **Fabric Loader 0.20.1**（最低 0.18.4）。启动一次后，完全退出游戏及其他 Java 程序。
2. 打开「设置 → 客户端 Mod」，选择实例根目录，核对路径后点击「安装或修复」，再「重新检查」。独立应用包含两个 JAR。源码版需另装 [Fabric API](https://modrinth.com/mod/fabric-api) **0.145.1+26.1**。每个 Mod 只保留一份。[Fabric 安装指南](client-mod/README.md)
3. 重启同一实例并进入单人世界。**生存陪伴**需要局域网连接。**创造建筑**直接识别本机集成服务器，请使用有独立备份的测试世界。建筑施工不支持远程服务器和基岩版。

## 生存陪伴

1. 选择[伙伴模型](#模型与费用)。在可信网络中进入游戏，按「Esc → 对局域网开放 → 创建局域网世界」。每次重新进入存档后都要再开放一次。回到应用核对识别出的玩家与端口。
2. 如果世界要求认证，在「设置 → 游戏连接」选择微软账号，为伙伴使用另一个有游戏授权的账号。只有服务器允许时才能使用离线身份。点击「启动伙伴」。独立应用首次启动伙伴时会[下载并校验连接组件](docs/BRIDGE_LICENSES.md)。
3. 按 <kbd>G</kbd> 打开对话、任务、状态和背包，按 <kbd>Y</kbd> 快速聊天。试试「陪我探索附近」「帮我找点吃的」「继续上次没做完的事」。按 <kbd>Esc</kbd> 关闭面板后任务仍会继续。使用原版聊天键 <kbd>T</kbd> 时其他玩家可能看到消息。

![在游戏内标记基地，再询问伙伴基地的坐标](docs/assets/chat.webp)

<details>
<summary>长期记忆、伙伴人格、皮肤与背包</summary>

在基地说「记住这里是基地」，下次回来问「基地在哪？」。应用识别到本机存档后才能跨会话保留地点和共同经历，手动连接缺少该存档标识。在设置中调整「伙伴人格」，或进入「伙伴外观」，用 Classic 或 Slim 模型预览 64×64 PNG。皮肤仅由本机客户端为绑定的离线伙伴渲染。

<img src="docs/assets/status.webp" width="49%" alt="伙伴状态与当前任务"> <img src="docs/assets/inventory.webp" width="49%" alt="背包与装备栏">

[记忆与隐私](docs/client/memory.md) · [皮肤与操作](docs/client/client-refresh.md)
</details>

## 创造建筑

选择「复刻地标」并指定一座[有资料的建筑](docs/architect/LANDMARKS.md)，或选择「自由设计」。离线可以试试「现代博物馆」。使用 Codex 或 API 时可以描述更具体的需求，例如「在山坡上建一座图书馆，入口朝向下坡一侧，门前留一段避雨的走廊」。选择[建筑后端](#模型与费用)，在「设计选项」中检查尺度、参考资料和地形勘测设置。没有打开游戏时请关闭「自动勘测」，再点击「生成蓝图」。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-zh-preview.png">
    <img src="docs/assets/app/light-zh-preview.png" width="100%" alt="星潮观测馆三维蓝图和结构检查">
  </picture>
</p>

1. **看蓝图。** 拖动旋转，右键或按住 Shift 拖动平移，滚轮缩放，双击复位。切换立面和剖面查看细节。用「调整」在本地修改方案，「更多」查看构件及诊断。支持续改的方案可以用原后端接收「反馈」。
2. **选场地。** 自动勘测读取已加载地形并为候选位置排序。通过「勘测选址 → 场地对比」查看高差、保护区、朝向、入口与地基。没有合适场地时，可移到开阔地、等待区块加载或调整建筑尺度后重新勘测。
3. **审核施工。** 施工和回滚前先停止伙伴。本机房主须处于创造模式，允许建造并拥有服务器管理员权限。点击「审核施工」，核对世界、维度、蓝图版本、坐标范围、清除内容和总变更量。勾选确认项，再点「授权施工」。修改蓝图、场地或范围后需要重新审核。
4. **检查结果。** 应用分批施工并回读目标方块。可在批次之间暂停或取消，已经写入的部分会保留。回读能检查施工一致性，建筑的外观、比例和使用体验还需要进游戏查看。
5. **保存与复用。** 在「建筑档案」打开已保存的版本和施工记录，或通过「任务记录」恢复可续接的会话。「更多」可导出 Java 结构 `.nbt`、Sponge v3 `.schem` 和当前视图 PNG。导入的几何文件不携带会话或施工授权。也支持[三维网格](docs/architect/VOXEL.md)及 GeoJSON 建筑轮廓。

> **施工前请备份世界。** 断线后回到原存档并打开原施工记录，单独审核「回滚」。系统只恢复有记录且能安全核对的直接改动。草地变化、随机刻、其他玩家或 Mod 造成的变化可能保留。

## 建筑作品集

[![巴黎圣母院、香港中银大厦、马里布海景别墅和夜曲圣城实机摄影](showcase/architecture/images/cover.jpg)](showcase/architecture/README.md)

四座作品均在 Minecraft Java 26.1 的自然地形上实建并拍摄。建筑程序由 Codex 开发会话辅助编写，巴黎圣母院沿用此前的设计。MineCompanion 导入蓝图、勘测场地，经玩家授权后自动分批施工，并逐格回读验收。

| 建筑 | 类别 | 尺寸（X × Y × Z） | 蓝图方块 |
| --- | --- | ---: | ---: |
| [巴黎圣母院](showcase/architecture/notre-dame/) | 地标复刻 | 72 × 144 × 190 | 130,722 |
| [香港中银大厦](showcase/architecture/bank-of-china-tower/) | 地标复刻 | 53 × 233 × 57 | 47,730 |
| [马里布海景别墅](showcase/architecture/malibu-residence/headland/) | 原创住宅 | 99 × 24 × 101 | 21,634 |
| [夜曲圣城](showcase/architecture/nocturne-citadel-r5/) | 原创哥特式建筑群 | 298 × 251 × 262 | 489,643 |

[实机影集、验收与下载](showcase/architecture/README.md) · [作品清单](showcase/architecture/manifest.json)

## 模型与费用

| 模式 | 在哪里配置 | 使用范围 |
| --- | --- | --- |
| 生存陪伴 · 本地 | 「设置 → 伙伴模型 → 本地 llama.cpp」，下载 Qwen3.5-4B 或导入兼容 GGUF | 在本机推理。[推荐模型](models/manifest.json)文件约 3.03 GB，建议预留 4 GB 磁盘空间并使用 16 GB 内存。 |
| 生存陪伴 · 在线 | 选择 OpenAI、Claude、Gemini、DeepSeek 或 OpenAI 兼容服务，核对地址、模型 ID 和密钥 | 请求发往相应供应商，可能产生费用。 |
| 创造建筑 · 离线设计 | 选择「离线设计」，需要完全离线时关闭「联网查资料」 | 支持内置地标、规则化设计、导入和本地修改。联网查资料会获取公开图片，未知地标名可能发往 Wikidata。 |
| 创造建筑 · 经济 API | 选择「经济 · API → 设置预算」。选 DeepSeek 或兼容服务，填写独立密钥和模型 ID，点「检测模型」。设定正数预算，自定义服务还需在高级设置填写输入和输出单价，然后点「保存」 | 生成或修订结构化建筑配方。单次预算为 0 美元时禁止生成。每轮核对预算和发送内容，实际费用以服务商账单为准。[费用控制](docs/architect/DEEPSEEK.md) |
| 创造建筑 · Codex | 选择「Codex」，点击「连接账号」或当前模型名 | 通过本机官方 App Server 使用为建筑模式授权的 ChatGPT 账号。[接入说明](docs/architect/CODEX_INTEGRATION.md) |

### 连接 Codex

1. 单独安装[官方 CLI](https://developers.openai.com/codex/cli/)，或让应用检测现有安装。当前仅接入 **0.177.x** 并核验实际能力，Apple 芯片 Mac 上实测 **0.177.4**。自动检测失败时，在「高级设置 → 选择程序」指定官方原生可执行文件。macOS 会检查 OpenAI 签名。最新版 CLI 可能超出当前兼容范围。
2. 点击「检测连接」，选择「登录 ChatGPT」并在官方浏览器页面完成授权。建筑模式有独立的配置目录，已登录其他桌面应用时仍可能需要单独授权。请勿分享令牌或浏览器回调地址。[官方登录说明](https://developers.openai.com/codex/auth/) · [App Server](https://developers.openai.com/codex/app-server/)
3. 选择模型，在「高级设置」调整推理强度及工具调用上限，点「保存设置」。每次设计或修订前核对用量提示。实际权限受[套餐额度](https://developers.openai.com/codex/pricing/)和工作区限制，模型出现在列表中不保证可用。应用无法确认仅使用订阅内额度时会暂停，不会自动购买额度或改用单独计费的 GPT API 密钥。

在线设计可能发送需求、已确认的参考图、地形摘要和设计数据。请只提交有权分享的内容。批准模型请求不会授予修改世界的权限。

## 技术架构

| 组件 | 职责 |
| --- | --- |
| [PySide6 桌面应用](desktop/) | 切换模式、配置模型、查看三维蓝图、确认施工。切换页面时保留当前任务。 |
| [Python 核心](companion/) | 管理上下文、记忆、规划、调度、权限和执行结果。统一协调两种模式对同一世界的控制。 |
| [生存伙伴 Bridge](bridge/) | 使用 Node.js 和 Mineflayer 驱动游戏内角色。 |
| [创造建筑](companion/architect/) | Harness 管理任务检查点与模型工具。受限绘图语言将构件和网格编译成方块，[Fabric](client-mod/) 在本机集成服务器逐批检查并执行已批准的计划。 |

**兼容性。** 双模式开发版已在 Apple 芯片 Mac 上进行本机验收。保留 Windows x64 和 ARM64 构建入口，双模式完整流程仍需 Windows 实机验证。详见[桌面验收指南](docs/architect/ACCEPTANCE.md)和[游戏实测记录](docs/architect/END_TO_END_VALIDATION.md)。

[文档导航](docs/README.md) · [Agent 框架](docs/architect/AGENT_HARNESS.md) · [建筑 SDK](docs/architect/BUILDING_SDK.md) · [地形选址](docs/architect/SITE_SELECTION.md) · [源码开发](docs/DEVELOPMENT.md) · [贡献指南](CONTRIBUTING.md)

## 致谢

[Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) 为建筑设计、预览和审批流程提供了灵感。感谢[地标照片作者](docs/architect/LANDMARKS.md)与[建筑及几何工具项目](docs/architect/UPSTREAM_SOURCE_MAP.md)的贡献者。

项目使用 [Mineflayer](https://github.com/PrismarineJS/mineflayer)、[Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder)、[Fabric API](https://github.com/FabricMC/fabric-api)、[Qt for Python](https://doc.qt.io/qtforpython-6/) 和 [llama.cpp](https://github.com/ggml-org/llama.cpp)。Mindcraft、Mindcraft CE、Voyager 和 MineDojo 的移植与改写范围详见[源码对应关系](docs/REFERENCES.md)。[研究参考](docs/README.md#research) · [第三方声明](docs/THIRD_PARTY_NOTICES.md)

## 许可证

MineCompanion 采用 [MIT 许可证](LICENSE)，第三方组件保留各自的许可。Qt、PySide6 和 Shiboken 6.11.1 按 LGPLv3 分发。你可以替换为兼容的修改版共享库，并为调试这些修改而对应用进行逆向工程。[许可及对应源码](docs/DISTRIBUTION_LICENSES.md)

本项目为非官方项目，与 Mojang 和 Microsoft 无隶属关系，未获其赞助或背书。
