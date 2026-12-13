# MineCompanion 课程验收指南

[下载 v0.2.0-preview.1](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1) · [中文使用指南](../README.zh-CN.md) · [English guide](../README.md)

## 先验证客户端与本地推理

无需终端、开发环境、游戏账号或付费 API。第一次获取模型需要联网。若已安装相同版本号的 Windows 内测包，请先卸载并保留用户数据，再安装公开版。

1. 在 Release 的 **Assets** 展开附件，选择安装包。Apple 芯片的 Mac 选 `macOS-arm64.dmg`，打开后拖入「应用程序」。Windows 11 在「设置 → 系统 → 系统信息」查看处理器，Intel 和 AMD 选 `Windows-x64-Setup.exe`，Arm 选 `Windows-arm64-Setup.exe`。如提示缺少运行库，可由向导从微软下载，阅读微软条款后按提示安装。系统可能要求管理员批准或重启。
2. 打开 **MineCompanion → 设置 → 模型**，选择 **本地 llama.cpp → 下载默认模型**。Qwen3.5-4B Q4_K_M 约 3.03 GB，校验完成后自动选中。已有兼容 GGUF 时可直接「导入…」。点击 **保存并返回**。
3. 重新打开模型设置，点击 **测试模型连接**。可在模型就绪后断开网络再测试，确认本地推理可用。重启应用，检查模型仍显示已安装。演示游戏前恢复联网。

## 再验证 Minecraft 集成

1. 用本人授权账号，在游戏启动器新建独立 **Java 版 26.1** 实例，选择 **Java 25、Fabric Loader 0.20.1**。先运行一次，退出游戏和其他 Java 程序。
2. 在 **设置 → 客户端 Mod** 选择该实例，核对目录，点击 **安装或修复 → 重新检查**。确认伙伴 Mod 0.1.14 和 Fabric API 0.145.1+26.1 已识别。
3. 启动同一实例，新建测试世界。在可信网络按 **Esc → 对局域网开放**，创建局域网世界。检查桌面端识别玩家和端口，在游戏中分别按 **G** 和 **Y** 打开面板。
4. 若世界要求认证，须在 **设置 → 游戏连接** 为伙伴选择 **微软账号** 并使用另一个有游戏授权的账号。点击 **启动伙伴**。首次连接会从 npm 自动下载约 27 MB 的连接组件，请预留 600 MB 空间。伙伴成功加入后可在 **G** 面板依次试「你好」「跟着我」「停止」「记住这里是基地」「基地在哪？」。结束时点击 **停止伙伴**。

聊天里的 **停止** 只请求停止当前任务，请以游戏端的回执为准。启动器里的 **停止伙伴** 会让伙伴离开世界，关闭本次由启动器启动的服务。

没有第二个授权账号时，可独立验收本地推理、Mod、面板与局域网发现。面板可打开不代表伙伴已加入。双账号加入、真实对话与游戏内任务仍需现场验证。勿绕过账号认证。

## 预览限制

Mac 仅有 ad hoc 签名，未经 Apple 公证。Windows 安装包未签名，ARM64 客户端原生运行，安装向导使用 x64 仿真。Windows 验证环境为托管运行器，个人电脑仍待实测。如系统阻止启动，请保留防护，按学校设备政策处理。模型来源、签名状态和第三方声明见[发行说明](release-0.2.0-preview.1.md)与[许可说明](DISTRIBUTION_LICENSES.md)。

## English quick check

Download the matching installer from the release above. Drag the app to Applications on Apple silicon or run Setup on Windows. In **设置 → 模型**, choose local inference, download Qwen3.5-4B or import a GGUF, save and use **测试模型连接**. After verification, repeat offline. Reconnect before game setup.

Install the mods into a separate Fabric 0.20.1 instance of Minecraft Java 26.1 with Java 25. Open a new world to LAN on a trusted network, check discovery and open **G** and **Y**. First companion startup fetches about 27 MB from npm. An authenticated world requires a second licensed account. Joining, live chat and tasks remain unverified. See the [preview limitations](release-0.2.0-preview.1.md#english).
