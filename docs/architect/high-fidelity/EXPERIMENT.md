# 巴黎圣母院实验记录与质量报告

**范围。** 目标为 2019 年 4 月火灾前、十九世纪改建后的巴黎圣母院主堂。
A 与 B 都由 Codex 读图、写构造程序、检查输出并修订。A 由独立上下文设计，
使用上游编译器。B 由主会话设计，直接使用本工程的稀疏几何和蓝图接口。
两条路径共用[事先约定的证据和测量口径](REFERENCE.md)、1.5 格/米、72 × 144 × 190 的 XYZ 外框、
西面朝 −Z、同一套离线相机和同一版本的施工接口。A 先完成，B 修订时已看过 A，
两组迭代次数和程序自由度不同。无随机分组、同算力预算或独立人类盲评。

## 先看同尺度

![两组旧版及 A、B 末版的斜视对照](views/compare-oblique.jpg)

[西立面同图](views/compare-west.jpg) · [西花窗局部](views/compare-rose.jpg) ·
[低层平面](views/compare-plan.jpg) · [中殿纵剖](views/compare-nave.jpg) ·
[逐项实景对照与残差](VISUAL.md)

| 设计 | 格数 | 独立探针 | 解释 |
| --- | ---: | ---: | --- |
| 旧几何 64 | 15,998 | 6/15 | 未达到分辨率门槛。旧工程自己的 8 项都通过。 |
| 旧几何 144 | 85,034 | 7/15 | 仅增加分辨率一项。三玫瑰、门券、王像带、内柱、拱顶和尖塔关系仍未通过。 |
| A3 原版 Workbench | 149,678 | 15/15 | 16 种材料。站位较清楚，含推测性室内陈设。 |
| B5 本地几何 | 130,722 | 15/15 | 17 种材料。横厅层次、门户、屋面较好，后殿与拱顶仍需修订。 |
| B5 关闭部分装饰 | 130,390 | 12/15 | 共改变 972 个位置，三面整色窗未通过。 |

相机使用 [Qt Scene](../../../desktop/architect_view.py) 对实体方块做正交投影。
方向光和凹部遮蔽是预览近似。没有用文生图或实景贴图代替蓝图。纵剖主动裁去一半，
单层平面只取一个高度，裁切边缘可能造成悬空观感。所有视图均为离线渲染，未冒充游戏截图。

| 视图 | A3 | B5 |
| --- | --- | --- |
| 外部 | [正面](views/workbench-west.jpg) · [侧面](views/workbench-side.jpg) · [背面](views/workbench-east.jpg) · [鸟瞰](views/workbench-aerial.jpg) | [正面](views/final-west.jpg) · [侧面](views/final-side.jpg) · [背面](views/final-east.jpg) · [鸟瞰](views/final-aerial.jpg) |
| 细节 | [三门](views/workbench-portals.jpg) · [玫瑰](views/workbench-rose.jpg) · [飞扶](views/workbench-flyers.jpg) · [后殿](views/workbench-apse.jpg) | [三门](views/final-portals.jpg) · [玫瑰](views/final-rose.jpg) · [飞扶](views/final-flyers.jpg) · [后殿](views/final-apse.jpg) |
| 内部 | [平面](views/workbench-plan.jpg) · [纵剖](views/workbench-nave.jpg) | [平面](views/final-plan.jpg) · [纵剖](views/final-nave.jpg) |

## 实验顺序和可复查输入

