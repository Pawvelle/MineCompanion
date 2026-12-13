# 变更记录

## v0.1.0 · 2026-12-13

首个公开源码版本。Python、Bridge 与 macOS 应用使用 0.1.0。Fabric Mod 独立维护为 0.1.14，继续使用本机 API v1。下方 Phase 和其他文档的 v2、v3、3.0.1 均为内部研发记录。

- 整合资源依赖规划、世界观测、动作调度、执行验证与中断恢复。
- 支持本地推理、多供应商接入、人格、自动记忆和按存档区分的共同经历。
- 提供 macOS 应用生成脚本、世界发现、启动停止和指定 Prism 实例的安全更新。
- 提供 G / Y 对话、真实库存与任务面板、统一品牌及可在本机换装的 Classic / Slim 伙伴。
- 收窄句末人称代词触发的印象分类，减少请求动作时的额外判断。见[发布验证与限制](docs/release-0.1.0.md)。

## Phase 2（内部阶段）

- CLI 与桌面共用异步 Application Controller，新增可独立运行的 PySide6 Mock 客户端。
- Bridge 使用显式动作 allowlist，新增有限时导航、到达位置回传和轻量感知。
- Agent 可以按实际结果继续执行有限步骤，并接收有界库存观察。
- 新增团队开发约束、公共合同、开源复用计划和本地变更路径检查。

## Foundation（内部原型）

- Full/Lite 共用 Agent、技能、模型 Provider、调度器与 Bridge。
- Minecraft Java 26.1 在 macOS 完成真实 LAN 验收，包含中文聊天、跟随、停止和重连。
