**Survival Companion + Creative Architect** · **生存陪伴 + 创造建筑**

[Windows 11 x64](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-x64-Setup.exe) · [Windows 11 ARM64](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-arm64-Setup.exe) · [macOS 15+ Apple silicon](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-macOS-arm64.dmg)

[SHA-256](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/SHA256SUMS) · [Observatory / 星潮观测馆](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt) · [安装指南](https://github.com/Pawvelle/MineCompanion/blob/v0.3.0/README.zh-CN.md#下载) · [Install guide](https://github.com/Pawvelle/MineCompanion/blob/v0.3.0/README.md#download)

## 简体中文

**装一次，就有两种玩法。** 让伙伴带上背包陪你进山，或者切到创造建筑，先看看一座观测馆的穹顶下藏着什么。三个安装包都包含两种模式、本地推理引擎、客户端 Mod 0.1.15 和 Fabric API 0.145.1+26.1，无需搭建开发环境。

- **先试建筑。** 下载上面的 `observatory.nbt`，打开「创造建筑 → 离线设计」，在「设计选项」关闭自动勘测和联网查资料，点击「导入蓝图」。4,368 格的三维预览无需游戏、模型或账号。Codex 与在线 API 可选，单独配置，可能消耗额度或产生费用。
- **从旧版升级。** 退出旧客户端和游戏，安装新版。使用 Minecraft Java 26.1、Java 25 和 Fabric Loader 0.20.1。到「设置 → 客户端 Mod」选择实际游戏实例，点击「安装或修复」，确认 Mod 已更新至 0.1.15，再启动游戏。
- **带伙伴出门。** 在「设置 → 伙伴模型」下载默认模型（另需约 3.03 GB）、导入兼容 GGUF 或选择在线服务。首次启动伙伴需联网获取约 27 MB 的连接组件。只在可信网络对局域网开放。启用认证的世界需要另一个有游戏授权的账号。
- **在世界里动工。** 先备份，停止伙伴，使用自己的单人创造测试世界。房主需要建造和管理员权限。勘测后请核对范围与清除内容，再单独授权施工。回滚有范围限制。

Windows 安装程序未签名，Mac 版仅有临时签名，未经 Apple 公证。请保持系统安全防护开启。Windows 托管测试不能覆盖个人电脑上的完整游戏体验，双账号联机仍待实机验收。

## English

**One install, both modes.** Take a companion into the hills or switch to Architect to see inside a 4,368-block observatory. Each installer includes both modes, the local inference engine, client mod 0.1.15 and Fabric API 0.145.1+26.1.

- **Try Architect first.** Download `observatory.nbt` above. Choose **Architect → Offline**, turn off **Auto-survey** and **Online research** in **Options**, then **Import** the blueprint. No game, model or account is needed to preview it. Optional Codex and API integrations require separate setup and may use credits or incur charges.
- **Upgrading?** Quit the old app and game. Install this version, select your Minecraft Java 26.1 instance under **Settings → Client mod** and choose **Install or repair**. Check for mod 0.1.15 before restarting Minecraft. Use Java 25 and Fabric Loader 0.20.1.
- **Meet your companion.** Download the optional 3.03 GB model, import a GGUF or configure an online provider. First companion startup fetches about 27 MB of connection components. Open to LAN only on a trusted network. Authenticated worlds require a second licensed account.
- **Build in game.** Back up your save, stop the companion and use a single-player Creative test world you own. Building requires build and administrator permissions. Review the site and removals before approving construction. Rollback has limits.

Windows installers are unsigned. The Mac build is ad hoc signed and unnotarized. Keep system protections on. Hosted Windows tests do not cover a full playthrough on consumer hardware. Two-account LAN play remains unverified.

### Distribution / 发行资料

Qt, PySide6 and Shiboken 6.11.1 are distributed under LGPLv3. You may replace these shared libraries with compatible modified versions and reverse engineer the application to debug those changes. 本版允许替换兼容的修改版共享库，并为调试这些修改对应用进行逆向工程。[Qt sources / 对应源码](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-qt-sources.zip) · [Licenses and replacement / 许可及替换说明](https://github.com/Pawvelle/MineCompanion/blob/v0.3.0/docs/DISTRIBUTION_LICENSES.md)

Unattended Windows deployment requires reviewing and accepting the Windows binary terms in `python.txt` in the corresponding notices archive. Windows 无人值守部署前须阅读并同意对应许可包中 `python.txt` 的 Windows 二进制条款。
