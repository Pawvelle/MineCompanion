# 开发与验证

安装和日常使用请看[中文首页](../README.zh-CN.md)。制作桌面安装包请看[构建和验收](DISTRIBUTION.md)。以下命令在仓库根目录执行，仅供源码开发。

源码支持 CPython 3.12 和 3.13。可用现有 Conda 环境或独立 venv。Bridge 需要 Node 22.23.5 及 npm，Mod 构建使用 JDK 25 和 Gradle Wrapper。请按架构安装工具，不要混用 x64 与 ARM64 的 Python 和 wheel。

```text
conda env create -f environment.yml
conda activate minecompanion
python scripts/setup.py
python -m pip install -r desktop/requirements.txt
python -m desktop.app
```

仅调试桌面时可以用 Mock 模式，省去 Node 和游戏。Windows 使用 PowerShell 时以 `.venv\Scripts\Activate.ps1` 激活虚拟环境。

```text
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r desktop/requirements.txt
python -m desktop.app --mock
```

## 源码入口

- `python main.py --mode mock` 使用内存替身。运行 `python main.py --help` 查看 `--provider`、`--model`、`--llama-server`、`--base-url`、`--owner`、`--port`、`--client-port` 和 `--probe`。历史 `--edition full|lite` 只在源码 CLI 和 setup 兼容旧配置。
- `python scripts/setup.py --runtime-only` 用开发机 curl 获取并校验引擎。`python scripts/download_model.py` 优先校验旧 `models/` 同名文件，否则下载 3.03 GB 到用户数据目录。`python scripts/setup.py --local` 依次准备 Bridge、引擎和模型。
- `python scripts/build_app.py` 与 `scripts/QuickLaunch.swift` 只用于本机开发快捷启动，依赖原工作树和工具链。对外构建入口是 `python -m scripts.release`。
- 调试可以将 `MINECOMPANION_HOME` 指向仓库外的临时目录，隔离配置、发现文件和模型。Java 客户端联调须使用相同目录。源码 Agent 的默认记忆仍位于 `.local/`。测试假密钥请设置 `MINECOMPANION_NO_KEYRING=1`，不要在仓库、日志或测试里放真实凭据。

## 验证入口

完整回归先安装桌面与 Bridge 依赖，设置 JDK 25。首次构建 Gradle 需要下载依赖，缓存完备后可加 `--offline`。Java 联调可用 `MINECOMPANION_PYTHON` 指向当前环境。

```sh
python -m pip install -r desktop/requirements.txt
MC_TEST_BRIDGE=1 python -m pytest -q -ra --tb=short
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && ./gradlew --no-daemon build)
```

`python -m scripts.check_local_model` 需要本地权重和推理程序，游戏端使用 Mock Bridge。macOS 的 `python -m scripts.check_quick_launch` 使用真实本地进程和模拟游戏连接。运行 `python -m scripts.check_model_ui --download` 会通过 Qt 按钮实测暂停、恢复和取消。加 `--full` 会在独立临时目录下载完整模型、校验并立即测试推理，需先准备引擎。目录会打印到控制台，供验收后核对文件。

## 审查命令

```text
python -m ruff check .
python -m ruff format --check companion/ tests/
MC_TEST_BRIDGE=1 python -m pytest --cov=companion --cov=main --cov-fail-under=60
for file in bridge/index.js bridge/perception.js bridge/actions/*.js; do node --check "$file" || exit 1; done
node --test tests/node/*.test.cjs
python scripts/code_stats.py
python scripts/check_paths.py lead --base origin/main --head HEAD
```

Windows CMD 可用 `node --test tests/node/actions.test.cjs tests/node/integration_collect.test.cjs` 等逐个传文件名，避免依赖 shell 对通配符的支持。跑真实 Node Bridge 的断线协议测试需先用 npm 安装依赖。macOS 可为 pytest 命令加 `MC_TEST_BRIDGE=1`，PowerShell 可运行 `$env:MC_TEST_BRIDGE = "1"`。无显示服务器时设置 `QT_QPA_PLATFORM=offscreen` 测桌面按钮和退出。API 测试用本地 HTTP 替身，真实本地模型冒烟用 `python -m scripts.check_local_model`。

采集、合成、烧炼、交付、进食和探索技能位于 `companion/skills/`（`collect.py`、`craft.py`、`smelt.py`、`give.py`、`eat.py`、`explore.py`），对应的 Mineflayer 底层动作位于 `bridge/actions/`（共享辅助位于 `bridge/actions/helpers.js`），并已在 `companion/skills/catalog.py` 与 `bridge/actions/index.js` 显式注册。独立 Node 动作测试位于 `tests/node/integration_*.test.cjs`，Python 技能与闭环测试位于 `tests/test_integration_skills.py`。

无游戏客户端的成员可直接运行 Mock。真实联调已验证只运行 Python/Node 测试客户端即可访问负责人开放且允许该独立测试身份的 LAN。先确认可以在受控网络访问房主地址和端口，再由负责人提供连接与身份配置。需要认证的服务端仍须使用正常的授权账号。

真实游戏验证请使用独立存档，按[真人验收清单](client/acceptance.md)记录测试环境和未覆盖的步骤。
