# Contributing · 参与开发

Start with the [setup guide](README.md#quick-start), [development tests](docs/DEVELOPMENT.md)
and [contracts](contracts/). Read [AGENTS.md](AGENTS.md) and the rules in the directories
you plan to edit. Agree on scope with the maintainer before changing shared interfaces,
dependencies, Bridge internals, CI or releases.

先看[中文安装指南](README.zh-CN.md#快速开始)、[开发测试](docs/DEVELOPMENT.md)和[接口约定](contracts/)。
遵循根目录与目标目录的 AGENTS.md。共享接口、依赖、Bridge 核心、CI 和发布变更须先取得负责人许可。

## Start from main · 从主分支开始

Use a clean checkout. Replace `feature/my-change` with your own branch name.
先确认工作区干净，将示例分支名替换成自己的名称。

```sh
git status --short
git fetch origin
git switch -c feature/my-change origin/main
```

| Area · 模块 | Scope · 分工 |
| --- | --- |
| Desktop · 桌面 | Assigned UI and resources under `desktop/`, plus `tests/test_frontend*.py` |
| Integration · 游戏集成 | Assigned `bridge/actions/` and `companion/skills/` modules, matching `tests/test_integration*.py` or `tests/node/integration_*.test.cjs` |
| Core · 核心 | Maintainer review for Controller, Agent, scheduler, Bridge core, registries, protocols, dependencies and releases |

## Review · 提交前检查

Run the [relevant suites](docs/DEVELOPMENT.md) before committing. Check staged files with
`git diff --cached`. After committing, review the entire branch. The example checks
desktop paths. Game integration contributors should substitute `integration`.

提交前运行对应测试并检查暂存区。提交后检查与主分支的完整差异。示例检查桌面路径，
游戏集成改用 `integration`。脚本会检查删除和重命名前后的路径，具体授权范围由 PR 审查确认。

```sh
git fetch origin
git diff --check origin/main...HEAD
git diff origin/main...HEAD
python scripts/check_paths.py frontend --base origin/main --head HEAD
```

- Open a pull request from your branch to `main`. Include reproduction steps, test commands,
  results and gaps. Label mocks, local model runs and live game checks separately.
- For new dependencies, include version, license, platforms and the Minecraft 26.1 test plan.
  Update contracts and tests with approved interface changes.
- Keep keys, tokens, player data, saves, logs, internal briefs and model files local.
  Leave merging to the maintainer. Never force-push.

仅推送自己的功能分支，向 `main` 提交 PR 并由负责人合并。说明复现步骤、测试命令、结果和
待验证项，区分模拟、真实模型和实际游戏。新增依赖注明版本、许可证、平台及 26.1 验证计划。
接口变更同步更新契约和回归测试。凭据、玩家数据、存档、日志、内部任务书和模型文件留在本地。
禁止强制推送。
