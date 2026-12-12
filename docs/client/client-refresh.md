# MineCompanion 客户端更新

本轮基于 `0df0658`，沿用 macOS 开发版应用、PySide6 启动器和 Fabric 26.1 客户端。Fabric Mod 更新至 0.1.2。Agent、技能、Bridge 和 API v1 的协议与权限保持不变。

## 首次更新与日常使用

**已有 Prism 实例先更新一次。** 完全退出 Minecraft，打开工程根目录的 `MineCompanion.app`，选择「Mod 有更新」或「设置 → 客户端 Mod」，核对 `MineCompanion-Fabric-26.1` 和版本后点击「备份并更新」。更新器仅处理指定实例中唯一且身份匹配的 MineCompanion JAR。原文件名可能保留旧版本号，请以面板读取的包内版本为准。备份保存在 `~/.minecompanion/backups/`。检测到 Java 进程时会暂停更新。

初装请参阅 [Fabric 安装说明](ingame-client.md)。不要将源码 JAR 放进实例。已经安装 0.1.2 后，日常使用只需以下步骤。

1. 进入 Minecraft 单人世界，按 Esc，选择「对局域网开放」并确认。启动器不会替你公开世界或开启作弊。
2. 双击 `MineCompanion.app`。确认底部的玩家和世界状态，点击「启动伙伴」。首次未找到模型时，按提示选择 GGUF 与 llama-server，保存后返回。
3. 看到「伙伴已加入世界」后回到游戏，关闭菜单或输入框，按 G 打开聊天，按 Y 快速输入。若按键无响应，请核对实例已加载 Mod，并检查 Minecraft 按键设置中的冲突。
4. 关闭面板保留任务。需要结束整个会话时点击启动器中的「停止伙伴」。日志页的「停止任务」只取消当前任务。

## 界面与交互

### 启动器

主页用一句话解释当前状态，中间只提供当前可执行的主要操作。底部保留模型、Minecraft 和主玩家。未进入世界、未开放局域网、多个实例、模型缺失、正在加载、加入世界及断线有独立提示。现有的世界发现、配置保存、钥匙串和服务管理继续工作。启动时不要求先单独测试模型。

![启动器准备完成，Qt 离屏截图，模拟世界数据](refresh/ready.png)

[未开放局域网](refresh/lan.png) · [模型配置](refresh/model.png) · [运行日志](refresh/log.png)

设置分为模型、游戏连接、伙伴人格、高级选项和客户端 Mod。运行日志可从主页或设置直接进入，支持按类型筛选、搜索和回到最新。输入密钥时使用密码框。在线测试和使用在线模型都可能产生费用。手动连接适用于多个世界、非集成服务器或无法确认玩家的情况。

### 游戏内面板

新用户先看到对话。老用户已保存的侧栏偏好继续生效。玩家消息用右侧气泡，伙伴回复用左侧头像和正文，聊天保留滚动、复制、协作请求、停止和继续任务。建议短句只填入输入框，确认后再发送。按「资料」展开任务、生命、饥饿、维度和坐标，切换到「背包」可查看装备、主副手和物品栏。面板宽度小于 490 个 Minecraft GUI 单位时，资料独占面板，按 Esc 可回到聊天。

G 和 Y 共用连接判断。服务已连接、伙伴加入世界和正在重连分开呈现。断线时点击连接或按 Enter，草稿保留在已打开的输入框中，恢复后需要主动发送。关闭面板不持久保存草稿。通常无需指定凭证，游戏内设置保留「手动连接」供排查。长消息按实际可用宽度换行，重复绘制时复用已测量的内容，切换布局重新测量。

![离线模拟预览，聊天与资料侧栏](refresh/chat-profile.png)

[欢迎界面](refresh/chat-empty.png) · [窄屏与断线草稿](refresh/chat-narrow.png)

**截图来源**　启动器图片由 Qt 实际控件离屏捕获，世界、玩家、日志、示例端口与路径使用测试数据。游戏面板图片由本地临时测试程序调用实际的 Java 面板与绘制方法输出，替代了游戏的绘图接口、字体、输入框和状态数据。图片标有 MOCK，不能证明 Minecraft 实机渲染、输入法或 LAN 联通性。

