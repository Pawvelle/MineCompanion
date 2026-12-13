# v0.1.0 发布记录

2026-12-13 · 首个公开源码版本 · [安装](../README.md) · [真人验收步骤](client/acceptance.md)

应用、Python 项目和 Node Bridge 的公开版本为 0.1.0，macOS 内部构建号从 305 递增到 306。Fabric Mod 保持 0.1.14，与本机 API v1 兼容。旧文档里的 Phase、v2、v3 和 Quick Launch 3.0.1 是研发阶段。安装应用不需要降级 Mod。

## 范围与历史

从开发验收点 `3e62758` 整合。原 main 为 `0dd4be5`。发布前核对的开发分支均由验收点可达。保留[早期 LAN 测试](VALIDATION.md)、[资源规划](agent-v3/resource-planning.md)、[源码研究](agent-v3/runtime-research.md)、[具身运行时](agent-v3/embodied-runtime.md)、[认知评测](agent-v3/situated-evaluation.md)和[接口契约](../contracts/)。原始实验成绩与本轮结果分别记录。

## 本轮复查

环境为 Apple Silicon macOS，Python 3.12.16、Node.js 22.23.5、JDK 25、Minecraft 26.1、Fabric Loader 0.20.1、Fabric API 0.145.1+26.1。命令从工程根目录执行，Java 命令在 `client-mod/` 中执行。

| 检查 | 本轮结果 | 外层限时 |
|---|---|---|
| `ruff check .`、变更 Python 文件的 `ruff format --check` | 通过 | 30 秒 |
| `MC_TEST_BRIDGE=1 python -m pytest -q -ra --tb=short` | 修复前 362，新增回归后 363 项通过 | 200 秒 |
| `node --test --test-timeout=15000 tests/node/*.test.cjs` | 40 项通过 | 95 秒 |
| `./gradlew --offline --no-daemon build --rerun-tasks` | 34 项通过，生成 JAR | 165 秒 |
| `python -m scripts.check_local_model` | 本机 Qwen3.5-4B Q4_K_M、Mock Bridge，首次 6/7，修复后 7/7 | 160 秒 |
| `python -m scripts.check_quick_launch` | 模拟游戏与发现状态，实际启动推理进程及 Bridge。停止、切换世界和关闭窗口均通过 | 100 秒 |
| `python scripts/build_app.py` | 生成本地签名的开发版应用。macOS 系统入口启动成功，再次打开沿用同一个进程，退出释放锁 | 150 秒 |

未跳过工程测试。Mod 与已安装实例的 JAR 逐字节一致，SHA-256 为 `5c6a8d13d3e25c38b73771b243203eacd3e18c518d1735d693f9ac7e14946545`。应用依赖工程目录与本机环境，未做独立安装包或公证分发。

### 跟随回归

首次在「继续跟着我」时只收到口头答复，实际没有提交跟随动作。检查发现这句话也进入了长期印象分类。用相同的前五轮回放，对照三组种子，启用分类时一组没有选择工具，关闭时三组均选中跟随，但有一组生成了多余字段。只统计工具选择无法代表动作成功。

本次仅收窄印象候选。如果唯一的第一人称线索是句末的「我」，跳过额外的分类。新增测试覆盖这类请求和仍应进入判断的共同往事。原七场景的回复、提交、取消与动作状态断言保持不变。复测通过不保证小模型每次都能执行正确动作，这项保守判断也可能漏记部分间接偏好。

### 游戏与模型边界

使用独立的临时 Fabric 驱动在本机回环地址启动真实 Minecraft 集成服务器，未向局域网广播，未载入玩家存档。每个游戏进程有 100 秒看门狗，单轮外层限时 145 秒。自动驱动通过游戏键盘处理器触发 G / Y，经聊天面板发送中文和回车。三次启动共完成 10 次往返，使用实际 Python、Mineflayer 与本地 Qwen。

- 首次三句闲聊生成三条原话记录，分别为喜好、习惯及共同往事。
- 重开存档后直接回顾三条都正确，换个问法追问日落地点，回答「雪山」。
- 另一存档保留偏好和习惯，未带入旧往事。点「停止伙伴」后游戏继续运行，皮肤绑定及活动凭证均移除。

模型曾错误声称使用床能快速恢复生命与饥饿值，也自行补充了晚霞色彩。静止跟随时有位置未变化提示，离线测试账号出现 Realms 授权警告。三者均未阻断本次连接。未验收实体按键与输入法、真实玩家 LAN、长时间游玩、复杂地形采集、微软账号联机、其他系统或付费在线模型。自动记忆与本地明文存储的边界见[记忆说明](client/memory.md)。
