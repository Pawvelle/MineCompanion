<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/mark-on-dark.svg">
  <img alt="MineCompanion" src="brand/mark-on-light.svg" width="68" height="68">
</picture>

# MineCompanion v3 开发分支

MineCompanion 是 Minecraft Java Edition 的中文陪玩智能体。它用独立角色加入玩家开放的 LAN 世界，可通过 Fabric 面板或原版聊天交流、跟随、采集、合成与探索。Python 负责决策与技能，Node.js 负责 Mineflayer 适配。

| 版本 | 本地资源 | 启动行为 |
|---|---|---|
| Full | 发布目标含 llama.cpp 和 Qwen3.5-4B Q4_K_M。源码环境执行 `scripts/setup.py --edition full` 下载资源。 | 默认本地，可显式选 API |
| Lite | 源码环境执行 `scripts/setup.py --edition lite` 安装 Bridge，可追加 `--local` 下载资源。 | 可显式选 API，或使用已准备的本地资源 |

两版使用同一套 Python、Bridge、技能和测试。仓库只提供源码与资源清单。

## 启动器与游戏内面板

macOS 开发版已有运行环境时，直接双击工程内的 `MineCompanion.app`。参见[客户端界面、更新与验证说明](docs/client/client-refresh.md)和[品牌资源](brand/README.md)。

1. 在装有 [Fabric 客户端](client-mod/README.md) 的 Minecraft 26.1 单人世界按 Esc，选择「对局域网开放」并确认。是否分享世界由你决定。
2. 打开 MineCompanion。启动器会自动读取已开放的端口和玩家名。首次找不到本地模型或运行程序时，打开「设置 → 模型」选择文件并保存。
3. 点击「启动伙伴」。看到「伙伴已加入世界」后回到游戏，按 G 打开面板，按 Y 快速输入。关闭面板保留任务，「停止伙伴」结束受管会话。

本地启动时会检查推理服务，不需要先测试连接。在线测试和使用在线模型可能产生费用。密钥存放在 macOS 钥匙串，无法存储时仅在本次运行中生效。多个世界或其他服务器可在「设置 → 游戏连接」手动指定。开发者可继续使用以下入口。

```sh
python -m pip install -r requirements.txt -r desktop/requirements.txt
python -m desktop.app
```

CLI 配合 Fabric 时可追加 `--client-port 0 --no-native-chat`。后者关闭伙伴的原版聊天收发，玩家仍可使用 T。客户端自动查找 `~/.minecompanion/active-client.json`。

当前验证范围与限制见[独立审计](docs/agent-v3/independent-audit.md)。下文早期 LAN 记录属于历史版本。

## Agent Core 与协议

游戏内客户端可以直接对接[本地 API v1](contracts/client-api-v1.md)。生产入口加入
`--client-port 0 --no-native-chat` 后会打印本地连接凭据文件的路径。首次安装或更新后从
`requirements.txt` 安装锁定的依赖。了解迁移设计和实测范围见
[源码与架构审查](docs/agent-v2/architecture.md)及[Phase 4 对照和真实验收](docs/agent-v2/benchmark.md)。

## 安装与启动

Miniconda、Miniforge 和 Anaconda 都可以。按系统架构安装，不要改锁定的 Python 3.12.16 和 Node.js 22.23.5。当前开发机使用 Miniforge，安装在 `~/.local/share/minecompanion-miniforge`，可以先运行 `source ~/.local/share/minecompanion-miniforge/etc/profile.d/conda.sh`。Windows 在对应发行版的 Prompt 中运行同样的命令。安装官方 Minecraft 启动器或 Prism Launcher，并为 Vanilla 26.1 配置 Java 25。

```text
conda env create -f environment.yml
conda activate minecompanion
python scripts/setup.py --edition full
python main.py --edition full
```

已有环境可运行 `conda env update -f environment.yml`。Windows CPU 推理提供 x64 和 ARM64 官方包，若使用其他官方构建，可通过 `--llama-server 路径` 指定程序。首次安装需要网络和至少 4 GB 可用空间。

Windows ARM64 的已验证依赖求解使用 `defaults` 提供 Python。若 Miniforge 当前仅启用 conda-forge，请在创建环境前于 Miniforge Prompt 运行 `set CONDA_CHANNELS=conda-forge,defaults`，或在已经启用 Conda 的 PowerShell 运行 `$env:CONDA_CHANNELS = "conda-forge,defaults"`。

