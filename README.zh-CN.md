<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>「哎，你过来看。这地方盖个家怎么样？」</strong><br>
  MineCompanion 给你的 Minecraft 单人世界添了个 AI 搭子，还带来一张能摊开整座城的设计桌。
</p>

<p align="center">
  <a href="#下载"><b>下载</b></a> · <a href="#快速开始">上手</a> · <a href="#建筑作品集">作品集</a> · <a href="#常见问题">帮助</a> · <a href="README.md">英文版</a>
</p>

<p align="center">
  <a href="#配置-minecraft"><img src="docs/assets/minecraft.svg" width="154" alt="Minecraft Java 版 26.1 与 Fabric"></a>
  <a href="https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0"><img src="docs/assets/version.svg" width="89" alt="版本 0.3.0"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" width="80" alt="MIT 许可证"></a>
</p>

<p align="center">
  <a href="#生存陪伴"><img src="docs/assets/readme/companion.jpg" width="49%" alt="生存陪伴，草地上一起看镜头的两个人"></a>
  <a href="#创造建筑"><img src="docs/assets/readme/architect.jpg" width="49%" alt="创造建筑，日落时分的海岬别墅"></a>
</p>

出门前说好只砍一组橡木。走到海边，太阳刚好落在两棵树中间。你站那儿看了半天，连厨房的窗户该开在哪儿都想好了。

在**生存陪伴**里说句「跟着我」，伙伴就会和你一起沿着海岸找地方。它有自己的背包，能采集、做工具，还能帮你记下这片海滩的坐标。切到**创造建筑**，把房子转半圈，看看厨房能不能看见日落，台阶会不会直接通进海里。

## 快速开始

