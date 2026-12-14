<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>单人存档里，多了一个记得家在哪儿的搭子。</strong><br>
  MineCompanion 把 AI 伙伴带进 Minecraft Java 版，也给你一张能摊开整座城的设计桌。
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b><br>
  <a href="#下载">下载安装包</a> · <a href="#快速开始">快速开始</a> · <a href="#建筑作品集">逛逛作品集</a> · <a href="#常见问题">常见问题</a> · <a href="docs/README.md">文档</a>
</p>

<p align="center">
  <a href="#配置-minecraft"><img src="docs/assets/minecraft.svg" alt="Minecraft Java 26.1 · Fabric"></a>
  <a href="https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0"><img src="docs/assets/version.svg" alt="MineCompanion v0.3.0"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" alt="MIT 许可证"></a>
</p>

<p align="center">
  <a href="#生存陪伴"><img src="docs/assets/meadow.webp" width="49%" alt="玩家和伙伴站在草地上"></a>
  <a href="#创造建筑"><img src="showcase/architecture/images/03-1.jpg" width="49%" alt="夕阳下，马里布海景别墅的露台沿海岬层层展开"></a>
  <br>
  <sub>游戏实拍 · <a href="docs/README.md#screenshots">草地上的第一次碰面</a> · <a href="showcase/architecture/malibu-residence/headland/">马里布海岬的日落</a></sub>
</p>

说好只出去砍棵树。结果过了条河，钻了个山洞，又追着一只羊翻过两座山。天黑了，火把还剩三根，家在哪儿来着？

