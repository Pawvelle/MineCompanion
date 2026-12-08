# 团队开发

macOS 和 Windows 共用 [安装步骤](../README.md#安装与启动)。macOS 优先使用 ARM64 原生工具链和 Metal。Windows 默认使用官方 CPU 运行程序。Prism Launcher 可为 26.1 管理 Java 25。Windows 实机测试待完成。

| 成员 | 本轮之后的职责 |
|---|---|
| A | 架构、认知、模型、规划、调度和最终集成 |
| B | 生存、探索、采集、合成和战斗技能 |
| C | 协作、物品管理、生活、记忆、建造及测试 |

`main` 保存稳定版本。`develop` 是团队集成分支。从 `develop` 建立短期功能分支，提交后开 PR 合并回 `develop`。共享协议变更由项目负责人确认，同步实现和测试。验收后向 `main` 提交集成 PR。

```console
python main.py --mode mock
python -m pytest --cov=companion --cov=main --cov-fail-under=60
python -m ruff check .
python scripts/code_stats.py
python -m scripts.check_local_model
```

含真实 Node Bridge 的断线协议测试需要安装 Node 依赖。macOS 运行 `MC_TEST_BRIDGE=1 python -m pytest`，PowerShell 先运行 `$env:MC_TEST_BRIDGE = "1"` 再运行 pytest。在线 API 测试走本机 HTTP 替身。模型冒烟使用真实 GGUF 和模拟游戏。覆盖率 JSON 可用 `--cov-report=json:.local/coverage.json` 生成。

扩展技能时，在 `companion/skills/` 创建模块，定义 `StrictModel` 参数和异步执行函数，在已有的技能组装处注册。操作型技能使用 `TaskScheduler`，新底层操作按 [Bridge 协议](../contracts/bridge-api.md) 扩展。给新技能增加正常、失败、权限和取消测试。先跑 Mock，再用真实世界复验聊天、执行、反馈和停止。

后续优先建设 Test Mode。使用 Mojang 官方服务端构建独立测试世界，按官方要求由操作者接受 EULA，保留正常认证。由具备授权的独立测试账号或团队确认的测试策略验证机器人客户端。测试用例走固定种子和已知地形，记录登录、聊天、路径、停止及重连证据。该环境用于重复行为测试，最终客户端验收仍用 Vanilla LAN。