[装好 MineCompanion](#下载)，首页上方就有两种玩法。想先试哪一个？

- **我就想拆开屋顶看看。** [打开星潮观测馆](#先逛逛星潮观测馆)，不用启动游戏、下载模型或登录账号。
- **我的生存档还缺个人。** [选个模型](#首次启动与模型选择)，[装好模组](#配置-minecraft)，再[叫伙伴进来](#生存陪伴)。
- **我已经看中一块地了。** [配好游戏](#配置-minecraft)，先在自己的创造世界副本里[试着盖一栋](#在自己的世界里动工)。

## 建筑作品集

拍巴黎圣母院的时候，刚好赶上太阳走到两座钟楼之间。放大第一张，看看能不能找到藏在阳光里的尖塔。

[![游戏实拍。上排依次为巴黎圣母院西立面、香港中银大厦、马里布海景别墅，下排为夜曲圣城全景](showcase/architecture/images/cover.jpg)](showcase/architecture/README.zh-CN.md)

| 图里的建筑 | 方块数 | 把蓝图带回去 |
| --- | ---: | --- |
| 01 · [巴黎圣母院](showcase/architecture/README.zh-CN.md#巴黎圣母院) | 130,722 | [下载教堂蓝图](showcase/architecture/notre-dame/blueprints/body.schem) |
| 02 · [香港中银大厦](showcase/architecture/README.zh-CN.md#香港中银大厦) | 47,730 | [下载大厦蓝图](showcase/architecture/bank-of-china-tower/blueprints/body.schem) |
| 03 · [马里布海景别墅](showcase/architecture/README.zh-CN.md#马里布海景别墅) | 21,634 | [下载别墅蓝图](showcase/architecture/malibu-residence/headland/blueprints/body.schem) |
| 04 · [夜曲圣城](showcase/architecture/README.zh-CN.md#夜曲圣城) | 489,643 | [七区蓝图与拼装顺序](showcase/architecture/README.zh-CN.md#拼装夜曲圣城) |

这四座建筑来自开发期间用 Codex 辅助编写的设计程序。我们把蓝图导入 MineCompanion，在自然地形上选址，确认方案后分批施工，[逐格核对了实建结果](showcase/architecture/manifest.json)。点蓝图链接后，在文件页选择下载原始文件。想进门看看？翻翻[实拍影集](showcase/architecture/README.zh-CN.md)，或在本地打开 `showcase/architecture/index.html`，点右上角的「ZH」切换到中文，放大图片后用方向键翻页。

## 下载

[双模式完整版 v0.3.0](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0) 已经带上本地推理引擎、客户端模组 **0.1.15** 和 Fabric API。三个安装包都不用另装 Python 或 Node.js。

| 你的电脑 | 直接下载 | 安装方法 |
| --- | --- | --- |
| Windows 11 · 英特尔或 AMD 处理器 | [下载 x64 安装程序](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-x64-Setup.exe) | [安装步骤](#windows-11) |
| Windows 11 · Arm 处理器 | [下载 ARM64 安装程序](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-arm64-Setup.exe) | [安装步骤](#windows-11) |
| macOS 15 及以上 · Apple 芯片 | [下载 Mac 磁盘映像](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-macOS-arm64.dmg) | [安装步骤](#macos) |
| Linux 或英特尔芯片 Mac | [从源码运行](#从源码运行双模式应用) | 实验性支持，尚未实机验证 |

> [!IMPORTANT]
> **从预览版升级？** 先退出游戏和旧应用。装好新版后，到「设置 → 客户端 Mod」里选回原来的实例，点「安装或修复」。游戏里的旧模组也得更新，工作台才能勘测和施工。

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

Windows 安装程序未签名，Mac 应用只有临时签名，未经 Apple 公证。若系统拦截，请保持安全防护开启，查看[发行说明](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0)。

### Windows 11

1. 按 <kbd>Win</kbd> + <kbd>I</kbd>，在「系统 → 系统信息」查看「系统类型」。基于 x64 的处理器选 x64，基于 ARM 的处理器选 ARM64。Arm 版只有安装向导使用 x64 仿真。
2. 校验后双击 `.exe`，按向导为当前用户安装。如果缺少 Visual C++ 运行库，按提示从微软下载，阅读条款并安装。需要重启时，重启后重新打开安装程序。
3. 在开始菜单里打开 **MineCompanion**。

### macOS

1. 打开「苹果菜单 → 关于本机」，确认使用 Apple M 系列芯片，系统为 macOS 15 或更高版本。
2. 双击校验过的 `.dmg`，把 **MineCompanion.app** 拖进「应用程序」，复制完成后推出磁盘映像。
3. 从「应用程序」打开 **MineCompanion**。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-companion.png">
    <img src="docs/assets/app/light-en-companion.png" width="49%" alt="生存陪伴首页">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-entry.png">
    <img src="docs/assets/app/light-en-entry.png" width="49%" alt="创造建筑首页">
  </picture>
  <br>
  <sub>左边是生存陪伴，右边是创造建筑。点窗口上方的按钮就能切换。在「设置 → 界面设置 → 界面语言」里可选简体中文。</sub>
</p>

<sub>三个安装包均已通过<a href="https://github.com/Pawvelle/MineCompanion/actions/runs/49301652865">自动化验收</a>。Windows 个人电脑上的完整游戏流程及双账号联机仍待实机验证。</sub>

## 创造建筑

### 先逛逛星潮观测馆

从正门望进去，能看见一截金色的弧线。它绕了多大一圈？把穹顶剖开就知道了。

1. [下载观测馆蓝图](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt)。打开「创造建筑 → 离线设计」，在「设计选项」里关掉「自动勘测」和「联网查资料」。
2. 点「导入蓝图」，选中 `observatory.nbt`。右边显示 **4,368 格**就对了。拖动旋转，滚轮缩放，用右键拖动或按住 <kbd>Shift</kbd> 拖动平移，双击复位。
3. 把左下角的「外观」切到「剖面」，慢慢拉低楼层滑条。再点一下月亮，看看天黑以后哪几盏灯亮了。

<p align="center">
  <img src="docs/assets/readme/observatory-exterior.png" width="32%" alt="白天的观测馆和外廊">
  <img src="docs/assets/readme/observatory-cut.png" width="32%" alt="剖开穹顶后露出的金色子午环">
  <img src="docs/assets/readme/observatory-night.png" width="32%" alt="夜景预览里亮起来的廊灯">
  <br>
  <sub>同一份蓝图的外观、剖面和夜景，均截自建筑工作台。</sub>
</p>

<details>
<summary>楼层滑条和夜景按钮在哪里？</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-preview.png">
    <img src="docs/assets/app/light-en-preview.png" width="100%" alt="楼层滑条和月亮按钮在预览图下方">
  </picture>
</p>

</details>

第一稿的门头有点素。我们请 Codex 保留穹顶和拱廊，在入口添一点蓝和金。你可以[对照两稿找不同](docs/architect/SHOWCASE.md)，也可以[自己提个要求](#模型与费用)，试试它会怎么改。

想从零开始？离线也能「复刻地标」，或在「自由设计」里选「现代博物馆」，点「生成蓝图」。「更多」里可以导出结构文件 `.nbt`、蓝图 `.schem` 或当前视图。导入文件只带形状和材料。要接着和原模型商量改哪儿，去「任务记录」找能续改的会话，点「反馈」。

## 首次启动与模型选择

只有生存陪伴需要先给伙伴选模型。只想把房子盖进存档？直接去[配置游戏](#配置-minecraft)。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/dark-model.png">
    <img src="docs/assets/readme/light-model.png" width="78%" alt="伙伴模型设置中的本地下载入口">
  </picture>
</p>

打开「设置 → 伙伴模型」，选一种聊天方式。

- **在自己电脑上跑。** 选择「本地 llama.cpp → 下载默认模型」，或导入已有的兼容 GGUF 文件。默认的 [Qwen3.5-4B Q4_K_M](models/manifest.json) 约 3.03 GB，预留 4 GB 磁盘空间，建议有 16 GB 内存。下载能续传，校验完成后确认已选中模型。安装包用户把外部引擎一栏留空就好。
- **接入在线服务。** 可选 OpenAI、Claude、Gemini、DeepSeek 或兼容服务。核对服务地址，填好模型标识和密钥。服务商可能收到近期对话和相关记忆，测试连接也可能收费。

点「测试模型连接」，通过后点「保存并返回」。本地模型校验后可以断网测试，第一次让伙伴加入世界前记得连回网络。

<a name="连接-minecraft"></a>

## 配置 Minecraft

准备 **Minecraft Java 版 26.1** 和 **Java 25**。基岩版不能使用这套模组。

1. 用有游戏授权的账号登录[启动器](https://www.minecraft.net/zh-hans/download)。用 Prism 或 Modrinth 可以直接新建独立的 Fabric 实例。用官方启动器时，先运行一次原版 26.1，退出后打开 [Fabric 安装器](https://fabricmc.net/use/installer/)，选择客户端、26.1 和加载器 **0.20.1**（最低 0.18.4），安装并选中新配置。
2. 启动一次这个 Fabric 实例。到游戏主菜单后，完全退出游戏和其他 Java 程序。在「设置 → 客户端 Mod」里选实例根目录，或含 `versions/` 的游戏目录。不要直接选 `mods/`。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/dark-mod-panel.png">
    <img src="docs/assets/readme/light-mod-panel.png" width="78%" alt="客户端模组设置中的重新检查与手动选择入口">
  </picture>
</p>

3. 核对目标目录，点「安装或修复」并确认。点「重新检查」，认准版本号 **0.1.15**。旧文件名可能会保留，配套的 **Fabric API 0.145.1+26.1** 会一起装好。
4. 用刚才的实例重启游戏，新建单人测试世界。想带[伙伴出门](#生存陪伴)才需要对局域网开放，[创造建筑](#在自己的世界里动工)可以直接连接本机单人世界。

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

## 生存陪伴

<p align="center">
  <img src="docs/assets/companion.webp" width="84%" alt="伙伴站在河边的矢车菊和蒲公英中间">
  <br>
  <sub>没错，花丛里那位就是今天跟你一起出门的人。</sub>
</p>

1. 在可信网络里按 <kbd>Esc</kbd>，选「对局域网开放 → 创建局域网世界」。每次重进存档都要再开一次，回到桌面核对玩家名和端口。
2. 世界要求认证时，到「设置 → 游戏连接 → 账号认证」选择「微软账号」并保存。伙伴需要**另一个有游戏授权的账号**。只有世界允许时才能用离线身份。
3. 点「启动伙伴」。首次会从 npm [下载并校验连接组件](docs/BRIDGE_LICENSES.md)，约 27 MB，请留出 600 MB 磁盘空间。若提示登录，在微软登录页输入一次性代码。等桌面显示「伙伴已加入世界」，保持应用运行。

在家门口站到伙伴看得见你的地方，按 <kbd>G</kbd>，说一句 **「记住这里是基地」**。再叫它「跟着我」。过了河，回头看看，问它一句 **「基地在哪？」**。

要下矿了？试试「帮我做一把石镐」。点聊天面板里的「资料」，翻翻伙伴的背包。木棍够吗？圆石还差几块？附近有什么材料、能不能走到，都关系到这把镐能不能做出来。

赶路时按 <kbd>Y</kbd> 快速聊天。原版 <kbd>T</kbd> 发的消息可能被其他玩家看见。按 <kbd>Esc</kbd> 收起面板，任务会继续。想取消当前任务就说「停止」，想让伙伴离开世界就点桌面上的「停止伙伴」。

<details>
<summary>能给伙伴换件衣服吗？下次见面它还记得我吗？</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/dark-skin.png">
    <img src="docs/assets/readme/light-skin.png" width="83%" alt="伙伴外观设置里预览默认皮肤">
  </picture>
</p>

在「设置 → 伙伴外观」导入 64 × 64 的 PNG 皮肤，选经典或纤细手臂预览。皮肤在本机给已绑定的离线伙伴显示。「伙伴人格」里还能调说话风格。

试试说「我每次出门都带一张床」。偏好跟着你和伙伴的名字走，地点与共同经历按存档区分。手动连接时，地点只记到这次连接结束。用「查看自动记忆」查看印象，用「关闭自动记忆」暂停使用。[记忆以明文保存在本机](docs/client/memory.md)，别把密码发进聊天。

</details>

## 在自己的世界里动工

房子建好以后，先别急着飞上天看全景。推门进去，走到窗边。你当初看中的那轮落日，还在窗框里吗？

<p align="center">
  <img src="showcase/architecture/images/01-3.jpg" width="49%" alt="从巴黎圣母院的中殿向前望">
  <img src="showcase/architecture/images/03-3.jpg" width="49%" alt="坐在海景别墅的客厅看日落">
  <br>
  <sub>游戏实拍 · 巴黎圣母院的中殿与马里布海景别墅的客厅</sub>
</p>

1. **先备份存档。** 请用自己的本机单人创造测试世界，房主需要建造和管理员权限。施工或回滚前点「停止伙伴」，切换页面不会结束任务。暂不支持远程服务器施工。
2. **挑块地。** 在工作台打开蓝图，等周围区块加载好，点「勘测选址 → 场地对比」。正门朝哪儿？地基得垫几层？哪些树会被清掉？不合适就换地方、转个方向，或缩小建筑再勘测。
3. **看清楚再动工。** 点「审核施工」，核对世界、维度、蓝图版本、坐标范围、移除内容和变更总数。勾选确认项，再点「授权施工」。改了设计或位置就要重新审核。
4. **进去走一圈。** 工作台分批放置方块，再逐格回读。批次之间可以暂停或取消，已经放好的方块会留下。

断线后，回到原存档，在「建筑档案」打开原施工记录。「回滚」要单独审核，只能恢复有记录且仍能安全核对的改动。草地生长、其他玩家和模组带来的变化可能保留。[施工与恢复指南](docs/architect/ACCEPTANCE.md)

## 模型与费用

[伙伴模型](#首次启动与模型选择)和建筑设计分开配置。离线设计可以导入和调整蓝图、复刻内置地标。想全程离线，请关闭「联网查资料」，开启后会获取公开图片，也可能把陌生地标名发给 Wikidata。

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

<p align="center">
  <a href="showcase/architecture/README.zh-CN.md#夜曲圣城"><img src="showcase/architecture/images/citadel-sunset.png" width="90%" alt="夜曲圣城七区蓝图的日落渲染，从正门台阶到中央尖塔完整入画"></a>
  <br>
  <sub>夜曲圣城 · 七区蓝图合并渲染。放大正中的玫瑰窗，数数看，是不是正好十二瓣？</sub>
</p>

## 常见问题

| 遇到的情况 | 先检查这里 |
| --- | --- |
| 首页找不到「创造建筑」 | 退出旧预览版，打开[双模式 v0.3.0](#下载)。能看蓝图却无法勘测？检查该实例是否[装好客户端 Mod 0.1.15](#配置-minecraft)。 |
| 按 G 能打开面板，伙伴却没出现 | 面板能打开只说明 Mod 已加载。确认世界已重新开放局域网、端口正确、账号获准加入，再看桌面是否显示「伙伴已加入世界」。 |
| 提示缺少游戏连接组件 | 安装包首次连接需要访问 npm。源码版请确认 `node -v` 为 22.x，在项目根目录用虚拟环境的 Python 重跑 `scripts/setup.py`。 |
| 勘测找不到位置 | 等待周围区块加载，移到开阔处，再调整朝向或缩小建筑。[选址指南](docs/architect/SITE_SELECTION.md) |

仍有问题？请在 [问题反馈页](https://github.com/Pawvelle/MineCompanion/issues) 附上系统、处理器架构、安装来源、复现步骤和脱敏后的提示。请勿上传账号信息、密钥、原始日志和存档。

## 从源码运行双模式应用

<details>
<summary>展开 Windows、macOS 和 Linux 环境配置及本地引擎安装步骤</summary>

使用 Conda 的话，请看[开发指南](docs/DEVELOPMENT.md)。

准备 [Git](https://git-scm.com/downloads/)、[Python 3.13](https://www.python.org/downloads/)（也支持 3.12）。连接游戏还需 [JDK 25](https://adoptium.net/temurin/releases/?version=25)，让 `JAVA_HOME` 指向它。生存陪伴另需 [Node.js 22.23.5 和 npm](https://nodejs.org/en/download/archive/v22.23.5)。按电脑架构选择对应版本，安装后重开终端。

在新目录中执行下方对应的一组命令。**只看桌面蓝图**时，装完 Python 依赖就能执行最后一行。此时生存页可能显示「启动环境不完整」，仍可切到「创造建筑」。完整构建会通过仓库自带的 Gradle Wrapper 下载依赖。构建后，别漏掉本节末尾的模组和引擎配置。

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

**用源码版进游戏？** 另将 [Fabric API 0.145.1+26.1](https://modrinth.com/mod/fabric-api/version/0.145.1%2B26.1) 放入实例的 `mods/` 目录。手动安装客户端模组时，先备份并移走旧文件，再复制 `client-mod/build/libs/` 里不带 `-sources` 的 JAR。每种模组只留一份。[手动安装说明](client-mod/README.md)

</details>

## 技术架构

<details>
<summary>看看两种模式的实现、参考项目和贡献方式</summary>

[PySide6 桌面](desktop/)负责预览与确认，[Python 核心](companion/)管理记忆、规划和任务调度。[Mineflayer 连接层](bridge/)驱动伙伴在游戏中行动。[建筑模块](companion/architect/)把构件编译成方块，由 [Fabric 客户端](client-mod/)在本机集成服务器上执行获批的变更。

[文档导航](docs/README.md) · [开发与测试](docs/DEVELOPMENT.md) · [智能体框架](docs/architect/AGENT_HARNESS.md) · [建筑开发工具](docs/architect/BUILDING_SDK.md) · [实机验证](docs/architect/END_TO_END_VALIDATION.md) · [贡献指南](CONTRIBUTING.md)

**致谢**

[Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) 为建筑设计、预览和审批流程提供了灵感。感谢[地标照片作者](docs/architect/LANDMARKS.md)与[建筑及几何工具项目](docs/architect/UPSTREAM_SOURCE_MAP.md)的贡献者。

项目使用 [Mineflayer](https://github.com/PrismarineJS/mineflayer)、[Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder)、[Fabric API](https://github.com/FabricMC/fabric-api)、[Qt for Python](https://doc.qt.io/qtforpython-6/) 和 [llama.cpp](https://github.com/ggml-org/llama.cpp)。Mindcraft、Mindcraft CE、Voyager 和 MineDojo 的移植与改写范围详见[源码对应关系](docs/REFERENCES.md)。[研究参考](docs/README.md#research) · [第三方声明](docs/THIRD_PARTY_NOTICES.md)

</details>

## 许可证

MineCompanion 采用 [MIT 许可证](LICENSE)，第三方组件保留各自的许可。Qt、PySide6 和 Shiboken 6.11.1 按 LGPLv3 分发。你可以替换为兼容的修改版共享库，并为调试这些修改而对应用进行逆向工程。[许可及对应源码](docs/DISTRIBUTION_LICENSES.md)

本项目为非官方项目，与 Mojang 和 Microsoft 无隶属关系，未获其赞助或背书。

<p align="center">
  <img src="docs/assets/readme/homeward.png" width="100%" alt="两位伙伴坐在湖边，看对岸的观测馆亮起灯">
  <br>
  <sub>「等等，咱俩是不是忘了砍树？」 · 项目插画，由人工智能辅助绘制。</sub>
</p>