下次出门前，在门口跟伙伴说一句 **「记住这里是基地」**。走远了再问 **「基地在哪？」**，它就能把坐标报给你。[生存陪伴](#生存陪伴)会以另一个角色加入世界，背着自己的背包，跟你赶路、采集、做工具。

要是回程路上恰好看中一片海岸，想在那儿安第二个家呢？打开[创造建筑](#创造建筑)，把房子转个方向，看看露台能不能朝海、门前要垫几层台阶。选好地方，核对要动的方块，再决定是否开工。

## 快速开始

| 今天想玩什么？ | 从这里开始 |
| --- | --- |
| 找个伙伴一起生存 | [安装桌面应用](#下载) → [选模型](#首次启动与模型选择) → [装好 Mod](#配置-minecraft) → [邀请伙伴](#生存陪伴) |
| 先拆开一座观测馆看看 | [安装桌面应用](#下载) → [下载观测馆蓝图](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt) → [离线打开](#先逛逛星潮观测馆)，无需启动游戏、下载模型或登录账号 |
| 把蓝图建进自己的世界 | [安装桌面应用](#下载) → [配置 Minecraft](#配置-minecraft) → [挑选蓝图](#创造建筑) → [勘测与施工](#在自己的世界里动工) |

> [!TIP]
> **从 v0.2.0 预览版升级？** 先退出旧应用和游戏。安装 v0.3.0 后，记得在「设置 → 客户端 Mod」为原来的实例[安装或修复](#配置-minecraft)，再进游戏。旧版 Mod 缺少建筑服务。

## 下载

[MineCompanion v0.3.0](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0) 把**生存陪伴**和**创造建筑**装进了同一个应用。下面三个安装包都带本地推理引擎、MineCompanion 客户端 Mod **0.1.15** 和 Fabric API，无需另装 Python 或 Node.js。Minecraft、Java 和 Fabric Loader 由游戏启动器管理。只有在本机推理才需要下载模型权重。

| 平台 | 直接下载 |
| --- | --- |
| Windows 11 · Intel / AMD | [Windows x64 安装程序](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-x64-Setup.exe) |
| Windows 11 · Arm | [Windows ARM64 安装程序](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-arm64-Setup.exe) |
| macOS 15 及以上 · Apple 芯片 | [macOS ARM64 磁盘映像](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-macOS-arm64.dmg) |
| Linux / Intel Mac | 仅有[实验性源码路径](#从源码运行双模式应用)，尚未完成实机验证 |

<details>
<summary><b>安装前怎样校验文件？</b></summary>

下载同一发布页的 [SHA256SUMS](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/SHA256SUMS)。在安装包所在文件夹打开终端，运行对应命令。将结果与清单中同名文件的 64 个字符逐一比较，忽略字母大小写。如果不同，请停止安装并从发布页重新下载。

Windows PowerShell，按处理器选一行。

```powershell
Get-FileHash .\MineCompanion-0.3.0-Windows-x64-Setup.exe -Algorithm SHA256
Get-FileHash .\MineCompanion-0.3.0-Windows-arm64-Setup.exe -Algorithm SHA256
```

macOS 终端。

```sh
shasum -a 256 MineCompanion-0.3.0-macOS-arm64.dmg
```

</details>

Windows 安装程序未签名，Mac 应用只有临时签名，未经 Apple 公证。若系统阻止运行，请保持系统防护开启，查看[发行说明](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0)。

### Windows 11

1. 按 <kbd>Win</kbd> + <kbd>I</kbd>，进入「系统 → 系统信息」，看「系统类型」。基于 x64 的处理器选 **x64**，基于 ARM 的处理器选 **ARM64**。Arm 版仅安装向导使用 x64 仿真。
2. 校验后运行下载的 `.exe`，按向导为当前用户安装。若缺少 Visual C++ 运行库，按提示从微软下载，阅读条款并安装。若要求重启，重启后重新打开安装程序。
3. 在开始菜单打开 **MineCompanion**，进入[首次启动](#首次启动与模型选择)。

### macOS

1. 在「苹果菜单 → 关于本机」确认芯片为 Apple M 系列、系统为 macOS 15 或更高版本。
2. 校验后双击 `.dmg`，将 **MineCompanion.app** 拖入「应用程序」。复制完成后推出磁盘映像。
3. 从「应用程序」打开 **MineCompanion**，进入[首次启动](#首次启动与模型选择)。

<sub>双模式开发版在 Apple 芯片 Mac 上做过<a href="docs/architect/END_TO_END_VALIDATION.md">游戏实测</a>。Windows x64 和 ARM64 的完整游戏流程及双账号联机仍待实机验证。</sub>

<details>
<summary>对照双模式首页</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-zh-companion.png">
    <img src="docs/assets/app/light-zh-companion.png" width="49%" alt="生存陪伴首页的模型、世界和玩家状态">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-zh-entry.png">
    <img src="docs/assets/app/light-zh-entry.png" width="49%" alt="创造建筑首页的地标选择、导入与建筑档案">
  </picture>
</p>

</details>

## 首次启动与模型选择

首页上方有「生存陪伴」和「创造建筑」两个入口。想切换中英文？打开「设置 → 界面设置 → 界面语言」（Settings → Appearance → Language），选「简体中文」或 English。同一页也能换主题。

**只想盖房子？** 直接[打开星潮观测馆](#先逛逛星潮观测馆)。想带伙伴出门，就在「设置 → 伙伴模型」中选一种方式。

- **想在电脑上跑。** 选择「本地 llama.cpp → 下载默认模型」，也可以点「导入…」选择已有的兼容 GGUF。默认的 [Qwen3.5-4B Q4_K_M](models/manifest.json) 约 3.03 GB，建议预留 4 GB 磁盘空间，使用 16 GB 内存。下载可续传，校验完成后确认模型已选中。安装包用户将「外部引擎」留空。
- **已有在线模型。** 选择 OpenAI、Claude、Gemini、DeepSeek 或 OpenAI 兼容接口，核对 Base URL，填写模型名称和 API Key。对话及相关记忆可能随请求发给服务商，测试连接也可能计费。

点「测试模型连接」，成功后点「保存并返回」。本地模型在下载和校验完成后可断网测试。首次启动伙伴时请恢复联网。

<a name="连接-minecraft"></a>

## 配置 Minecraft

1. **准备独立实例。** 用有游戏授权的账号登录[游戏启动器](https://www.minecraft.net/zh-hans/download)，选择 **Java 版 26.1** 和 **Java 25**。Prism 或 Modrinth 可新建 Fabric 实例。官方启动器用户先运行一次原版 26.1，退出后用 [Fabric 安装器](https://fabricmc.net/use/installer/) 选择客户端、26.1 和 Loader **0.20.1**（最低 0.18.4），安装并选中生成的 Fabric 配置。基岩版不适用。
2. **先运行一次 Fabric 实例**，到主菜单后完全退出游戏和其他 Java 程序。打开 MineCompanion「设置 → 客户端 Mod」，选择 Prism、Modrinth 的实例根目录或含 `versions/` 的游戏目录。不要直接选 `mods/`。
3. **按版本装好两个 JAR。** 核对目标目录，点击「安装或修复」并确认，再点「重新检查」。安装包会同时装好客户端 Mod 0.1.15 和 Fabric API 0.145.1+26.1。源码版还要把 [Fabric API 0.145.1+26.1](https://modrinth.com/mod/fabric-api/version/0.145.1%2B26.1) 放进该实例游戏目录下的 `mods/`。
4. **重启同一个 Fabric 实例**，新建单人测试世界。想让[伙伴加入](#生存陪伴)才需要对局域网开放。[创造建筑](#创造建筑)直接连接本机单人世界。

<details>
<summary>没有自动找到实例？手动选择游戏目录</summary>

点「选择实例目录…」。官方启动器默认路径如下。若你改过游戏目录，先对照启动器里的实例设置，确认目标 `mods/` 确实属于正在玩的实例。

| 系统 | 默认游戏目录 | 快速打开 |
| --- | --- | --- |
| Windows | `%APPDATA%\.minecraft` | 按 <kbd>Win</kbd> + <kbd>R</kbd>，粘贴路径后回车 |
| macOS | `~/Library/Application Support/minecraft` | 在访达按 <kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>G</kbd>，粘贴路径 |
| Linux | `~/.minecraft` | 在文件管理器里显示隐藏文件 |

Prism 和 Modrinth 用户请从启动器打开实例文件夹，分别找含 `mmc-pack.json` 或 `profile.json` 的目录。

</details>

> [!TIP]
> 更新后，旧 JAR 的文件名可能不变。请以「重新检查」显示的 Mod 版本 **0.1.15** 为准。手动安装源码版时，先备份并移走旧文件，再从 `client-mod/build/libs/` 取不带 `-sources` 的 JAR。每种 Mod 只留一份。[实例目录与手动安装](client-mod/README.md)

## 生存陪伴

1. 在可信网络中按 **Esc → 对局域网开放 → 创建局域网世界**。每次重新进入存档都要再开放一次。回到桌面核对自动识别的玩家名和端口。
2. 世界要求认证时，打开「设置 → 游戏连接 → 账号认证」，选择「微软账号」并保存。伙伴需要**另一个拥有游戏授权的账号**。仅在世界允许时使用离线身份。
3. 点击「启动伙伴」。安装包首次启动伙伴会从 npm [下载并校验连接组件](docs/BRIDGE_LICENSES.md)，约 27 MB，另留 600 MB 磁盘空间。如出现登录提示，在微软登录页输入一次性代码。等桌面显示 **「伙伴已加入世界」**，保持应用运行。
4. 在游戏里按 <kbd>G</kbd> 打开聊天，点「资料」看任务、状态和背包。赶路时用 <kbd>Y</kbd> 快速发消息。原版聊天键 <kbd>T</kbd> 发出的消息可能被其他玩家看到。

**第一趟出门，试试这几句。**

| 你说 | 可以留意什么 |
| --- | --- |
| 「跟着我」 | 走出几格再停下，回头看看伙伴跟到了哪儿。 |
| 「帮我做一把石镐」 | 打开伙伴背包，看看还差木棍还是圆石。能否做成取决于附近的资源和能走通的路。 |
| 「记住这里是基地」→「基地在哪？」 | 站在伙伴看得见你的地方标记坐标。自动识别到存档后，下次进同一世界也能问。 |

![游戏内对话中，伙伴记录并报出同一组基地坐标](docs/assets/chat.webp)

按 <kbd>Esc</kbd> 只是收起面板，任务还会继续。说「停止」后等游戏确认当前任务已取消。想让伙伴离开世界，点桌面端的「停止伙伴」。

<details>
<summary>它会记住什么？能给它换皮肤吗？</summary>

你可以说「我每次出门都带一张床」。偏好跟着你和伙伴的名字走，地点与共同经历按存档区分。手动连接时，地点只保留到这次连接结束。用「查看自动记忆」查看印象，用「关闭自动记忆」暂停使用。记忆以明文保存在本机，请别把密码发进聊天。[记忆与删除范围](docs/client/memory.md)

在「设置 → 伙伴人格」调整说话风格。在「伙伴外观」用 Classic 或 Slim 模型预览 64 × 64 PNG，皮肤只在本机给已绑定的离线伙伴显示。[外观与操作](docs/client/client-refresh.md)

<img src="docs/assets/status.webp" width="49%" alt="伙伴状态和当前任务"> <img src="docs/assets/inventory.webp" width="49%" alt="伙伴背包与装备栏">

</details>

## 创造建筑

### 先逛逛星潮观测馆

设计这座观测馆时，我们给 Codex 提了一次修改意见。穹顶和外廊都留下，入口再加一点蓝色和金色。看看门楣，能找到那颗星吗？

<p align="center">
  <img src="docs/architect/showcase/draft.png" width="49%" alt="初稿的入口、穹顶和外廊">
  <img src="docs/architect/showcase/observatory.png" width="49%" alt="修订后的白石山花与蓝金星纹">
  <br>
  <sub>左为初稿，右为修订版 · <a href="docs/architect/SHOWCASE.md">工作台里的设计过程</a></sub>
</p>

1. 在双模式首页选「创造建筑 → 离线设计」，在「设计选项」关闭「自动勘测」和「联网查资料」。
2. [下载星潮观测馆蓝图（observatory.nbt）](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt)，点击「导入蓝图」选中刚下载的文件。看到 **4,368 个方块**，就打开对了。源码版也可以直接打开[仓库里的副本](docs/architect/showcase/observatory.nbt)。
3. 拖动旋转，滚轮缩放，右键或按住 Shift 拖动平移，双击复位。慢慢拉低楼层滑条，看看穹顶下面藏着什么。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-zh-preview.png">
    <img src="docs/assets/app/light-zh-preview.png" width="100%" alt="星潮观测馆三维预览、楼层与结构检查">
  </picture>
</p>

想从头设计？选「复刻地标」挑一座[有资料的建筑](docs/architect/LANDMARKS.md)，或在「自由设计」里选「现代博物馆」，点「生成蓝图」。离线模式有内置方案。使用 [Codex 或 API](#模型与费用) 时，试着写下你最在意的细节，比如「在山坡上建一座图书馆，入口朝下坡，门口留一段下雨也能坐的长廊」。

### 在自己的世界里动工

1. **备份存档，先用测试世界。** 施工或回滚前点「停止伙伴」。切换页面会保留任务。本机房主需要处于创造模式、允许建造并拥有服务器管理员权限。远程服务器不支持施工。
2. **选位置。** 进入世界，等区块加载，点「勘测选址 → 场地对比」。看看入口通向哪儿、地基有多高、哪些树会被清掉。找不到合适的位置时，去开阔处或缩小建筑后再勘测。
3. **确认再建。** 点「审核施工」，逐项核对世界、维度、版本、坐标范围、移除内容和变更总数。勾选确认项，再点「授权施工」。改动蓝图或选址后需要重新审核。
4. **走进去看看。** 应用分批施工，逐格读回结果。你可以在批次之间暂停或取消，已写入的方块会保留。最后自己走一遍正门和楼梯，看看从窗边望出去是不是你想要的风景。

断线后，回到原存档，从「建筑档案」打开原施工记录。回滚需要单独审核，只能恢复有记录且仍可安全核对的改动。草地生长、其他玩家和 Mod 带来的变化可能保留。[施工与恢复指南](docs/architect/ACCEPTANCE.md)

「更多」可以导出 Java 结构 `.nbt`、Sponge v3 `.schem` 和当前视图 PNG。导入的蓝图只带几何与材料。要接着修改原设计，请在「任务记录」里找可续改的会话，用「反馈」告诉原模型哪些要保留。[蓝图复用](docs/architect/SHOWCASE_HANDOFF.md) · [三维网格与轮廓](docs/architect/VOXEL.md)

## 建筑作品集

[![巴黎圣母院、香港中银大厦、马里布海景别墅与夜曲圣城的游戏实拍](showcase/architecture/images/cover.jpg)](showcase/architecture/README.md)

从一栋海边住宅到近 49 万格的夜曲圣城，这四座建筑都能下载蓝图。克隆仓库后，在浏览器打开 `showcase/architecture/index.html`，点开一张照片，再用左右方向键翻页。

| 作品 | 尺寸（宽 × 高 × 深） | 蓝图方块 | 拿来试试 |
| --- | --- | ---: | --- |
| [巴黎圣母院](showcase/architecture/notre-dame/) | 72 × 144 × 190 | 130,722 | [主体蓝图](showcase/architecture/notre-dame/blueprints/body.schem) |
| [香港中银大厦](showcase/architecture/bank-of-china-tower/) | 53 × 233 × 57 | 47,730 | [主体蓝图](showcase/architecture/bank-of-china-tower/blueprints/body.schem) |
| [马里布海景别墅](showcase/architecture/malibu-residence/headland/) | 99 × 24 × 101 | 21,634 | [主体蓝图](showcase/architecture/malibu-residence/headland/blueprints/body.schem) |
| [夜曲圣城](showcase/architecture/nocturne-citadel-r5/) | 298 × 251 × 262 | 489,643 | [七区拼装顺序](showcase/architecture/README.md#reproduce-the-blueprints--离线重放) |

这四份设计来自开发时用 Codex 辅助编写的程序。MineCompanion 导入蓝图，在自然地形上勘测选址，经玩家授权分批施工，再逐格核对结果。换到你的世界，需要重新勘测和授权。[实机验收记录](showcase/architecture/manifest.json)

## 模型与费用

[生存伙伴的模型](#首次启动与模型选择)和建筑设计分开配置。离线设计可以导入和调整蓝图、复刻内置地标。想全程离线，请关闭「联网查资料」，开启后会获取公开图片，也可能把陌生地标名发给 Wikidata。

<a name="连接-codex"></a>

<details>
<summary><b>用 Codex 修改设计</b></summary>

1. 单独安装[官方 CLI](https://developers.openai.com/codex/cli/)。目前适配 **0.177.x**，已在 Apple 芯片 Mac 验证 **0.177.4**。其他版本可能无法连接。
2. 选「Codex → 连接账号 → 检测连接」。没有自动找到程序时，在「高级设置 → 选择程序」指定官方原生可执行文件。点击「登录 ChatGPT」，在官方浏览器页面完成独立授权。不要分享令牌或回调地址。
3. 选择模型，在「高级设置」调整推理强度与工具调用上限，保存设置。每轮确认用量和发送内容。权限取决于套餐与工作区，无法确认订阅内额度时会暂停。[接入与限制](docs/architect/CODEX_INTEGRATION.md)

</details>

<details>
<summary><b>用 DeepSeek 或兼容 API 设计</b></summary>

选「经济 · API → 设置预算」，填写服务地址、独立密钥和模型 ID，点击「检测模型」。为本轮设置正数美元预算，自定义服务还需填写输入、输出单价，再保存。预算为 0 时禁止生成。实际费用以服务商账单为准。[费用控制](docs/architect/DEEPSEEK.md)

</details>

在线设计可能发送需求、确认过的参考图、地形摘要和设计数据。只提交有权分享的内容。批准模型请求后，施工仍需单独授权。

## 常见问题

| 遇到的情况 | 先检查这里 |
| --- | --- |
| 首页找不到「创造建筑」 | 退出旧预览版，打开[双模式 v0.3.0](#下载)。能看蓝图却无法勘测？检查该实例是否[装好客户端 Mod 0.1.15](#配置-minecraft)。 |
| 按 G 能打开面板，伙伴却没出现 | 面板能打开只说明 Mod 已加载。确认世界已重新开放局域网、端口正确、账号获准加入，再看桌面是否显示「伙伴已加入世界」。 |
| 提示缺少游戏连接组件 | 安装包首次连接需要访问 npm。源码版请确认 `node -v` 为 22.x，在项目根目录用虚拟环境的 Python 重跑 `scripts/setup.py`。 |
| 勘测找不到位置 | 等待周围区块加载，移到开阔处，再调整朝向或缩小建筑。[选址指南](docs/architect/SITE_SELECTION.md) |

仍有问题？请在 [Issues](https://github.com/Pawvelle/MineCompanion/issues) 附上系统、处理器架构、安装来源、复现步骤和脱敏后的提示。请勿上传账号信息、密钥、原始日志和存档。

## 从源码运行双模式应用

**可选。** 已经用安装包启动的玩家可以跳过。已有 Conda 环境可看[开发指南](docs/DEVELOPMENT.md)。

准备 [Git](https://git-scm.com/downloads/)、[Python 3.13](https://www.python.org/downloads/)（也支持 3.12）。连接游戏还需 [JDK 25](https://adoptium.net/temurin/releases/?version=25)，让 `JAVA_HOME` 指向它。生存陪伴另需 [Node.js 22.23.5 和 npm](https://nodejs.org/en/download/archive/v22.23.5)。按电脑架构选择对应版本，安装后重开终端。

在新目录中执行下方对应的一组命令。**只看桌面蓝图**时，装完 Python 依赖就能执行最后一行。此时生存页可能显示「启动环境不完整」，仍可切到「创造建筑」。完整构建会通过仓库自带的 Gradle Wrapper 下载依赖。

<details>
<summary><b>Windows x64 / ARM64 · PowerShell</b></summary>

```powershell
git clone --depth 1 --branch main https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r desktop/requirements.txt
.\.venv\Scripts\python.exe scripts/setup.py
$env:MINECOMPANION_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
Push-Location client-mod
try { .\gradlew.bat --no-daemon build } finally { Pop-Location }
.\.venv\Scripts\python.exe -m desktop.app
```

若用 Python 3.12，把 `py -3.13` 换成 `py -3.12`。下次在项目根目录运行最后一行即可。

</details>

<details>
<summary><b>macOS / Linux · 终端</b></summary>

```sh
git clone --depth 1 --branch main https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r desktop/requirements.txt
python scripts/setup.py
(cd client-mod && ./gradlew --no-daemon build)
python -m desktop.app
```

若用 Python 3.12，把 `python3.13` 换成 `python3.12`。Linux 需要图形桌面和 Python 的 `venv` 模块。下次在项目根目录运行 `.venv/bin/python -m desktop.app` 即可。

</details>

**打算让伙伴在本机推理？** 测试模型前先退出桌面应用，按照下面的说明准备引擎，再重新打开应用。下载命令在项目根目录运行，需要 `curl`。安装包用户和仅使用在线模型的用户可以跳过。

- Windows x64 / ARM64 用 `.\.venv\Scripts\python.exe scripts/setup.py --runtime-only`。
- Apple 芯片 Mac 用 `.venv/bin/python scripts/setup.py --runtime-only`。
- Linux / Intel Mac 需自行准备兼容的 [llama-server](https://github.com/ggml-org/llama.cpp/releases)，在「设置 → 伙伴模型 → 外部引擎（可选）」选择可执行文件。Linux 下伙伴 API 密钥仅在本次进程中保留。

## 技术架构

[PySide6 桌面](desktop/)负责预览与确认，[Python 核心](companion/)管理记忆、规划和任务调度。[Mineflayer Bridge](bridge/)驱动伙伴在游戏中行动。[建筑模块](companion/architect/)把构件编译成方块，由 [Fabric 客户端](client-mod/)在本机集成服务器上执行获批的变更。

[文档导航](docs/README.md) · [开发与测试](docs/DEVELOPMENT.md) · [Agent 框架](docs/architect/AGENT_HARNESS.md) · [建筑 SDK](docs/architect/BUILDING_SDK.md) · [实机验证](docs/architect/END_TO_END_VALIDATION.md) · [贡献指南](CONTRIBUTING.md)

## 致谢

[Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) 为建筑设计、预览和审批流程提供了灵感。感谢[地标照片作者](docs/architect/LANDMARKS.md)与[建筑及几何工具项目](docs/architect/UPSTREAM_SOURCE_MAP.md)的贡献者。

项目使用 [Mineflayer](https://github.com/PrismarineJS/mineflayer)、[Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder)、[Fabric API](https://github.com/FabricMC/fabric-api)、[Qt for Python](https://doc.qt.io/qtforpython-6/) 和 [llama.cpp](https://github.com/ggml-org/llama.cpp)。Mindcraft、Mindcraft CE、Voyager 和 MineDojo 的移植与改写范围详见[源码对应关系](docs/REFERENCES.md)。[研究参考](docs/README.md#research) · [第三方声明](docs/THIRD_PARTY_NOTICES.md)

## 许可证

MineCompanion 采用 [MIT 许可证](LICENSE)，第三方组件保留各自的许可。Qt、PySide6 和 Shiboken 6.11.1 按 LGPLv3 分发。你可以替换为兼容的修改版共享库，并为调试这些修改而对应用进行逆向工程。[许可及对应源码](docs/DISTRIBUTION_LICENSES.md)

本项目为非官方项目，与 Mojang 和 Microsoft 无隶属关系，未获其赞助或背书。
