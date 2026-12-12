# MineCompanion 极简客户端

本次图标与动效更新基于 `cddf774`。macOS 开发版仍为 3.0.1，构建号 303。Minecraft 26.1 客户端 Mod 版本为 0.1.4。Agent、技能、Bridge、权限和 API v1 均保持不变。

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

- **[设置](refresh/model.png)**　模型、游戏连接、伙伴人格、外观与皮肤、高级选项各有入口。维护区保留 Mod 更新和日志。首次进入设置时才检查 Prism 和 JAR，日常启动不等待该检查。
- **[外观与皮肤](refresh/appearance.png)**　桌面支持深色、浅色、跟随系统。改变外观立即保存，无需保存模型。游戏内头像默认使用线条方块，也可选择伙伴当前的 Minecraft 皮肤。下次打开聊天时生效，缺少皮肤时回退到方块。这个选项不改动角色皮肤或账号。游戏界面的深浅色在 G 面板的设置里切换。
- **[运行日志](refresh/log.png)**　默认显示当前状态和重要事件。可按类型筛选、搜索和回到最新。需要查看端口及完整错误时，勾选「高级诊断」。对话可从「对话」或「全部记录」查看。
- **本地偏好**　外观单独存为 `appearance.json`，只含桌面主题和头像选择。Fabric 仅在开面板时读取头像选择，文件缺失或异常时用内置标识。沿用现有模型配置和钥匙串，不在外观文件里保存凭证。

以上桌面图中，带系统标题栏的等待页来自实际应用。其余界面用 macOS Cocoa 上的生产 Qt 控件捕获，玩家、世界、日志和运行状态为测试数据。

## 游戏内客户端

**以下为 Minecraft 26.1 加载最终 JAR 后的实际游戏截图。** 测试程序在隔离单人世界中向客户端提供模拟聊天、任务和库存。游戏字体、界面、图标和物品贴图均由 Minecraft 实际绘制。

![G 聊天面板，模拟对话](refresh/chat.png)

[深色状态栏](refresh/chat-profile.png) · [浅色状态栏](refresh/chat-profile-light.png) · [原生背包与装备](refresh/inventory.png) · [Y 快捷输入](refresh/quick.png)

玩家消息右对齐，伙伴使用左侧头像与正文。正文列最大 514 个游戏界面单位，伙伴消息最大 390。输入框与正文对齐，回车或上箭头发送。任务运行时显示停止，暂停或等待时显示继续。保留聊天复制、协作请求、滚动和已保存的侧栏偏好。

「资料」可展开状态与背包。面板宽度不足 490 个游戏界面单位时，资料占满面板，按 Esc 回到对话。物品和装备来自后端快照。槽位数据缺失时展示聚合列表，物品暂未绑定时用文字回退。断线时点击「连接」或按 Enter 重连，当前输入框保留草稿，恢复后需主动发送。关闭面板后不持久化草稿。

[空白会话](refresh/chat-empty.png)及[窄屏断线](refresh/chat-narrow.png)属于补充的离线模拟预览，图中有 MOCK 标记，绘图接口和字体为测试替身。

## 品牌与 macOS

![不同尺寸和底色下的图标](refresh/scales.png)

[品牌资源与矢量规范](../../brand/README.md) · [实际 Dock 局部截图](refresh/dock.png)

[启动动效预览，深浅两色并排](refresh/intro.mp4) · [SVG 源文件](../../desktop/assets/companion.svg)

新版保留原稿 130 × 66 的顶面菱形、71 单位竖棱、眼睛位置、朝向和淡绿色顶面。调整线宽并拉开右侧草皮与上棱的间隙。首页、系统图标、Fabric 头像共用这套投影。

首次打开首页时，Logo 在 300 毫秒内淡入，330–410 毫秒轻轻闭眼，停留 25 毫秒，565 毫秒恢复睁眼。主页从一开始就可操作，最后由 89% 不透明度逐渐恢复至 100%，总时长 780 毫秒。计时与发现、加载并行。切页、隐藏窗口会结束动效，返回首页、切换主题或重新聚焦均不会重播。macOS 入口读取系统「减少动态效果」偏好，开启时直接展示静态标识。

启动入口沿用 Swift 监督进程，Qt 仍使用本机指定的 Python。构建脚本在工程的 `.local/qt.noindex` 中生成供系统识别的本地应用名称和图标链接，不复制解释器。主应用只在链接解析到选定的解释器时使用它。缓存缺失或 Python 位置变动时回退至原启动方式，此时 Dock 名称可能显示为 Python，重新构建即可恢复。请从工程根目录的应用启动。

## 验证范围

