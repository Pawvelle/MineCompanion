# MineCompanion v0.2.0-preview.1

[English](#english) · [简体中文](#简体中文) · [GitHub Releases](https://github.com/Pawvelle/MineCompanion/releases)

## English

**Unreleased preview.** No public installers are available. The installer version is `0.2.0`. Open questions include the license terms for two versions of `vec3`, redistribution of datasets in `minecraft-data`, and eligibility to distribute the Visual C++ runtime on Windows. See [distribution notices](DISTRIBUTION_LICENSES.md#unresolved-redistribution-rights).

### What's new

- One standalone app includes the local inference engine, the Minecraft client mod and Fabric API. You can open it without a model or internet connection.
- Installers contain **no model weights**. Download Qwen3.5-4B Q4_K_M (3.03 GB) in [model settings](../README.md#choose-a-model), import a compatible GGUF file or use an online provider. Downloads can resume after a restart. The app verifies the file size and SHA-256 before offline use.
- Select a Minecraft Java 26.1 instance to install or repair the mods. The app backs up files before replacing them. Your launcher still manages Minecraft, Java 25, Fabric Loader and sign-in.

### Before you play

The [installation guide](../README.md#download) covers Apple silicon on macOS 15 or later and Windows 11 x64 and ARM64. On Arm, Windows emulates only the x64 setup wizard. Both Windows builds still need testing on consumer hardware.

The Mac app has an ad hoc signature and no Apple notarization. Windows installers are unsigned. [Gatekeeper](https://support.apple.com/en-us/102445) or [SmartScreen](https://learn.microsoft.com/en-us/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) may display a warning or block launch. Keep your system protections enabled.

In isolated Minecraft 26.1 survival worlds on macOS, the mod opened the **G** and **Y** panels and the desktop discovery service detected LAN ports. Reopening a save preserved its memory identifier. A different save received its own identifier. The worlds required authentication. Joining with a second licensed account, live companion chat and in-world tasks remain unverified in this preview. [Minecraft setup](../README.md#set-up-minecraft)

## 简体中文

**候选版尚未发布，暂无公开安装包。** 安装程序版本为 `0.2.0`。仍需核实两个版本的 `vec3` 许可条款、`minecraft-data` 所含数据的再分发权，以及 Windows 版分发 Visual C++ 运行库的资格。详见[发行许可说明](DISTRIBUTION_LICENSES.md#unresolved-redistribution-rights)。

### 主要变化

- 统一的独立桌面客户端内置本地推理引擎、伙伴 Mod 和 Fabric API。没有模型或网络时也能打开客户端。
- 安装包**不含模型权重**。可在[模型设置](../README.zh-CN.md#首次启动与模型选择)下载 Qwen3.5-4B Q4_K_M（3.03 GB）、导入兼容的 GGUF 文件，或直接配置在线服务。重启后可继续下载，文件大小和 SHA-256 校验通过后即可离线推理。
- 选中 Minecraft Java 版 26.1 实例后，即可安装或修复 Mod。替换前会备份旧文件。游戏、Java 25、Fabric Loader 和账号登录仍由游戏启动器管理。

### 使用前须知

[安装指南](../README.zh-CN.md#下载)涵盖搭载 Apple 芯片且运行 macOS 15 或更高版本的 Mac，以及 Windows 11 x64 和 ARM64 电脑。Windows ARM64 版仅安装向导使用 x64 仿真。两个 Windows 版本仍需在个人电脑上验证。

Mac 应用仅有本地 ad hoc 签名，未经 Apple 公证。Windows 安装包未签名。[Gatekeeper](https://support.apple.com/zh-cn/102445) 或 [SmartScreen](https://learn.microsoft.com/zh-cn/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) 可能发出警告或阻止运行，请保持系统防护开启。

在 macOS 上的独立 Minecraft 26.1 生存存档中，**G** 和 **Y** 均可打开对应面板，桌面端的发现服务能识别局域网端口。重进同一存档时记忆标识保持不变，不同存档各有独立标识。测试世界要求账号认证，本版尚未验证伙伴使用第二个授权账号加入、实际对话及游戏内任务。[配置 Minecraft](../README.zh-CN.md#配置-minecraft)
