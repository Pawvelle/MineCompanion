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

## Screenshots

The homepage shows the PySide6 launcher and the actual Fabric 0.1.14 interface in Minecraft
Java 26.1. Captures used an automated local session in a separate survival world, an Alex
test player and a Mineflayer companion wearing the bundled Slim skin. The world was open
on loopback only. The profile, save and memory were isolated. The inventory was empty.

The chat shows a landmark recorded and recalled at the same coordinates. The inventory
view also shows a habit stated in an earlier session. These are application features,
not a benchmark of the model or a human multiplayer playtest. Game frames were encoded
as WebP at their original 1792 × 1008 resolution. The launcher retains its native aspect ratio.

首页使用独立测试存档中的真实客户端画面。玩家采用原版 Alex，伙伴采用本机 Mod 渲染的默认
Slim 皮肤。通过自动化操作显示对话、状态和真实空背包。基地坐标来自测试世界，
带床习惯来自前一次会话。此次仅开放本机回环连接，未进行真人多人联机验收。

[Launcher](assets/launcher.webp) · [Together](assets/meadow.webp) · [Chat](assets/chat.webp) · [Status](assets/status.webp) · [Inventory](assets/inventory.webp) · [Skin](assets/companion.webp)

## Engineering

- [Desktop builds and acceptance](DISTRIBUTION.md) · [0.2.0 verification](DISTRIBUTION_REPORT.md) · [Distribution notices](DISTRIBUTION_LICENSES.md)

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
[Numen](https://github.com/Dwinovo/minecraft-numen) shows how to make language and privacy
choices easy to find. [MineDojo](https://github.com/MineDojo/MineDojo) puts visual evidence
early. [Voyager](https://github.com/MineDojo/Voyager) separates installation steps by component,
and [Mindcraft](https://github.com/mindcraft-bots/mindcraft) keeps provider details close to setup.

The two banners use the [project mark](../brand/) and original isometric landscape drawings.
Keep the light and dark SVGs, both language editions and their command examples in sync.
The badge values come from [the changelog](../CHANGELOG.md), [the mod build](../client-mod/gradle.properties) and [LICENSE](../LICENSE).