| 验证 | 结果 | 覆盖范围 |
|---|---|---|
| Ruff | 通过 | 全库检查与 11 个相关文件的格式检查 |
| Python | 296 通过 | 既有回归、主题与头像偏好、单一主操作、日志筛选、Prism 延迟检查、Dock 标识、投影比例、眼睛中心、单次播放、中断与静态模式 |
| Node.js | 38 通过 | Bridge 测试 |
| Java 25 | 28 通过，无跳过 | 离线 Gradle 构建和 JUnit，包括偏好回退、资源透明度与窄屏布局 |
| macOS | 通过 | 实际 Dock 的名称和图标、真实窗口、主应用严格签名校验、重复唤起信号与退出。比较了品牌包和应用中 10 份 ICNS 尺寸图，解码结果一致 |
| Qt 视觉 | 通过 | Cocoa 深浅主题，750 × 510、830 × 628 和 1060 × 765 三种窗口尺寸。验证等待、就绪、启动、运行和停止控件 |
| 开场动效 | 通过 | 原生 Cocoa 窗口从调用显示至结束，单次深色约 805 毫秒、浅色约 816 毫秒。注入减少动态效果标志后，两种主题均为 0 个动画帧。系统开关在测试机上实际为关闭，未改动用户偏好 |
| 本地进程 | 3 条路径通过 | 真实 Qwen3.5-4B Q4_K_M 服务和 Node Bridge，模拟世界发现与 TCP 监听端。测试重复点击、主动停止、世界切换及关闭，检查子进程、线程和活动凭证回收 |
| Fabric 开发实例 | 通过 | 隔离的 Minecraft 26.1、Loader 0.20.1、Fabric API 0.145.1+26.1，加载下方相同哈希的 JAR。测试程序通过 KeyMapping 触发默认 G、Y，使用中文和 GUI 缩放 2，截取 5 张游戏画面后正常退出 |
| Java 模拟交互 | 通过 | 离线核对侧栏、复制、断线草稿、窄屏 Esc 与恢复后发送 |
| Prism 更新 | 临时目录通过 | 只读识别现有 26.1 / Loader 0.20.1 实例的 0.1.1 → 0.1.4。使用两版实际 JAR 在临时实例验证 0.1.3 → 0.1.4 的备份、替换、哈希与无关文件保留 |

### 动效检查

- 预览文件是 Cocoa 首页局部逐帧导出，48 帧、60 fps，最后一帧为静态终态。应用运行时直接绘制 SVG，无视频解码、额外等待页或循环计时器。
- 在 360 × 360 透明画布上分别测量两只眼睛的不透明度重心。深浅两套图中，闭眼相对睁眼的中心位置变化都小于 0.01 像素。两眼之外的像素逐一相同。
- 初期中断测试发现，Qt 隐藏页面时若同时删除父页面的子对象，可能导致崩溃。修复后由控件单独持有透明度效果，动画结束立即释放。已复测播放中切页、隐藏后再次显示、操作按钮及静态模式。
- 本地进程检查与游戏渲染检查分别进行，前者使用真实模型与模拟游戏端，后者使用实际游戏与模拟伙伴数据。

### 产物与复查

安装包为 `client-mod/build/libs/minecompanion-client-0.1.4.jar`。SHA-256 为 `fc9cec6f7b785efd30872f15d912ca55ecdc758ab06b5756f27c4cd5136f4cfd`。已核对压缩包完整性、入口类、元数据、图标和所有随包纹理。应用和 JAR 是本地构建产物，Git 保留源文件、生成器与品牌资源。

在已有开发环境的工程根目录使用以下命令。验证时各组分别设置进程超时，Python 190 秒、Node 90 秒、Gradle 290 秒、本地服务 340 秒、隔离游戏运行 120 秒。游戏检查使用临时测试驱动，未编入交付 Mod。

```sh
python -m scripts.build_brand
python -m scripts.build_app
codesign --verify --strict MineCompanion.app
ruff check .
ruff format --check desktop/app.py desktop/appearance.py desktop/brand.py desktop/discovery.py desktop/launch_view.py scripts/build_app.py scripts/build_brand.py tests/test_client_refresh.py tests/test_minimal_client.py desktop/intro.py tests/test_logo_intro.py
QT_QPA_PLATFORM=offscreen MINECOMPANION_NO_KEYRING=1 MC_TEST_BRIDGE=1 python -m pytest -q -ra --tb=short -o faulthandler_timeout=18
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && JAVA_HOME="$(/usr/libexec/java_home -v 25)" ./gradlew --offline --no-daemon test --rerun build)
python -m scripts.check_quick_launch
```

### 限制

本地开发版依赖当前工程、Python、Node 和模型运行时，未做公证或免环境分发。现有 Prism 实例及其存档和账号配置均未替换。临时测试世界没有开放 LAN。游戏检查覆盖按键映射和真实渲染，未验证用户的物理按键冲突、输入法、定制材质包、真人 LAN 会话或真实伙伴的库存与对话同步。微软账号首次认证仍沿用已有流程。未调用付费 API。后续实机体验可参照[游戏验收清单](ingame-client.md#6-真实-minecraft-lan-验收清单19-项)。
