<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/mark-on-dark.svg">
  <img alt="MineCompanion" src="brand/mark-on-light.svg" width="72" height="72">
</picture>

# MineCompanion · v0.1.0

一位能和你聊天、一起探索、采集和合成的 Minecraft Java 版伙伴。她以独立角色加入你允许连接的世界，在游戏内接收指令，也会记下你常用的材料和一起经历的事。默认使用本机模型。

**首个公开源码版本**　Minecraft 26.1 · Fabric 客户端 0.1.14 · 本机 API v1 · [更新记录](CHANGELOG.md)

![MineCompanion 启动器与伙伴形象](docs/client/refresh/identity.png)

## 已经安装

1. 进入装有 Mod 的单人世界。按 **Esc → 对局域网开放** 并确认。仅在可信网络开放，无需开启作弊。每次重进世界需重新确认。
2. 双击工程目录里的 **MineCompanion.app**。在 macOS 上首次从「文稿」目录运行时，系统可能询问文件访问权限。确认首页显示正确玩家和模型后点 **启动伙伴**。
3. 等到「伙伴已加入世界」，回游戏关掉其他菜单。按 **G** 打开面板，按 **Y** 快速发送消息。试试「看看你背包里有什么」「陪我走走」。
4. **Esc** 关闭面板，任务继续。面板的停止操作只中止任务。启动器的 **停止伙伴** 会断开连接并关闭本次启动的服务。

自动发现仅面向本机单人集成服务器。多个活跃世界或远程服务器请在「设置 → 游戏连接」手动指定。启动器默认使用离线伙伴，仅适合明确接受这种身份的环境。需要认证时请在允许机器人加入的服务器上用独立的已授权账号，首次 Microsoft 设备登录走 CLI。

[客户端操作与截图](docs/client/client-refresh.md) · [自动记忆与隐私](docs/client/memory.md) · [验收清单](docs/client/acceptance.md)

## 首次从源码安装

仓库提供源码、资源清单和构建脚本。应用使用本机 Python、Node.js 和工程文件。保留工程目录，模型权重、推理程序、可安装 Mod 与 macOS 应用由下列步骤准备。

### 1. 准备环境

优先使用本机已有的 Conda。首次安装可选 Miniconda、Miniforge 或 Anaconda，使用锁定的 Python 3.12.16 和 Node.js 22.23.5。macOS 如未初始化 Conda，可在能运行 Conda 的终端执行 `conda init zsh` 后重开终端。构建应用还需 Xcode 命令行工具，构建 Mod 需 JDK 25。

```sh
git clone https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
conda env create -f environment.yml
conda activate minecompanion
python -m pip install -r desktop/requirements.txt
python scripts/setup.py --edition full
```

已有同名环境可跳过创建，缺少核心依赖时用 `conda env update -f environment.yml`。Full 安装 Bridge 并按清单准备 llama.cpp 和 Qwen3.5-4B Q4_K_M。首次下载需要网络和至少 4 GB 可用空间，另留游戏及构建空间。仅用在线模型或已有本地资源时，将最后一条改为 `python scripts/setup.py --edition lite`。Full 和 Lite 共用 Agent。

### 2. 安装游戏内客户端

```sh
# macOS，其他平台请将 JAVA_HOME 指向 JDK 25
export JAVA_HOME="$(/usr/libexec/java_home -v 25)"
(cd client-mod && ./gradlew --no-daemon build)
```

