# MineCompanion Fabric Client (`client-mod`)

Minecraft Java Edition 26.1 的客户端 Mod。伙伴启动后，Mod 通过本机回环 [HTTP/WebSocket 接口 v1](../contracts/client-api-v1.md) 连接 MineCompanion 的 Python 后端。保持桌面客户端运行，即可在游戏内聊天、查看任务和背包。生存陪伴无需在服务端安装此 Mod。0.1.15 还为[创造建筑](../docs/architect/FABRIC.md)提供本机单人世界勘测和授权施工。

## 从桌面客户端安装或更新

桌面安装包包含编译好的 MineCompanion Mod 和 Fabric API。游戏、账号、Java 运行环境和 Fabric Loader 由游戏启动器管理。

1. 在游戏启动器登录有游戏授权的账号。准备使用 Java 25、Minecraft 26.1 和 Fabric Loader 0.18.4 或更高版本的实例。运行一次后，完全退出游戏和其他 Java 程序。
2. 打开 MineCompanion「设置 → 客户端 Mod」。选择检测到的实例，或点「选择实例目录…」指定 Prism Launcher 实例、Modrinth 实例或含 `versions/` 的游戏目录。请选择实例根目录，避免直接选中 `mods/`。
3. 核对游戏版本、Fabric Loader、目标目录及待变更的 JAR。点「安装或修复」并确认。多个游戏配置共用同一目录时都会加载这些 Mod，建议使用独立实例。若提示存在重复版本，请先备份并移出多余文件，再点「重新检查」。
4. 重新启动同一实例，进入单人世界。创造建筑无需开放局域网。使用生存陪伴时，在可信网络中按 Esc 对局域网开放。在 MineCompanion 中确认玩家和模型，点「启动伙伴」。

更新时客户端先把需替换的 JAR 备份到[用户数据目录](../docs/ARCHITECTURE.md#程序文件与用户数据)下的 `backups/mods-…/`。安装后会核对 SHA-256，失败时尝试恢复原文件。若恢复也失败，请退出游戏，按提示从备份目录恢复对应 JAR。更新保留原文件名，实际版本以 JAR 内的 `fabric.mod.json` 为准。Mod 与桌面客户端独立编号，不自动降级。

## 源码开发环境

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

按[开发文档](../docs/DEVELOPMENT.md)准备 Python 环境，安装根目录的 `requirements.txt`。联调默认使用 PATH 中的 `python`，可通过 `MINECOMPANION_PYTHON` 指定解释器。设置 `JAVA_HOME` 指向 JDK 25 后，在 `client-mod/` 下运行以下命令。Windows PowerShell 用 `.\gradlew.bat` 替换 `./gradlew`。

```bash
# 运行单元测试与真实 Python Client API 联调（使用 Mock Bridge 和 Mock Model）
./gradlew --no-daemon test

# 构建可安装 Fabric Mod JAR
./gradlew --no-daemon build
```

构建产物位置：
- Mod JAR：`client-mod/build/libs/minecompanion-client-0.1.15.jar`
- 源码 JAR：`client-mod/build/libs/minecompanion-client-0.1.15-sources.jar`

## 手动安装源码构建产物

退出游戏，确认目标实例已配置对应的 Fabric Loader 和 Fabric API。单独执行 Gradle 构建时，需自行准备 `fabric-api-0.145.1+26.1.jar`。将它与 `minecompanion-client-0.1.15.jar` 一起放入游戏目录的 `mods/`。Prism 实例的游戏目录通常是 `minecraft/` 或 `.minecraft/`。不要放入源码 JAR、重复版本或 Gradle Wrapper。随后按上方第 4 步连接。

## 快捷键（可在 Minecraft 按键设置中修改）

- 按 G 打开完整聊天。点击「资料」查看任务、状态、背包和装备。窄屏可按 Esc 从资料回到对话。面板设置里可切换深浅色，聊天头像可在启动器「设置 → 界面设置」选择。
- 按 Y 快速输入。Enter 发送，Esc 取消。未连接时可以按「连接」，草稿会留在当前窗口。
- 在「设置 → 伙伴外观」预览、导入 64 × 64 PNG 或恢复官方 Slim 皮肤。已绑定的本机离线伙伴会实时换装。皮肤仅改变本机渲染，不通过服务器分发。

游戏内面板的历史界面预览见[客户端更新说明](../docs/client/client-refresh.md)。

## 同一存档的记忆

Mod 0.1.14 在[本机共享目录](../docs/ARCHITECTURE.md#客户端与记忆边界)的 `world-<pid>.json` 中增加可选的 `saveKey`。集成服务器的存档目录可以识别时，Mod 在后台计算目录真实路径和创建时间的 SHA-256 摘要。原来的 `world` 仍是每次打开世界时生成的随机值。摘要仅供桌面端匹配本机记忆，不写入存档，不通过服务器或 Client API 传输。旧版启动器可以忽略该字段。详见[记忆说明](../docs/client/memory.md)。

## 第三方参考与许可证说明

- 本模块采用 **MIT License**（与 MineCompanion 仓库一致）。
- 随桌面客户端分发的 Fabric API 使用 Apache-2.0 许可。版本和声明见[发行许可说明](../docs/DISTRIBUTION_LICENSES.md)。
- UI 交互结构、深色层次配色、无边框原生 `EditBox` 兼容中文 IME、以及字体低透明防闪烁策略在设计阶段参考了开源项目 [Dwinovo/minecraft-numen](https://github.com/Dwinovo/minecraft-numen)（固定参考提交 `051c8e8efe982a6b3ef49a08af7b50262576d1bf`，许可证 **LGPL-3.0**）及其 `docs/adr/ui/` 设计决策。
- 为保持许可证边界清晰，**`client-mod/` 未直接复制或搬运 Numen 源码**；全部 Java 代码基于 Minecraft 26.1 原生客户端 API 与 JDK 25 标准库独立洁净室编写。
