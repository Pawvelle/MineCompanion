# 开发与验证

安装和日常使用请看[中文首页](../README.zh-CN.md)。制作桌面安装包请看[构建和验收](DISTRIBUTION.md)。当前 [v0.2.0-preview.1](release-0.2.0-preview.1.md#简体中文) 为预览版。以下命令在仓库根目录执行，仅供源码开发。

源码支持 CPython 3.12 和 3.13。可用现有 Conda 环境或独立 venv。Bridge 需要 Node 22.23.5 及 npm，Mod 构建使用 JDK 25 和 Gradle Wrapper。请按架构安装工具，不要混用 x64 与 ARM64 的 Python 和 wheel。

```text
conda env create -f environment.yml
conda activate minecompanion
python scripts/setup.py
python -m pip install -r desktop/requirements.txt
python -m desktop.app
```

仅调试桌面时可以用 Mock 模式，省去 Node 和游戏。以下示例使用 POSIX shell。Windows PowerShell 将激活命令替换为 `.\.venv\Scripts\Activate.ps1`。

```text
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r desktop/requirements.txt
python -m desktop.app --mock
```

## 源码入口

- `python main.py --mode mock` 使用内存替身。运行 `python main.py --help` 查看 `--provider`、`--model`、`--llama-server`、`--base-url`、`--owner`、`--port`、`--client-port` 和 `--probe`。源码 CLI 和 setup 保留历史 `--edition full|lite` 参数。桌面客户端统一使用 `desktop` 配置，模型模式由用户选择。
- `python scripts/setup.py --runtime-only` 用开发机 curl 获取并校验引擎。`python scripts/download_model.py` 优先校验旧 `models/` 同名文件，否则下载 3.03 GB 到用户数据目录。`python scripts/setup.py --local` 依次准备 Bridge、引擎和模型。
- `python scripts/build_app.py` 与 `scripts/QuickLaunch.swift` 只用于本机开发快捷启动，依赖原工作树和工具链。独立构建使用 `python -m scripts.release`，随后用 `python -m scripts.license_archive` 归档声明和对应源码。
- 调试时可将 `MINECOMPANION_HOME` 指向独立的临时目录，使用绝对路径隔离配置、发现文件和默认模型下载。Java 客户端联调须使用相同目录。源码仍可识别仓库 `models/` 下的旧权重，默认记忆和微软登录缓存仍位于 `.local/`。测试假密钥请设置 `MINECOMPANION_NO_KEYRING=1`，不要在仓库、日志或测试里放真实凭据。

## 验证入口

完整回归需要 Node.js 22 和 JDK 25。首次运行 Gradle 需要下载依赖，缓存完备后可加 `--offline`。以下命令将配置和发现文件隔离到临时目录。Java 联调使用当前 Python 解释器。

```sh
python -m pip install -r requirements.txt -r desktop/requirements.txt
python scripts/setup.py
export MINECOMPANION_HOME="$(mktemp -d)"
export MINECOMPANION_NO_KEYRING=1
export MINECOMPANION_PYTHON="$(python -c 'import sys; print(sys.executable)')"
MC_TEST_BRIDGE=1 python -m pytest -q -ra --tb=short
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && ./gradlew --no-daemon build)
```

源码测试中，如果游戏数据版本回退到 `fallback`，或提示「缺少游戏连接组件」，
请确认 Node.js 22 可用，并检查 `bridge/node_modules` 下是否有 `minecraft-data` 和 `mineflayer`。
缺少这些包时，在仓库根目录运行 `python scripts/setup.py` 安装锁定版本，再重跑测试。

`python -m scripts.check_local_model` 需要本地权重和推理程序，游戏端使用 Mock Bridge。macOS 的 `python -m scripts.check_quick_launch` 使用真实本地进程和模拟游戏连接。运行 `python -m scripts.check_model_ui --download` 会通过 Qt 按钮实测暂停、恢复和取消。加 `--full` 会在独立临时目录下载完整模型、校验并立即测试推理，需先准备引擎。临时目录打印到控制台，供核对文件。这些命令运行源码，安装后的真实按钮测试请用[安装包验收入口](DISTRIBUTION.md#安装后测试选项)。

## 审查命令

```sh
python -m ruff check .
python -m ruff format --check companion/ tests/
MC_TEST_BRIDGE=1 python -m pytest --cov=companion --cov=main --cov-fail-under=60
for file in bridge/index.js bridge/perception.js bridge/actions/*.js; do node --check "$file" || exit 1; done
node --test --test-timeout=15000 tests/node/*.test.cjs
python scripts/code_stats.py
python scripts/check_paths.py lead --base origin/main --head HEAD
```

在 Windows PowerShell 中可用以下命令运行对应测试。无显示服务器时可设置 `QT_QPA_PLATFORM=offscreen` 验证 Qt 控件和退出逻辑。HTTP 替身测试不调用在线供应商。

```powershell
python -m pip install -r requirements.txt -r desktop/requirements.txt
python scripts/setup.py
$env:MINECOMPANION_HOME = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))).FullName
$env:MINECOMPANION_NO_KEYRING = "1"
$env:MINECOMPANION_PYTHON = (Get-Command python).Source
$env:MC_TEST_BRIDGE = "1"
python -m pytest -q -ra --tb=short
$tests = (Get-ChildItem tests/node/*.test.cjs).FullName
node --test --test-timeout=15000 @tests
Push-Location client-mod
try { .\gradlew.bat --no-daemon build } finally { Pop-Location }
```

采集、合成、烧炼、交付、进食和探索技能位于 `companion/skills/`（`collect.py`、`craft.py`、`smelt.py`、`give.py`、`eat.py`、`explore.py`），对应的 Mineflayer 底层动作位于 `bridge/actions/`（共享辅助位于 `bridge/actions/helpers.js`），并已在 `companion/skills/catalog.py` 与 `bridge/actions/index.js` 显式注册。独立 Node 动作测试位于 `tests/node/integration_*.test.cjs`，Python 技能与闭环测试位于 `tests/test_integration_skills.py`。

## 游戏联调

没有游戏客户端时可用 Mock 验证控制器和界面。真实游戏请使用独立实例、测试存档和合法账号，按[游戏验收清单](client/acceptance.md)记录实际覆盖范围。仅在可信网络中对局域网开放，确认服务器允许伙伴加入。需要认证时使用另一个已授权账号。世界发现、聊天界面打开和 WebSocket 连接分别验收，不能据此推断伙伴已加入游戏。见[候选版验证范围](DISTRIBUTION_REPORT.md)。
