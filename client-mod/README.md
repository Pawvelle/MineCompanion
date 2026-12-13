# MineCompanion Fabric Client (`client-mod`)

Minecraft 26.1 Fabric 游戏内客户端模块。通过本机回环 HTTP/WebSocket 接口（`contracts/client-api-v1.md`）连接 MineCompanion v0.1.0 的 Python 后端，提供不依赖原版 `T` 键聊天栏和外部桌面端的游戏内完整交互体验。

## 环境要求

- **Minecraft**: Java Edition `26.1`（仅需客户端安装，不要求服务端安装）
- **JDK**: `25`（已验证 OpenJDK Temurin `25.0.3`）
- **Fabric Loader**: `>= 0.18.4`（构建基线 `0.20.1`）
- **Fabric API**: `0.145.1+26.1`
- **Fabric Loom**: `1.19.7`（`net.fabricmc.fabric-loom`，26.1 非混淆构建）
- **Gradle**: `9.8.2`

## 目录结构

```text
client-mod/
├── build.gradle
├── gradle.properties
├── settings.gradle
└── src/
    ├── main/java/com/minecompanion/client/
    │   ├── core/          # 纯 Java 协议层、凭证管理、状态仓库、协作逻辑与 CJK 换行
    │   └── mc/            # Minecraft 26.1 / Fabric 适配层（快捷键、HUD、聊天/资料/背包/设置界面）
    ├── main/resources/
    │   ├── fabric.mod.json
    │   └── assets/minecompanion_client/lang/{zh_cn,en_us}.json
    └── test/java/com/minecompanion/client/core/
        ├── CompanionApiClientIntegrationTest.java
        ├── CompanionStoreSyncTest.java
        ├── ContractExamplesReplayTest.java
        ├── InventoryAndHelpViewModelTest.java
        ├── RealPythonClientApiE2ETest.java
        └── TextWrapperTest.java
```

## 构建与测试命令

激活项目 Python 环境并安装 requirements.txt，联调默认使用 PATH 中的 python，可通过 MINECOMPANION_PYTHON 指定解释器。在 `client-mod/` 目录下执行（确保 `JAVA_HOME` 指向 JDK 25）：

```bash
# 运行全部自动化单元测试与真实 Python ClientAPI 联调测试
JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home ./gradlew test

# 构建可安装 Fabric Mod JAR
JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home ./gradlew build
```

构建产物位置：
- Mod JAR：`client-mod/build/libs/minecompanion-client-0.1.14.jar`
- 源码 JAR：`client-mod/build/libs/minecompanion-client-0.1.14-sources.jar`

## 安装到本机

1. 确认实例已启用适配 Minecraft 26.1 的 Fabric Loader 和 Fabric API。退出游戏。
2. 在实例目录的 `minecraft/mods/` 中放入构建产物 `minecompanion-client-0.1.14.jar`。普通启动器使用对应游戏目录下的 `mods/`。不要放入源码 JAR、重复版本或 Gradle Wrapper。
3. 再次启动游戏，进入单人世界，按 Esc 开放局域网。在启动器中确认玩家和模型，再点「启动伙伴」。
4. 版本号独立于主程序 v0.1.0。指定 Prism 实例的自动更新会保留安装时的文件名，实际版本以包内元数据为准。

## 快捷键（可在 Minecraft 按键设置中修改）

- 按 G 打开完整聊天。点击「资料」查看任务、状态、背包和装备。窄屏可按 Esc 从资料回到对话。面板设置里可切换深浅色，聊天头像可在启动器「设置 → 界面设置」选择。
- 按 Y 快速输入。Enter 发送，Esc 取消。未连接时可以按「连接」，草稿会留在当前窗口。
- 在「设置 → 伙伴外观」预览、导入 64 × 64 PNG 或恢复官方 Slim 皮肤。已绑定的本机离线伙伴会实时换装。皮肤仅改变本机渲染，不通过服务器分发。
- 初次安装需要匹配的 Fabric API 和上面的 Mod JAR。已安装旧版的指定 Prism 实例可退出游戏后在启动器「设置 → 客户端 Mod」中更新。见[更新步骤与界面预览](../docs/client/client-refresh.md)。

## 同一存档的记忆

0.1.14 在本机的 `world-<pid>.json` 中增加可选的 `saveKey`。集成服务器的存档目录可以识别时，Mod 在后台计算目录真实路径和创建时间的 SHA-256 摘要。原来的 `world` 仍是每次打开世界时生成的随机值。摘要仅供桌面端匹配本机记忆，不写入存档，不通过服务器或 Client API 传输。旧版启动器可以忽略该字段。详见[记忆说明](../docs/client/memory.md)。

## 第三方参考与许可证说明

- 本模块采用 **MIT License**（与 MineCompanion 仓库一致）。
- UI 交互结构、深色层次配色、无边框原生 `EditBox` 兼容中文 IME、以及字体低透明防闪烁策略在设计阶段参考了开源项目 [Dwinovo/minecraft-numen](https://github.com/Dwinovo/minecraft-numen)（固定参考提交 `051c8e8efe982a6b3ef49a08af7b50262576d1bf`，许可证 **LGPL-3.0**）及其 `docs/adr/ui/` 设计决策。
- 为保持许可证边界清晰，**`client-mod/` 未直接复制或搬运 Numen 源码**；全部 Java 代码基于 Minecraft 26.1 原生客户端 API 与 JDK 25 标准库独立洁净室编写。
