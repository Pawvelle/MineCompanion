# 变更记录

## v0.3.0 · 2026-12-14 · 双模式完整版

[下载安装包](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0) · [发行说明](docs/release-0.3.0.md#简体中文)

- macOS Apple 芯片、Windows x64 和 Windows ARM64 采用同一套双模式桌面，支持中英文切换。
- 保留生存陪伴的跟随、采集、合成和记忆，新增创造建筑的离线设计、蓝图导入与三维预览。
- 配套 Fabric Mod 升至 0.1.15。可在本机单人世界勘测选址，审核变更后分批施工、回读并按记录回滚。
- 额外提供星潮观测馆蓝图。离线预览无需游戏、模型或账号。Codex 与兼容 API 按需单独配置。

## v0.2.0-preview.1 · 2026-12-13 · 预览版

安装程序版本为 `0.2.0`。[下载安装包](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1) · [发行说明](docs/release-0.2.0-preview.1.md#简体中文)。

- 统一桌面客户端，按系统与处理器打包。内置 Agent、Qt、Bridge、推理引擎、伙伴 Mod 和 Fabric API。
- 首次连接时从 npm 直接获取并校验三个连接组件。Windows 缺少运行库时由安装向导从微软获取。推理引擎使用同一上游提交构建，移除内嵌网页和额外的 TLS 组件。
- 新增默认模型按需下载、暂停续传、校验、导入和目录迁移。安装包不包含权重。
- 配置和记忆与安装目录分离。在线密钥按供应商和服务地址隔离，升级后请核对地址并重新输入。旧凭据保持原状。
- 支持检测或手选游戏实例，安装、更新及校验伙伴 Mod 与 Fabric API。更新前备份旧文件，回滚时保留其他程序刚刚修改的文件。
- 支持 macOS Apple Silicon 和 Windows x64、ARM64 的预览版，附组件清单及 SHA-256 校验文件。见[构建说明](docs/DISTRIBUTION.md)。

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