在启动器中选 Minecraft Java 26.1、Fabric Loader 0.20.1。完全退出游戏，将匹配的 [Fabric API](https://modrinth.com/mod/fabric-api)（验证版本 `0.145.1+26.1`）和 [构建生成的 Mod](client-mod/README.md) 放入该实例的 `minecraft/mods/`。只保留一份 MineCompanion 客户端。

- 可安装文件为 `client-mod/build/libs/minecompanion-client-0.1.14.jar`，不要安装 `-sources.jar`。
- 旧版用户若使用指定 Prism 实例 `MineCompanion-Fabric-26.1`，可退出游戏后通过「设置 → 客户端 Mod → 备份并更新」升级。按包内版本和摘要识别，文件名可能保留旧版本号。

### 3. 生成启动器

```sh
python scripts/build_app.py
```

完成后双击根目录的 `MineCompanion.app`。可将它固定到 Dock。迁移目录或更换解释器后重新生成。自定义运行环境可传 `--python` 和 `--node`。也可直接运行 `python -m desktop.app`。

### 模型与账号

- **本地**　在「设置 → 模型」选择 GGUF 及 llama-server 后保存。默认 [模型](models/manifest.json) 约 3 GB，[运行时](runtime/manifest.json) 由清单锁定。启动期间检查就绪，不需要重复加载测试。单独下载模型可运行 `python scripts/download_model.py`。
- **在线**　支持 OpenAI、Anthropic、Gemini、DeepSeek 和 OpenAI 兼容接口。设置模型 ID、密钥及必要的 Base URL。密钥优先保存在 macOS 钥匙串。在线请求可能收费，并可能携带相关对话和记忆。勿将密钥写入仓库。
- **CLI**　示例中的玩家名、端口需按实际情况替换。默认账号认证为 Microsoft。仅在接受离线测试身份的受控环境加 `--auth offline`。

```sh
python main.py --edition full --provider local --host 127.0.0.1 --port 51234 \
  --owner Steve --client-port 0 --no-native-chat
```

在线 CLI 可复制 `.env.example` 为 `.env` 并在本机填写 `MINECOMPANION_API_KEY`，将模型参数换为 `--edition lite --provider openai_compatible --model MODEL_ID --base-url https://api.example.com/v1`。保留实际游戏参数。未安装 Mod 时可省略 `--client-port 0 --no-native-chat`，改用原版聊天，注意其他玩家可能看到消息。

## 记忆与外观

普通聊天中说「我每次出门都带床」，下次问「我有什么游戏习惯」。用「查看自动记忆」「关闭自动记忆」「清空自动记忆」管理印象。偏好和习惯关联玩家与伙伴名，共同经历、地点和笔记按可识别的存档隔离。手动连接或缺少存档摘要时，世界相关资料只保留到本次会话结束。

记忆以本机明文保存在 `.local/`。迁移前请备份此目录和 `~/.minecompanion/` 中的用户设置，勿分享活动凭证或日志。设置中的「伙伴外观」支持 64×64 Classic / Slim PNG 和恢复默认皮肤。换皮只在匹配本机会话的 Mod 内渲染，其他玩家不会收到你的皮肤。

## 工程结构

| 模块 | 主要职责 |
|---|---|
| [companion](companion/) | Python Controller、对话与上下文、世界状态、资源依赖求解、工具调度、执行验证及记忆 |
| [bridge](bridge/) | Node.js 与 Mineflayer 的游戏连接、观测和动作适配 |
| [desktop](desktop/) | PySide6 首页、模型设置、世界发现、生命周期与 Mod 更新 |
| [client-mod](client-mod/) | Fabric 聊天、快捷键、背包、协作、世界状态与本机皮肤 |
| [brand](brand/) | 图标、矢量角色和默认皮肤 |
| [contracts](contracts/) · [tests](tests/) · [scripts](scripts/) | 共享接口、回归测试、构建与评测工具 |

[架构](docs/ARCHITECTURE.md) · [开发与测试](docs/DEVELOPMENT.md) · [贡献指南](CONTRIBUTING.md) · [研究与基准](docs/agent-v3/runtime-validation.md) · [版本验收](docs/release-0.1.0.md)

## 已知限制

本版重点验证 Apple Silicon macOS 和 26.1。复杂地形、材料定位、长任务恢复及小模型的自由回答仍可能出错。自动记忆可能漏记或误判。真实玩家 LAN 长时间游玩、Microsoft 登录、Windows 实机和付费模型仍待验收。旧文档中的 v2、v3、3.0.1 是内部研发阶段。

MineCompanion 以 [MIT](LICENSE) 发布。[第三方组件与研究来源](docs/REFERENCES.md) 各有独立授权。项目与 Mojang、Microsoft 无隶属关系，未分发 Minecraft 游戏客户端。
