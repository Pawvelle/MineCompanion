# MineCompanion 3.0.1 · macOS 快速启动

## 首次使用

1. 完全退出 Minecraft。双击工程目录的 **MineCompanion.app**。可以把应用拖到 Dock 保留快捷入口，保留工程和本机环境。
2. 在 **设置 → 客户端 Mod** 核对目标为 MineCompanion-Fabric-26.1，点 **备份并更新**。等待校验成功后再启动游戏。如果提示 Java 在运行，确认所有游戏都已退出，待其他 Java 任务结束后重新检查。无需每次启动都更新。
3. 主页应显示 Qwen3.5-4B-Q4_K_M 已配置。如显示待配置，在 **设置 → 模型配置** 选择 GGUF 和 llama-server，保存即可。本地启动会自行检查就绪，无需点击测试。在线模型的测试及运行可能产生费用，密钥由系统钥匙串保存。

## 日常使用

1. 在 Prism 打开上述实例，进入单人世界。按 **Esc → 对局域网开放**，按自己的需要选择权限，只在可信网络中开放。每次重进世界都要确认 LAN 已开放。启动器不会代开 LAN 或作弊。
2. 双击应用，核对玩家和 LAN 端口，点 **启动伙伴**。也可先开启动器，再进入世界。
3. 显示 **伙伴已加入** 后回到 Minecraft，按 **G** 打开面板。保持客户端自动连接开启，无需查找令牌。
4. 点 **停止伙伴** 或关闭窗口。切换存档或端口后，等旧会话停止，再点启动。

游戏信息不明确时，在 **设置 → 游戏与伙伴** 勾选手动连接，填写地址、端口和主玩家名。恢复自动发现时取消勾选。手动模式不跟踪世界切换。默认使用离线伙伴，需要世界接受该身份。微软首次设备授权仍走已有 CLI，启动器不会显示验证码。连接失败可查看 **日志**。

## 开发者维护

在已有 Python 3.12、PySide6、Node 22 和 Xcode 命令行工具的环境中，从仓库根目录执行。应用构建和 Mod 构建彼此独立。

```sh
python scripts/build_app.py
(cd client-mod && ./gradlew --offline --no-daemon build)
```

同一脚本可重建更新应用。使用 `--python /path/to/python --node /path/to/node` 指定路径。新工作树可加 `--reuse-from /path/to/trusted/checkout`，仅在 Bridge 锁文件相同且目标缺失时链接已有依赖、默认模型和运行时。链接依赖原目录，移动或删除源目录会使链接失效。源码和应用一起移动时可重新生成应用。

原生 Swift 包装器记录构建时位置，支持 MINECOMPANION_ROOT、MINECOMPANION_PYTHON、MINECOMPANION_NODE 覆盖及常用 Conda 位置回退。复用本机运行环境能避免 PyInstaller 再打包 Qt 和 Python 后仍要单独维护 Node、模型和 llama.cpp。应用仅本地签名，未做公证或独立发行。保留原有 main.py 和 desktop.app 命令。

更新器仅替换已存在且通过身份检查的目标 JAR，保留旧文件名，以内部版本和 SHA-256 为准。备份保存在 `~/.minecompanion/backups/`。如果需恢复，退出所有 Minecraft 实例，使用对应备份替换目标实例 minecraft/mods 中的原文件，避免保留两个同 ID 的 JAR。不要把 sources.jar 放进 mods。
