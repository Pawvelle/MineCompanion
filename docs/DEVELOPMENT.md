# 开发与验证

Miniconda、Miniforge 或 Anaconda 都可以，团队新成员推荐 Miniconda。按系统架构安装，使用 Conda 环境 `minecompanion`，不要改锁定版本。macOS ARM64 与 Windows x64 使用通用安装命令。Windows ARM64 若 Miniforge 只启用 conda-forge，可根据 README 在当前终端补充 defaults，锁定依赖曾在求解或下载环节验证；Windows 两种架构都待实机运行。

```text
conda env create -f environment.yml
conda activate minecompanion
python scripts/setup.py --edition lite
```

桌面开发仅需 Python 3.12.16 和 requirements.txt。可在同名环境中安装核心 Python 依赖和可选 Qt 依赖，省去 Node 和游戏。

```text
conda create -n minecompanion python=3.12.16 pip
conda activate minecompanion
python -m pip install -r requirements.txt -r desktop/requirements.txt
python -m desktop.app --mock
```

## 审查命令

```text
python -m ruff check .
python -m ruff format --check companion/ tests/
MC_TEST_BRIDGE=1 python -m pytest --cov=companion --cov=main --cov-fail-under=60
node --check bridge/index.js bridge/perception.js bridge/actions/*.js
node --test tests/node/*.test.cjs
python scripts/code_stats.py
python scripts/check_paths.py lead --base develop --head HEAD
```

Windows CMD 可用 `node --test tests/node/actions.test.cjs tests/node/integration_collect.test.cjs` 等逐个传文件名，避免依赖 shell 对通配符的支持。跑真实 Node Bridge 的断线协议测试需先用 npm 安装依赖。macOS 可为 pytest 命令加 `MC_TEST_BRIDGE=1`，PowerShell 可运行 `$env:MC_TEST_BRIDGE = "1"`。无显示服务器时设置 `QT_QPA_PLATFORM=offscreen` 测桌面按钮和退出。API 测试用本地 HTTP 替身，真实本地模型冒烟用 `python -m scripts.check_local_model`。

Phase 4 全部 6 项新游戏技能位于 `companion/skills/`（`collect.py`、`craft.py`、`smelt.py`、`give.py`、`eat.py`、`explore.py`），对应的 Mineflayer 底层动作位于 `bridge/actions/`（共享辅助位于 `bridge/actions/helpers.js`），并已在 `companion/skills/catalog.py` 与 `bridge/actions/index.js` 显式注册。独立 Node 动作测试位于 `tests/node/integration_*.test.cjs`，Python 技能与闭环测试位于 `tests/test_integration_skills.py`。

无游戏客户端的成员可直接运行 Mock。真实联调已验证只运行 Python/Node 测试客户端即可访问负责人开放且允许该独立测试身份的 LAN。先确认可以在受控网络访问房主地址和端口，再由负责人提供连接与身份配置。需要认证的服务端仍须使用正常的授权账号。

Phase 2 暂无供成员自己启动的官方 Test Mode。后续可在经操作者接受 EULA 后，在受控网络配置官方 Java 26.1 服务端和固定世界。当前由负责人安排真实 Vanilla LAN 验收。
