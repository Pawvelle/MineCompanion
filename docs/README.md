# MineCompanion documentation · 文档

[English setup and play guide](../README.md) · [中文安装与使用指南](../README.zh-CN.md) · [Changelog](../CHANGELOG.md)

Most detailed engineering notes are in Chinese. Start with the two guides above for current
commands and versions. Historical reports describe the checkout and environment used at the time.

安装、配置与日常操作以首页为准。早期报告中的分支名、版本和测试结论只对应当时的工程。

## Play

| Guide · 指南 | Contents · 内容 |
| --- | --- |
| [Desktop](client/client-refresh.md) | 启动、界面设置、Mod 更新、伙伴外观与故障提示 |
| [Fabric client](../client-mod/README.md) | 版本、构建、安装、按键与本机通信 |
| [Memory and privacy](client/memory.md) | 自动印象、地点、手动笔记、存档隔离与删除范围 |
| [Playtest checklist](client/acceptance.md) | 真人游戏验收步骤与判断标准 |

## Creative Architect · 创造建筑

| Guide · 指南 | Contents · 内容 |
| --- | --- |
| [Desktop walkthrough](architect/ACCEPTANCE.md) · [Gallery](architect/SHOWCASE.md) | 离线预览、双模式切换、建造流程与已验证作品 |
| [Codex](architect/CODEX_INTEGRATION.md) · [DeepSeek](architect/DEEPSEEK.md) | 独立配置、账号授权和费用控制 |
| [Terrain](architect/TERRAIN.md) · [Site selection](architect/SITE_SELECTION.md) | 勘测、地基、局部地形调整与回滚边界 |
| [Harness](architect/AGENT_HARNESS.md) · [SDK](architect/BUILDING_SDK.md) · [Backend protocol](architect/BACKEND_PROTOCOL.md) | 任务恢复、受限建模与工具调用 |
| [Reusing existing designs](architect/SHOWCASE_HANDOFF.md) · [Blueprint studies](architect/high-fidelity/README.md) | 素材目录、导入导出、逐格验证与还原度评估 |
| [Integration tests](architect/END_TO_END_VALIDATION.md) · [Security](architect/CODEX_SECURITY.md) · [Sources](architect/UPSTREAM_SOURCE_MAP.md) | 历史实机证据、使用限制与第三方来源 |

## Screenshots

The [dual-mode desktop captures](assets/app/) show the macOS development build in both
languages and themes, using an empty local profile and the existing observatory NBT.
The [homepage photo album](../showcase/architecture/README.md) shows the four completed
builds. Its sunset view of Nocturne Citadel is a blueprint render. The [older cathedral
study](architect/SHOWCASE.md) shows a different build. The [homepage frames](assets/readme/)
use in-game photographs and the English desktop interface in both editions. The three
observatory views are local captures of the same NBT. The closing scene is an ImageGen
illustration.
The Companion images below show the Fabric 0.1.14 interface in Minecraft
Java 26.1. Captures used an automated local session in a separate survival world, an Alex
test player and a Mineflayer companion wearing the bundled Slim skin. The world was open
on loopback only. The profile, save and memory were isolated. The inventory was empty.

The chat shows a landmark recorded and recalled at the same coordinates. The inventory
view also shows a habit stated in an earlier session. These are application features,
not a benchmark of the model or a human multiplayer playtest. Game frames were encoded
as WebP at their original 1792 × 1008 resolution. The launcher retains its native aspect ratio.

首页两种语言共用游戏实拍和英文桌面截图。观测馆三视图来自同一份蓝图。[建筑作品集](../showcase/architecture/README.zh-CN.md)封面为四座建筑的实拍，圣城日落图为七区蓝图渲染。页尾湖畔场景为插画。下列生存陪伴画面来自独立测试存档。玩家采用原版 Alex，伙伴采用本机 Mod 渲染的默认
Slim 皮肤。通过自动化操作显示对话、状态和真实空背包。基地坐标来自测试世界，
带床习惯来自前一次会话。此次仅开放本机回环连接，未进行真人多人联机验收。

[Launcher](assets/launcher.webp) · [Together](assets/meadow.webp) · [Chat](assets/chat.webp) · [Status](assets/status.webp) · [Inventory](assets/inventory.webp) · [Skin](assets/companion.webp)

## Engineering

- [Dual-mode release](release-0.3.0.md) · [Desktop builds and acceptance](DISTRIBUTION.md) · [0.2.0 preview verification](DISTRIBUTION_REPORT.md) · [Distribution notices](DISTRIBUTION_LICENSES.md)

- [System architecture](ARCHITECTURE.md) · [Controller](../contracts/frontend-api.md) · [Fabric API v1](../contracts/client-api-v1.md) · [Bridge](../contracts/bridge-api.md) · [Skills](../contracts/skill-protocol.md)
- [Resource planning](agent-v3/resource-planning.md) · [Embodied runtime](agent-v3/embodied-runtime.md) · [Launcher implementation](agent-v3/quick-launch.md)
- [Contributing](../CONTRIBUTING.md) · [Development and tests](DEVELOPMENT.md) · [Release verification](release-0.1.0.md) · [Branch archive](maintenance/branches-2026-12-13.md)

## Research

| Topic | Sources and results |
| --- | --- |
| Source reviews | [Runtime](agent-v3/runtime-research.md) · [Situated cognition](agent-v3/situated-research.md) · [Navigation and Baritone](agent-v2/architecture.md) |
| Studies | [SayCan](https://arxiv.org/abs/2204.01691) on feasible actions, [Reflexion](https://arxiv.org/abs/2303.11366) on feedback, [Generative Agents](https://arxiv.org/abs/2304.03442) on memory retrieval |
| Evaluation | [Benchmark](agent-v2/benchmark.md) · [Runtime validation](agent-v3/runtime-validation.md) · [Frozen protocol](agent-v3/cognition-protocol.md) · [Transfer protocol](agent-v3/transfer-protocol.md) · [Results](agent-v3/situated-evaluation.md) |
| Test environments | [Early LAN tests](VALIDATION.md) · [Controlled survival checks](agent-v2/acceptance-v2.1.md) · [Launcher](agent-v3/quick-launch-validation.md) · [Independent audit](agent-v3/independent-audit.md) |
| Attribution | [References and licenses](REFERENCES.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Project license](../LICENSE) |

## Homepage design

The [AIRI](https://github.com/moeru-ai/airi) README informed the theme switch.
[LocalSend](https://github.com/localsend/localsend) and [Ollama](https://github.com/ollama/ollama)
inspired the short paths from a screenshot to a platform download and a first experiment.
[Numen](https://github.com/Dwinovo/minecraft-numen) shows how to make language and privacy
choices easy to find. [MineDojo](https://github.com/MineDojo/MineDojo) puts visual evidence
early. [Voyager](https://github.com/MineDojo/Voyager) separates installation steps by component,
and [Mindcraft](https://github.com/mindcraft-bots/mindcraft) keeps provider details close to setup.

The two banners use the [project mark](../brand/) and original isometric landscape drawings.
Keep the light and dark SVGs, both language editions and their command examples in sync.
Version information is available in [the changelog](../CHANGELOG.md) and [the mod build](../client-mod/gradle.properties).
