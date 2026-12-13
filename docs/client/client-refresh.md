# MineCompanion 极简客户端

本文记录源码版界面与当时的验收结果。独立客户端的安装、模型下载、凭据与 Mod 设置见[当前使用指南](../../README.zh-CN.md#下载)。

本轮基于 `161792e`，放慢开场，支持从普通聊天和共同游玩中形成[自动记忆](memory.md)。沿用 Fabric 0.1.14，无需重装 Mod。开发版 MineCompanion.app 直接读取桌面代码。

![同一角色在应用图标与游戏中的正背面设计](refresh/identity.png)

## 更新与日常使用

**更新游戏面板需要先退出 Minecraft。** 双击工程根目录的 `MineCompanion.app`，进入「设置 → 客户端 Mod」，核对 `MineCompanion-Fabric-26.1` 及新旧版本，点击「备份并更新」。检测到 Java 程序时会暂停更新。更新前会备份原 JAR，完成后会重新校验。文件名可能仍带旧版号，以面板读取的包内版本为准。备份默认在 `~/.minecompanion/backups/`。初次安装请看 [Fabric 说明](ingame-client.md)。

1. 进入装好 Mod 的 Minecraft 单人世界，按 Esc 选择「对局域网开放」并确认。启动器不会擅自公开存档或开启作弊。
2. 双击 MineCompanion。模型和本地推理程序已找到时可以跳过设置。首次缺少文件时点「配置模型」，选好 GGUF 和 llama-server 后保存。
3. 确认主页显示预期的玩家与世界状态，点击「启动伙伴」。本地推理会在启动时检查就绪状态，无需再单独测试。在线测试和使用在线模型可能产生费用。
4. 看到「伙伴已加入世界」后，关闭游戏中的其他菜单，按 G 对话或按 Y 快速输入。Esc 关闭聊天后任务继续执行。「停止任务」只中断任务，启动器首页的「停止伙伴」会结束本次受管会话。

## 桌面客户端

![macOS 实际运行中的开发版，尚未进入世界](refresh/window.png)

首页自上而下呈现标识、当前状态、下一步和一项主操作。模型、游戏、玩家在同一列对齐。模型的「已配置」表示文件或配置可用，「就绪」表示服务已报告就绪。加载时可以取消。未开放局域网、模型缺失、多个实例、连接中断和等待重连各有提示。多个世界或远程服务器可在游戏连接页手动指定。

[深色就绪](refresh/ready.png) · [浅色就绪](refresh/light.png) · [等待 LAN](refresh/lan.png) · [运行中](refresh/running.png) · [750 × 510](refresh/small-light.png) · [1060 × 765](refresh/large.png)

- **[设置](refresh/model.png)**　模型、游戏连接、伙伴人格、伙伴外观、界面设置、高级选项各有入口。维护区保留 Mod 更新和日志。首次进入设置时才检查 Prism 和 JAR，日常启动不等待该检查。
- **[界面设置](refresh/appearance.png)**　桌面支持深色、浅色、跟随系统。改变外观立即保存，无需保存模型。游戏内头像默认使用线条方块，也可选择伙伴当前的 Minecraft 皮肤。下次打开聊天时生效，缺少皮肤时回退到方块。这个选项不改动角色皮肤或账号。游戏界面的深浅色在 G 面板的设置里切换。
- **[运行日志](refresh/log.png)**　默认显示当前状态和重要事件。可按类型筛选、搜索和回到最新。需要查看端口及完整错误时，勾选「高级诊断」。对话可从「对话」或「全部记录」查看。
- **本地偏好**　外观单独存为 `appearance.json`，保存桌面主题、动态效果偏好和头像选择。Fabric 仅在开面板时读取头像选择，文件缺失或异常时用内置标识。沿用现有模型配置和钥匙串，不在外观文件里保存凭证。

以上桌面图中，带系统标题栏的等待页来自实际应用。其余界面用 macOS Cocoa 上的生产 Qt 控件捕获，玩家、世界、日志和运行状态为测试数据。

## 伙伴外观

![游戏中的官方 Slim 伙伴](refresh/skin-world.png)

启动器的「设置 → 伙伴外观」显示当前皮肤。玫瑰粉色交叉发夹位于角色左耳旁，正面看时在画面右侧，与图标上的「×」对应。另一侧恢复浅粉发束。[图标与发夹对照](refresh/skin-clips.png) · [游戏左侧](refresh/skin-ear-left.png) · [游戏右侧](refresh/skin-ear-right.png) · [游戏俯视](refresh/skin-crown.png)

[历史贴图对比](refresh/skin-details.png)中，上排是 0.1.8，下排是 0.1.9。发顶、后脑和裙摆沿用上排的设计。

[查看同角度对比](refresh/skin-comparison.png)，从左到右依次为旧版背面、新版背面与新版正面。升级后已导入的皮肤仍然有效。想试穿官方款，请先保留原 PNG，然后点击「恢复官方默认」。[Slim 贴图](../../brand/skins/companion_slim.png)和 [Classic 贴图](../../brand/skins/companion_classic.png)均可单独使用。

1. 点击「查看背面」检查发尾、衣领和袖口。切换模型会立即保存。Slim 的手臂宽三像素，Classic 宽四像素。
2. 导入前先选择匹配的模型，再选择标准 64 × 64 静态 PNG，文件上限 512 KB。若袖子错位，请确认模型与贴图布局一致。程序不会自动重绘用户的手臂像素。
3. 点击「恢复官方默认」恢复 Slim 贴图和手臂模型。该操作只替换本地副本，原始 PNG 不会被改动。
4. 如果希望聊天头像也使用角色面部，在「设置 → 界面设置」中选择「伙伴的 Minecraft 皮肤」，再打开 G 或 Y 面板。默认头像仍为线条方块。

[深色正面](refresh/skin.png) · [浅色背面](refresh/skin-back.png) · [游戏内切换到测试用 Classic](refresh/skin-import.png) · [恢复默认 Slim](refresh/skin-reset.png) · [G 面板头像](refresh/skin-chat.png)

**可见范围**　只对运行新版 Mod 且与桌面启动器共享本机配置目录的客户端生效。无需为此购买额外账号。皮肤不会写入账号、上传服务器或发送给其他玩家。其他客户端仍按各自的游戏环境显示伙伴。远程服务器、微软登录伙伴、独立 CLI 和未建立会话的玩家沿用游戏原来的材质。安装或更新 Mod 需要完全退出游戏，之后换皮无需重连。

### 贴图、身份与回收

- [桌面存储](../../desktop/skins.py)在解码前检查大小、文件签名、尺寸、块边界、校验和与结束标记，剔除附加元数据，检查每个身体部位的基础面是否有可见像素。通过后将 RGBA 副本与模型原子写入本机 `companion-skin.json`，默认外观只保存模型。导入或保存失败保留旧选择。
- 本机安装的 [Mineflayer 4.39.0](https://github.com/PrismarineJS/mineflayer/blob/master/lib/loader.js) 使用 [minecraft-protocol 1.68.0 的离线登录逻辑](https://github.com/PrismarineJS/node-minecraft-protocol/blob/master/src/createClient.js)。核对了本机 `src/datatypes/uuid.js` 及 `lib/plugins/settings.js` 中的离线 UUID 和第二层设置。两个依赖的本地许可证分别为 MIT 与 BSD-3-Clause，未复制上游代码。
- 启动器仅对离线回环连接生成 `skin-session.json`，只包含会话编号、世界标识与端口。自动发现使用进程号和本次世界的随机标识，手动回环连接按会话和端口匹配。退出及启动失败时清理自己的记录。
- [Fabric 渲染](../../client-mod/src/main/java/com/minecompanion/client/mc/CompanionSkin.java) 还要求本机集成服务器已开放、WebSocket 和游戏均已连接、会话一致、非模拟模式、离线 UUID 和用户名精确匹配，并排除本机玩家。Mixin 只覆盖匹配的 `PlayerInfo` 对象。文件检查在后台约每 750 毫秒进行一次，渲染查询不读盘。仅贴图变化时注册新纹理，切换或断开时释放旧纹理。绑定缺失时退出覆盖，用户文件异常时回退内置贴图。

## 游戏内客户端

**以下对话示例来自 Minecraft 26.1 与 Mod 0.1.6。** 测试程序在另一处隔离单人世界中提供模拟聊天、任务和库存。游戏字体、界面、头像和物品贴图均由 Minecraft 实际绘制。

![G 聊天面板，模拟对话](refresh/chat.png)

[深色状态栏](refresh/chat-profile.png) · [浅色状态栏](refresh/chat-profile-light.png) · [原生背包与装备](refresh/inventory.png) · [Y 快捷输入](refresh/quick.png)

自动尺寸以画面宽度的 60%、高度的 68% 为目标，范围为 244–550 × 176–320 个游戏界面单位。紧凑、标准和宽松档仍可在设置切换。小窗口的任务操作收成图标，悬停可查看说明。玩家消息右对齐，伙伴使用左侧头像与正文。正文列最大 514 个游戏界面单位，伙伴消息最大 390。输入框与正文对齐，回车或上箭头发送。任务运行时显示停止，暂停或等待时显示继续。保留聊天复制、协作请求、滚动和已保存的侧栏偏好。

「资料」可展开状态与背包。面板宽度不足 490 个游戏界面单位时，资料占满面板，按 Esc 回到对话。物品和装备来自后端快照。槽位数据缺失时展示聚合列表，物品暂未绑定时用文字回退。断线时点击「连接」或按 Enter 重连，当前输入框保留草稿，恢复后需主动发送。关闭面板后不持久化草稿。

[空白会话](refresh/chat-empty.png)及[窄屏断线](refresh/chat-narrow.png)属于补充的离线模拟预览，图中有 MOCK 标记，绘图接口和字体为测试替身。

## 品牌与 macOS

![不同尺寸和底色下的图标](refresh/scales.png)

[品牌资源与矢量规范](../../brand/README.md) · [实际 Dock 局部截图](refresh/dock.png)

[启动动效预览，深浅两色并排](refresh/intro.mp4) · [SVG 源文件](../../desktop/assets/companion.svg)

新版保留原稿的 130 × 66 菱形顶面、71 单位竖棱、双眼位置和视角。刘海、交叉发夹和腮红呼应游戏角色。就绪圆点、游戏内在线状态、健康与耐久的正常状态改用主题粉色。系统窗口按钮和 Minecraft 原生素材保持原样。

[深色开场](refresh/intro-dark.png) · [浅色开场](refresh/intro-light.png)

开场与首次读取世界和控制器状态并行。从窗口首次显示开始计时。前 940 毫秒沿轮廓描边，到 1260 毫秒时刘海、发夹和眼睛依次显现完毕。第 1500 毫秒眨眼一次。第 1960 毫秒起用 840 毫秒移至首页并淡入操作界面，标识到位前遮住下层静态图标。开场和主页的标识画布分别为 158 和 104 个逻辑像素。启动检查耗时计入显示时长。无需点击，可点击跳过。读取失败时直接显示界面，检查超过 1.8 秒会结束遮盖并提示查看运行日志。首页每隔 4–9 秒眨眼一次，单次 188 毫秒，有 10% 的概率追加一次。切页、隐藏或最小化暂停，回来后重新计时。关闭「界面设置 → 角色动画」或在 macOS 打开「减少动态效果」即可静止显示。

启动入口沿用 Swift 监督进程，Qt 仍使用本机指定的 Python。构建脚本在工程的 `.local/qt.noindex` 中生成供系统识别的本地应用名称和图标链接，不复制解释器。主应用只在链接解析到选定的解释器时使用它。缓存缺失或 Python 位置变动时回退至原启动方式，此时 Dock 名称可能显示为 Python，重新构建即可恢复。请从工程根目录的应用启动。

![开场关键帧](refresh/motion.png)

## 验证范围

0.1.14 的工程回归、存档隔离、实际游戏与本地模型结果见[记忆验证](memory.md)。本轮在 Cocoa 窗口采样，从显示窗口到主页完全可见，深色 2.946 秒，浅色 2.843 秒，包含首次绘制及录制开销，不含 Python 启动时间。两种主题都验证了应用内关闭动画、注入系统减少动态效果标志、最小化恢复、隐藏再显示。关闭动画时首次绘制约 20–28 毫秒。签名校验通过，实测开发应用的激活和退出。应用图标沿用上版。

### 0.1.13 历史验证

| 检查 | 本轮结果 |
|---|---|
| 静态检查 | Ruff 全库检查通过，16 个相关 Python 文件格式通过 |
| 桌面 | 启动、角色与界面测试共 34 项通过。快速及慢速发现、减少动画、点击跳过和异常退出均有覆盖 |
| Node.js | 采集与返程改动后，Bridge 测试 40 项通过，见[生存任务复测](../agent-v3/resource-planning.md) |
| Java 25 | 33 项通过，无跳过。核对两种主题、两档头像尺寸的发夹和状态色，回归会话隔离、坏文件处理、布局和聊天 |
| macOS | 现有应用签名严格校验通过。应用与品牌包十种尺寸的 ICNS 位图一致。启动器入口和图标沿用上一版 |
| 深浅色与尺寸 | macOS Cocoa 验证两种主题。游戏布局单测覆盖 320–1920 像素的多种逻辑宽度，隔离世界实测 G 面板截图见上方链接 |
| 上一版的启动回归 | 0.1.6 曾验证重复点击、停止、换世界和关闭。本轮用下述隔离游戏检查启动、换装和停止 |
| Minecraft 与真实机器人 | Minecraft 26.1，Loader 0.20.1，Fabric API 0.145.1+26.1，安装 0.1.13 的 Mod。启动器自动识别临时世界和玩家，实际 Mineflayer 离线加入，G 面板显示已连接，伙伴在同一连接中实时换皮并恢复 |
| Prism | 先在临时实例校验 0.1.12 升至 0.1.13，确认其他 JAR 内容未变。游戏与 Java 退出后，使用现有更新器备份指定实例的 0.1.12 并更新至 0.1.13。复查包内版本、备份哈希和安装哈希 |

### 0.1.13 动画与实机证据

- Cocoa 实际窗口从显示到主页完全可见的一次采样为深色 1.636 秒、浅色 1.483 秒。开启减少动态效果时约 9 毫秒，点击跳过约 30 毫秒。以上不含 Python 进程启动。旧演示视频仅供参考。
- 上版检查了两种主题下的隐藏、重新显示、最小化和恢复。注入系统减少动态效果标志或关闭应用内开关时未启动眨眼，未修改系统偏好。系统最小化有异步过渡，验收在窗口真正恢复显示后读取计时器。
- 游戏检查由临时测试驱动在新建的隔离平坦世界执行。只有测试驱动设置离线回环监听及测试端口，地址限定为 `127.0.0.1`，没有对局域网广播、没有开启作弊、没有打开用户存档。测试驱动未打入 JAR。生产客户端只读取玩家已经开放的世界。 临时驱动仅在隔离世界固定正午。正常游戏视角截图时客户端确认 `clock=6000`、`skyDarken=0`，使用原版光照，未检查第三方光影。
- 临时驱动记录了同一实体的 `companion_slim.png / SLIM`、`local/companion_1 / WIDE`、`companion_slim.png / SLIM` 三个阶段。换装样例使用棕红短发与蓝色裙装。世界截图来自正常游戏视角，换装和恢复的近景使用 Minecraft 物品栏的人物渲染器展示实际伙伴实体。停止后确认解除覆盖并移除会话文件。
- 0.1.13 隔离换装测试时出现一次「动作 follow 连续 8 秒位置未变化」提示。伙伴已在玩家近处，换装和恢复默认正常完成。本轮未改动跟随逻辑，未验证长距离跟随。

### 产物与复查

开发版为工程根目录的 `MineCompanion.app`，安装包为 `client-mod/build/libs/minecompanion-client-0.1.14.jar`。安装包 SHA-256 为 `5c6a8d13d3e25c38b73771b243203eacd3e18c518d1735d693f9ac7e14946545`。Git 保存源码、皮肤、生成器与检查截图，应用和 JAR 位于本地构建目录。

本轮运行应用签名校验、Ruff 和三套测试。Python、Node 与 Gradle 测试上限分别为 190、90 和 150 秒。隔离游戏进程设有 100 秒看门狗，Gradle 游戏驱动上限 114 秒。以下另列可选的图标、应用重建和快速启动检查命令。

```sh
python -m scripts.build_skin
python -m scripts.build_brand
python -m scripts.build_app
codesign --verify --strict MineCompanion.app
ruff check .
ruff format --check desktop/{app,appearance,brand,discovery,intro,launch_view,skin_panel,skins}.py scripts/{build_app,build_brand,build_skin,check_quick_launch}.py tests/test_{client_refresh,companion_skin,logo_intro,minimal_client}.py
QT_QPA_PLATFORM=offscreen MINECOMPANION_NO_KEYRING=1 MC_TEST_BRIDGE=1 python -m pytest -q -ra --tb=short -o faulthandler_timeout=18
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && JAVA_HOME="$(/usr/libexec/java_home -v 25)" ./gradlew --offline --no-daemon test --rerun build)
python -m scripts.check_quick_launch
```

### 限制

未进行用户真实存档、物理 G 键、其他玩家视角、多人 LAN 或第三方渲染 Mod 的人工验收。未测试在线凭据或付费模型，本轮只抽查了本地模型的记忆应用，未进行通用能力评测。开发包依赖当前工程与本机运行环境，使用本地签名，未做公证或免环境分发。