## 接入 LAN

1. 用独立的 Minecraft Java 账号启动 Vanilla 26.1 测试世界，在暂停菜单选择「对局域网开放」，记下聊天栏显示的端口。
2. 本机连接使用 `127.0.0.1`。另一台机器用房主的局域网 IP。输入授权玩家的游戏用户名。默认用 Microsoft 设备登录，首次连接按终端提示为**独立机器人账号**登录。可以用 `--bot-username` 指定机器人账号标识。
3. 在游戏里尝试「你好，你是谁？」「过来陪我走走」「你现在在哪里？」「先别跟了，在这里等我」「继续跟着我」。紧急停止可用 `!stop`。只有 `--owner` 指定的玩家能启动或停止动作。

非交互启动示例为 `python main.py --host 127.0.0.1 --port 51234 --owner Steve`，其中端口为示例值。只测连接可用 `python main.py --probe --port 51234`。普通使用依赖玩家开放的世界。显式 `--auth offline` 仅用于已按自身规则允许离线测试身份的受控环境。

| 客户端版本 | Java | 本轮兼容性证据 |
|---|---|---|
| 26.1 正式版 | 25 | macOS 原版 LAN 实测通过，协议 775，使用世界接受的独立 LAN 测试身份。 |
| auto | 按实际客户端选择 | 实验性连接参数，实际版本需单独验收。 |
| 1.21.6 | 21 | 备选版本，待测试。 |

26.1 已验证登录、中文聊天、位置查询、持续跟随、停止、恢复、基础跳跃和重连。Microsoft 设备登录及 Windows 运行仍待验证。更多测试记录见 [验收记录](docs/VALIDATION.md)。

## 模型配置

本地模式使用清单锁定的 GGUF 和 llama.cpp。模型文件可用 `python scripts/download_model.py` 单独下载，重跑会续传或重新校验。默认 context 4096、temperature 0.3、max tokens 512，关闭思考输出。想显式切回本地可用 `--provider local`。

Lite 在线模式先运行 `python scripts/setup.py --edition lite`。创建 `play.local.yaml`，将以下两个值替换为实际 OpenAI-compatible 地址和模型名。

```yaml
model:
  base_url: https://api.example.com/v1
  model: your-model-name
```

复制 `.env.example` 为 `.env` 并填入 `MINECOMPANION_API_KEY`，然后运行 `python main.py --edition lite --provider api --config play.local.yaml`。提供额外 CLI 游戏配置可跳过交互输入。在线失败会报告错误，切换模式由操作者指定。

## 团队开发

运行 `python main.py --mode mock` 打开确定性演示。新增技能时定义严格参数模型、异步执行函数和权限，在本轮组装函数中注册。详细示例见 [技能协议](contracts/skill-protocol.md)，开发流程见 [开发文档](docs/DEVELOPMENT.md)。

连接超时时核对房主世界是否仍开放、端口是否更新、双方版本和独立账号是否正确。若缺少本地模型，重新运行安装脚本。长时间跟随最多持续 30 分钟，目标离开可见范围时会结束。复杂任务仍受地形、观测范围与模型表现影响。

## 工程结构

MineCompanion 是独立的跨平台陪玩客户端。CLI 与 PySide6 启动器共享 Application Controller。Python 负责观测、对话、受限步骤、权限和调度，Node.js 负责 Mineflayer 及游戏动作。

| 目录 | 职责 |
|---|---|
| `companion/` | Agent、Controller、模型、调度及 Python 技能 |
| `bridge/actions/` | Mineflayer 动作，包括移动、采集、生产、交付和探索 |
| `client-mod/` | Fabric 游戏内面板与协议客户端 |
| `desktop/` | PySide6 窗口及 Mock 开发入口 |
| `contracts/` 和 `tests/` | 共享合同及回归测试 |

独立运行桌面 Mock。无需游戏、模型、API Key 或 Node Bridge。

```text
python -m pip install -r requirements.txt -r desktop/requirements.txt
python -m desktop.app --mock
```

参见 [架构](docs/ARCHITECTURE.md)、[开发与验证](docs/DEVELOPMENT.md) 和 [贡献指南](CONTRIBUTING.md)。Phase 2 已在 26.1 LAN 上验证导航、库存、附近实体、多步执行与真实桌面 Controller。Windows x64 和 ARM64 的 Qt 依赖已下载验证，实机运行、真实资源命中和真实在线 API 待完成。