### 视觉资源

采用炭灰底色、低饱和草绿色操作按钮和有限的状态色。原创标记把聊天气泡、小方块和两只眼睛组成同一轮廓。林间空地只出现在主页，游戏面板以消息为主。

- [矢量标记](../../desktop/assets/companion.svg) 与 [林间插画](../../desktop/assets/clearing.svg) 由 `desktop/brand.py` 渲染。应用构建脚本生成 16 至 1024 像素的多尺寸 ICNS。
- [Fabric 图标](../../client-mod/src/main/resources/assets/minecompanion_client/icon.png) 由同一标记生成。游戏里保留在线皮肤头像，消息标识和无皮肤回退使用小尺寸方块图形。深浅主题均可用。

## 验证范围

本轮复跑使用隔离的临时配置和禁用真实钥匙串的测试环境。没有调用付费 API。

| 检查 | 结果 | 边界 |
| --- | --- | --- |
| Ruff 检查及格式 | 通过 | 全仓检查，7 个变更的 Python 文件格式检查 |
| pytest | 284 通过 | 包含 Qt 离屏窗口、导航、手动回退、日志筛选、钥匙串失败提示、品牌资源与已有启动回归 |
| Node.js | 38 通过 | Bridge 测试 |
| JDK 25 / Gradle | 25 通过，0 跳过，构建成功 | 包含 6 项新增界面测试、v1 契约、凭证、背包与真实 Python Client API 联调。该联调使用模拟模型和游戏 |
| macOS 开发版 | 严格签名校验通过 | 直接运行包内 Swift 入口，验证 Qt 子进程、独立锁、再次激活信号及正常退出。未做 Finder 双击与前台焦点目测 |
| 本地服务 | 停止、切换世界、关闭窗口 3 条路径通过 | 真实 Qwen3.5-4B Q4_K_M 本地服务和 Node Bridge，模拟世界状态与 TCP 监听端。检查重复点击、子进程、活动凭证与线程回收。未完成真实加入世界或对话 |
| Java 界面离线检查 | 通过 | 使用模拟绘制接口检查展开资料、复制、断线保留草稿、窄屏 Esc 返回和恢复后发送 |
| Prism 更新 | 临时实例通过 | 只读识别实际 26.1 / Loader 0.20.1 实例的 0.1.1 → 0.1.2。另在临时目录用两版真实 JAR 验证旧包备份、替换、哈希与其他文件不变。未写入真实实例 |

本次可安装产物位于 `client-mod/build/libs/minecompanion-client-0.1.2.jar`，SHA-256 为 `a331d29c21806f7da23f87eb28633af1fcc593e87aee82b4d7a5d4f7f34319ff`。已检查压缩包完整性、入口类、元数据与图标内容。

### 工程复验

在已有开发环境中执行以下命令。测试时每个进程均设置了外层超时，Python 为 190 秒，Node 为 90 秒，Gradle 为 290 秒，本地服务检查为 340 秒。Qt 使用离屏模式，测试配置与玩家配置分离。

```sh
ruff check .
ruff format --check tests/test_client_refresh.py desktop/app.py desktop/brand.py \
  desktop/appearance.py desktop/discovery.py desktop/launch_view.py scripts/build_app.py
MC_TEST_BRIDGE=1 QT_QPA_PLATFORM=offscreen MINECOMPANION_NO_KEYRING=1 python -m pytest -q -ra --tb=short -o faulthandler_timeout=18
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && JAVA_HOME="$(/usr/libexec/java_home -v 25)" ./gradlew --offline --no-daemon test --rerun build)
python -m scripts.build_app
codesign --verify --strict MineCompanion.app
python -m scripts.check_quick_launch
```

### 仍需在实机确认

本轮未启动真实 Minecraft。需在安装 0.1.2 后验证真实的世界发现、LAN 加入、G 和 Y 按键、中文输入法、游戏字体与材质包、物品提示、不同 GUI 缩放及任务交互。可参考[实机清单](ingame-client.md#6-真实-minecraft-lan-验收清单19-项)。应用沿用本地签名开发版，依赖工程目录、本机 Python、Node、模型和运行时。首次微软账号设备认证仍受原有登录流程限制。