1. 核对 Git、工程约束、既有负责范围、原有资料与源码。保留首轮标签。静态复读 [Workbench 固定修订](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77)。
   通过网页检索核对[教堂尺寸](https://www.notredamedeparis.fr/en/understand/architecture/plans/)、[建筑外部](https://www.notredamedeparis.fr/comprendre/architecture/facades-architecture-exterieure/)、
   [中殿和回廊](https://www.notredamedeparis.fr/comprendre/architecture/larchitecture-interieure/)与[尖塔](https://www.notredamedeparis.fr/comprendre/architecture/la-fleche/)。
   直接访问部分官网页面返回 403，保留可读取的索引内容与来源，不把未读全文写成测绘。
   使用 Commons、馆藏页和本地受检图片对照。[参照文件](REFERENCE.md)给出尺度推算、来源适用年代和冲突。
2. 独立评测角色先写口径，提交 `dcac55a`。评测实现只读稀疏蓝图，代码在 `900ddcf`，
   有合成正反例。开发实现时评测者未查看生成器或结果，后续才打开产物作视觉检查。
   设计者知道目标口径，B 迭代使用检查反馈。因此高通过数不能当成未见样本泛化成绩。
3. A 运行原版 `run-build.mjs` 与 Lodestone，见[原版实验](WORKBENCH_A.md)、
   [构造程序及两个差异](a/RECIPE.md)、[审核与工具输入](a/REVIEW.md)。
   用本地 `formats.decode` 解码三份 NBT，分别与导出时保存的原始坐标字典逐项比较，材料和位置全部相同。
   未将上游程序接入真实游戏。施工时使用本地 NBT 导入路径。
4. B 只复制本工程公开 Python 包、Architect 子包及 26.1 的 blocks.json 到临时只读目录。
   以清空环境的 macOS Seatbelt 子进程执行设计试验。规则默认拒绝，仅允许指定 Python 解释器、
   系统库、隔离的 Python 环境、临时源码及必要的元数据读取。没有网络、写入或派生子进程权限。
   通过标准输入提供实验入口，外部进程接收标准输出并保存惰性蓝图。首次加载遇到动态库读取失败，
   修正根目录元数据许可后复测。五个负例分别读取仓库 README、写探针文件、连接环回端口、
   派生系统命令和派生解释器，全部返回 EPERM。限 CPU 45 秒、文件描述符 128 个，
   未将不支持的地址空间限制当成生效。应用不依赖此试验环境，审查后的固定源码随工程交付，
   产品模型接口只接受经过结构校验的 JSON。
5. 在同一隔离环境对旧 `reconstruct` 运行 64 和 144 格输入扰动，对 B 依次调用
   `identify → Elevation.paris → Layout.solve → Cathedral.construct → Blueprint.pack`。
   用 `components` 输出断开组大小、代表点与材料。用 `assess` 提取实占三视图和切片。
   初稿至三稿查看西面、斜视和后殿，打开历史平面及南侧、东端照片。
   之后以两格净空的地面搜索从交叉厅复查各门。最后对 120–192 格逐高生成并留存[摘要](resolution.json)。
6. 本地受审查的 [benchmark_notre_dame.py](../../../scripts/benchmark_notre_dame.py)
   重建两组旧几何、B5 和消融，读取 A1–A3、B1–B4 文件，核对 B5 摘要。固定镜头输出 77 张 JPEG，
   [结果 JSON](views/benchmark.json)含所有蓝图版本、材料计数、差异、两套评分及相机。
   定向测试还验证过 UI 选中西窗构件 2,648 格，换材预估与实际均为 184 格。
   [面板实图](component-inspector.png)来自离屏 Qt 和模拟控制器。
7. 三次进入全新受限 26.1 临时世界，分别验证 A3、B4、B5，见下表。退出客户端，检查 Gradle 正常结束。
   提交的是可公开的程序、蓝图、图像、数值和调用记录。原始终端日志、访问凭据、存档和玩家信息留在本地。

### B 的生成程序和改动

| 提交 / 蓝图 | 输出格数 | 相邻版本变化格 | 检查后做出的设计决策 |
| --- | ---: | ---: | --- |
| `6809d11` [B1](blueprints/iteration-1.json) | 124,788 | — | 47 个六邻接分组，112 格脱离基底。西宽中位约 48 米，飞扶下留空不足。 |
| `b7901a0` [B2](blueprints/iteration-2.json) | 123,090 | 22,752 | 窗棂有背衬，重算立面净宽和侧向突出量，修尖券与悬拱曲线。只余一个连通分组，侧面上层缺少小玫瑰。 |
| `b61da97` [B3](blueprints/iteration-3.json) | 124,504 | 2,860 | 增补横厅山墙小圆饰、门上尖饰、后殿分格和钟塔檐部。低层切片暴露两侧门厅被堵。 |
| `f191783` [B4](blueprints/iteration-4.json) | 124,326 | 506 | 塔楼侧面和后墙开券。可达位置从 9,578 到 10,272。另修 166、178、185、191 高度出现的孤立饰带。 |
| `ca5d9c6` [B5](blueprints/final.json) | 130,722 | 6,616 | 加强交叉部拱肋、补上中殿拱面和侧堂隔墙。可达 10,232/10,334 个候选，三门、唱诗席与后回廊抽查点相连。 |

程序由 [atelier.py](../../../companion/architect/atelier.py) 存储量测标高、共享站位、支撑依赖和最后写入构件，
[gothic.py](../../../companion/architect/gothic.py) 按开间、曲线和截面构造。[数值方案](design.json)
含 14 个任务的顺序、边界、依赖和材料统计。运行时另存列游程压缩的选择掩码。
蓝图归档只用于历史复核，生产生成器没有读取这些坐标文件。可用
`git diff b7901a0 b61da97 -- companion/architect/gothic.py` 等命令复查具体修改。

### 复现入口

已审查固定版本的离线复测不连接网络、模型或游戏。从项目根目录运行以下命令，目录指向独立输出位置。

```sh
export QT_QPA_PLATFORM=offscreen MINECOMPANION_NO_KEYRING=1
export MINECOMPANION_HOME="$(mktemp -d)"
python -m scripts.benchmark_notre_dame --output "$MINECOMPANION_HOME/check"
python -m pytest -q tests/test_architect_{benchmark,precision,reference_audit,surfaces}.py
```

以下是隔离试验的调用内容摘要，省略机器路径。标准输入先限制资源，再从只读源码目录导入。
每份蓝图单独调用。高度扫描分 120–138、139–157、158–176、177–192 四次运行。

```python
import json
from companion.architect.atelier import Elevation, Layout
from companion.architect.gothic import Cathedral
from companion.architect.landmarks import identify

ref = identify("巴黎圣母院")
layout = Layout.solve(ref, 144, Elevation.paris(ref))
bp, meta = Cathedral(layout, ornate=True).construct(ref.name)
print(json.dumps(bp.pack(), separators=(",", ":")))
```

## 游戏施工另册

本机 Fabric Loader 0.20.1、Minecraft Java 26.1、配套 Mod 0.1.14，集成服务器三次均从
同种子超平坦、创造、和平、无生成结构的全新临时存档启动。临时测试入口只负责创建和退出，
未使用聊天、管理员指令或服务器端替代品生成建筑。运行目录与个人实例隔开，
客户端进程禁止外网及访问个人游戏目录。Mod JAR 的 SHA-256 为
`5ac67bec9ba41bcb832a226c21323af966a20c050a76df2df772dc614c140417`。

先以离线 Gradle `runClient` 启动，检查会话锁及独立的 MineCompanion 数据目录。
通过 QtTest 操作真实 Window 和 ApplicationController。A 选择原版 NBT，B 使用地标名称和 144 格高度。
每次勘测 66,049 列，核对实际蓝图与归档方块映射、计划数量、世界高度、可写状态和预览。
测试程序分别点击施工、回滚的确认按钮。实际路径为 `place → locate → read → run → execute`，
每批至多 256 格。施工后核对目标与照明，回滚只撤回属于该计划且状态相符的格子。
原始计时来自执行器，不含客户端启动、选址、预览或确认前等待。

| 实机 | 施工核对 / 差异 | 回滚核对 / 差异 | 施工 / 回滚秒 | 地表变化，施工后 / 回滚后 |
| --- | ---: | ---: | ---: | ---: |
| A3 | 149,678 / 0 | 149,678 / 0 | 7.823 / 6.876 | 1,126 / 2,157 |
| B4 | 124,326 / 0 | 124,326 / 0 | 8.501 / 8.250 | 1,147 / 2,203 |
| B5 | 130,722 / 0 | 130,722 / 0 | 12.942 / 6.961 | 1,433 / 2,361 |

[脱敏结果](verification.json)。A 在导入后按导入文件名和方法计算新的版本摘要，和离线解码的显示名不同，
已核对实际方块和外框。A 用通用导入流程核对施工，补充的 B 地面约定不作为 A 导入审批。
三次施工与撤回的本地批次记录分别为 585、486、511 对，意图与提交条数逐批对应。
三次地表变化相对原地面分别统计，不能相加。检查临时档案确认全部为草方块转为泥土，
回滚未将这些非目标恢复成世界快照。B5 对 31,282 个实际照明采样点的平均方块光为 0，
天空光均值 7.35，夜间可用性仍差。A3 设有推测性的灯具，平均方块光 1.76。
本次没有验证 LAN、个人账号、复杂自然场地或第三方领地插件。
