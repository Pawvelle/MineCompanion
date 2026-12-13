# MineCompanion 课程文档索引

本目录存放课程报告与答辩材料。正文依据仓库 `docs/course-report` 分支当前源码、合同和既有验证记录整理，不改正式 README、公共接口或核心实现。

分析基线：

- 仓库：`https://github.com/Pawvelle/MineCompanion`
- 分支：`docs/course-report`，整理时与 `main` 同为 `7793e3f`
- 发行标识：`pyproject.toml` 中 `0.2.0` + `preview.1`，即 **v0.2.0-preview.1**
- 目标游戏：Minecraft Java Edition 26.1

## 文档清单

| 文件 | 用途 |
| --- | --- |
| [01-background.md](01-background.md) | 项目背景、设计目标、核心功能与技术选型 |
| [02-architecture.md](02-architecture.md) | 系统架构、模块划分、数据流与调用关系 |
| [03-agent.md](03-agent.md) | Agent 原理，以及本项目的规划、工具、调度、记忆、感知、验证与异常处理 |
| [04-small-model.md](04-small-model.md) | 面向小参数量本地模型的工程优化 |
| [05-python.md](05-python.md) | Python 在项目中的具体应用与课程知识对应 |
| [06-diagrams.md](06-diagrams.md) | 架构图、Agent 工作流图、模块关系图 |
| [07-course-report.md](07-course-report.md) | 可提交的课程报告正文 |
| [08-defense.md](08-defense.md) | 答辩讲述提纲与常见问题 |

## 证据分级

课程材料必须区分三类状态，禁止把设计意图写成已完成的实测：

| 标记 | 含义 | 本目录的判定方式 |
| --- | --- | --- |
| **已实现** | 当前源码中存在对应模块、接口或流程 | 以 `companion/`、`bridge/`、`desktop/`、`client-mod/`、`contracts/` 为准 |
| **仓库已记录验证** | 既有验收文档写明了当时的环境、命令和结果 | 引用 `docs/VALIDATION.md`、`docs/agent-v3/`、发行说明，并标明那是当时记录 |
| **尚未在当前预览版验证** | 代码或历史阶段有能力，但 v0.2.0-preview.1 的公开说明明确未完成现场验证 | 以 README 与 `docs/release-0.2.0-preview.1.md` 的预览限制为准 |
| **计划或研究参考** | 路线图、开源调研、未纳入当前运行时的能力 | 以 `docs/ROADMAP.md`、`docs/OPEN_SOURCE_PLAN.md`、研究笔记为准 |

本次整理没有重新跑完整回归，也没有进入真实 Minecraft 世界，因此不新增任何测试通过率、覆盖率或实机结论。历史数字只在原文中转述，并注明出处。

## 阅读顺序建议

1. 先看课程报告 `07-course-report.md`。
2. 需要展开某一主题时，再读对应专题。
3. 答辩前结合 `06-diagrams.md` 与 `08-defense.md`。
4. 与公开产品说明冲突时，以源码和合同为准；产品怎么安装、怎么玩，仍以正式 README 为准。
