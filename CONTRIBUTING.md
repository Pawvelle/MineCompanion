# 参与开发

1. 使用负责人确认的 develop 提交建立功能分支。先读根目录和子目录 AGENTS.md、相关接口及任务范围。
2. 保持提交可审查。先运行对应测试，再检查暂存区、`git diff develop...HEAD` 与路径检查。
3. 仅推送自己的功能分支，开向 develop 的 PR。写明复现命令、覆盖的场景和待验证项。由负责人审查及合并。

| 模块 | 路径范围 |
|---|---|
| 桌面 | 获准的 `desktop/` 界面和资源、`tests/test_frontend*.py` |
| 游戏集成 | 分配的 `bridge/actions/`、`companion/skills/` 模块及对应的 `tests/test_integration*.py` 或 `tests/node/integration_*.test.cjs` 测试 |
| 核心 | Controller、Agent、调度器、Bridge 核心、显式注册表、共享协议、依赖及发布 |

新增依赖先提供固定版本、许可证、平台检查和 Minecraft 26.1 的实际验证计划。共享接口需负责人明确许可并同步合同和回归测试。不要把课程交接材料或任何凭据、记录、存档加入提交。

执行 `python scripts/check_paths.py frontend --base develop --head HEAD` 或将角色改为 `integration`。脚本按合并基点检查完整提交差异，包括删除及重命名前后路径。它是审查提示，细到单个任务的文件边界仍由 PR 审查确认。

Codex 读取 AGENTS.md。使用 Cursor 或其他工具时，在任务开头明确让工具读相同文件和接口文档，检查工具是否实际读到了内容。共享规则以仓库文件为准。
