# MineCompanion v0.2.0-preview.1

[English](#english) · [简体中文](#简体中文) · [GitHub Releases](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1)

## English

**Desktop preview · installer version 0.2.0** · [Course walkthrough](https://github.com/Pawvelle/MineCompanion/blob/main/docs/COURSE_ACCEPTANCE.md#english-quick-check)

[Apple silicon · macOS 15+](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-macOS-arm64.dmg) · [Windows 11 x64](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-x64-Setup.exe) · [Windows 11 ARM64](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-arm64-Setup.exe)

This release uses Qt, PySide6 and Shiboken 6.11.1 under LGPLv3. You may replace these shared libraries with compatible modified versions and reverse engineer the application to debug your changes. Each installer has a CycloneDX inventory and a notices archive in **Assets**. See [SHA256SUMS](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/SHA256SUMS), [Qt and PySide6 corresponding source](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-qt-sources.zip) and the [LGPLv3 library replacement instructions](https://github.com/Pawvelle/MineCompanion/blob/v0.2.0-preview.1/docs/DISTRIBUTION_LICENSES.md).

### What's new

- One standalone app includes the local inference engine, the Minecraft client mod and Fabric API. You can open it without a model or internet connection.
- Installers contain **no model weights**. Download Qwen3.5-4B Q4_K_M (3.03 GB) in [model settings](https://github.com/Pawvelle/MineCompanion/blob/main/README.md#choose-a-model), import a compatible GGUF file or use an online provider. Downloads can resume after a restart. The app verifies the file size and SHA-256 before offline use.
- Select a Minecraft Java 26.1 instance to install or repair the mods. The app backs up files before replacing them. Your launcher still manages Minecraft, Java 25, Fabric Loader and sign-in.

### Before you play

The [installation guide](https://github.com/Pawvelle/MineCompanion/blob/main/README.md#download) covers Apple silicon on macOS 15 or later and Windows 11 x64 and ARM64. On Arm, Windows emulates only the x64 setup wizard. Both Windows builds still need testing on consumer hardware.

On first companion startup, the app downloads three packages directly from npm and verifies them before use. Allow 27 MB of traffic and 600 MB of free disk space. Windows Setup offers to download and verify the Microsoft runtime only if needed. Review Microsoft's terms when prompted. This system component may require administrator approval or a restart.

**Windows pilot users** who installed an earlier internal build with the same version number should uninstall it first and keep user data. This prevents obsolete runtime files from surviving an in-place repair. Before unattended deployment, review and accept the Windows binary terms in `python.txt` inside the matching notices archive, including the conditions for Microsoft code.

The Mac app has an ad hoc signature and no Apple notarization. Windows installers are unsigned. [Gatekeeper](https://support.apple.com/en-us/102445) or [SmartScreen](https://learn.microsoft.com/en-us/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) may display a warning or block launch. Keep your system protections enabled.

In isolated Minecraft 26.1 survival worlds on macOS, the mod opened the **G** and **Y** panels and the desktop discovery service detected LAN ports. Reopening a save preserved its memory identifier. A different save received its own identifier. The worlds required authentication. Joining with a second licensed account, live companion chat and in-world tasks remain unverified in this preview. [Minecraft setup](https://github.com/Pawvelle/MineCompanion/blob/main/README.md#set-up-minecraft)

## 简体中文

**桌面预览版 · 安装程序版本 0.2.0** · [教师验收指南](https://github.com/Pawvelle/MineCompanion/blob/main/docs/COURSE_ACCEPTANCE.md)

[苹果芯片 · macOS 15 及以上](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-macOS-arm64.dmg) · [Windows 11 x64](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-x64-Setup.exe) · [Windows 11 ARM64](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-arm64-Setup.exe)

本版以 LGPLv3 使用 Qt、PySide6 与 Shiboken 6.11.1。你可以替换兼容的修改版动态库，也可以为调试这些修改而对应用进行逆向工程。附件包含各平台的 CycloneDX 组件清单及许可声明。[SHA-256 校验值](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/SHA256SUMS) · [Qt 与 PySide6 对应源码](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-qt-sources.zip) · [LGPLv3 动态库替换说明](https://github.com/Pawvelle/MineCompanion/blob/v0.2.0-preview.1/docs/DISTRIBUTION_LICENSES.md)

### 主要变化

- 统一的独立桌面客户端内置本地推理引擎、伙伴 Mod 和 Fabric API。没有模型或网络时也能打开客户端。
- 安装包**不含模型权重**。可在[模型设置](https://github.com/Pawvelle/MineCompanion/blob/main/README.zh-CN.md#首次启动与模型选择)下载 Qwen3.5-4B Q4_K_M（3.03 GB）、导入兼容的 GGUF 文件，或直接配置在线服务。重启后可继续下载，文件大小和 SHA-256 校验通过后即可离线推理。
- 选中 Minecraft Java 版 26.1 实例后，即可安装或修复 Mod。替换前会备份旧文件。游戏、Java 25、Fabric Loader 和账号登录仍由游戏启动器管理。

### 使用前须知

[安装指南](https://github.com/Pawvelle/MineCompanion/blob/main/README.zh-CN.md#下载)涵盖搭载 Apple 芯片且运行 macOS 15 或更高版本的 Mac，以及 Windows 11 x64 和 ARM64 电脑。Windows ARM64 版仅安装向导使用 x64 仿真。两个 Windows 版本仍需在个人电脑上验证。

首次启动伙伴时需要联网，客户端从 npm 官方源自动获取三个连接组件并校验，下载约 27 MB，需预留 600 MB 空间。Windows 缺少运行库时，安装向导会提示从微软下载并校验。请阅读微软条款并按提示安装，可能需要管理员批准或重启。

**使用过同版本内部安装包的 Windows 测试者**请先卸载旧客户端，选择保留用户数据，再安装公开版本，以免遗留旧运行库。无人值守部署前须阅读并同意相应平台许可压缩包中 `python.txt` 的 Windows 二进制条款，包括微软代码的附加条件。

Mac 应用仅有本地 ad hoc 签名，未经 Apple 公证。Windows 安装包未签名。[Gatekeeper](https://support.apple.com/zh-cn/102445) 或 [SmartScreen](https://learn.microsoft.com/zh-cn/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) 可能发出警告或阻止运行，请保持系统防护开启。

在 macOS 上的独立 Minecraft 26.1 生存存档中，**G** 和 **Y** 均可打开对应面板，桌面端的发现服务能识别局域网端口。重进同一存档时记忆标识保持不变，不同存档各有独立标识。测试世界要求账号认证，本版尚未验证伙伴使用第二个授权账号加入、实际对话及游戏内任务。[配置 Minecraft](https://github.com/Pawvelle/MineCompanion/blob/main/README.zh-CN.md#配置-minecraft)
