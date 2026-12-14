# 01 · 巴黎圣母院 · Notre-Dame de Paris

![Notre-Dame de Paris · 实机摄影](../images/01-1.jpg)

Sponge v3　[body](blueprints/body.schem)　·　[材料](blueprints/materials.json)　·　[竣工验收](acceptance.json)　·　[重放与影集](../README.md)

哥特式地标复刻，表现十九世纪改建后、2019 年火灾前的主堂。双塔之间留出西立面中轴，
十个开间沿中殿推进，飞扶壁连接外侧支墩，深色屋脊在交叉厅汇入尖塔。

| 原件 | B5 · 144 格版 |
| --- | --- |
| 宽 × 高 × 深 | 72 × 144 × 190 格，统一比例 1.5 格／米 |
| 主体 | 130,722 格，17 种材料，14 个具名构件 |
| 来源 | 既有 Codex 开发会话直接编写构件程序。原模型 ID 未记载。本次通过 MineCompanion 离线重放 |
| 引擎 | Architect 随仓库提交 `00b8aca`，地标专用 Python 构造程序，Minecraft Java 26.1，DataVersion 4786 |
| 进度 | B5-L1 + S1 已获单次授权并实建。三轮目标核对无偏差，展示世界保留，原片本地保留，精选照片见作品集 |

## 实建与恢复

[验收数据](acceptance.json)记录当前展示世界的真实结果。2026-12-14 使用 Minecraft Java 26.1、
Fabric 和配套 0.1.14 客户端，经工作台执行。选定的 B5-L1 有 19 种主体材料，
其中包含 304 格萤石和 82 格海晶灯。下表以外的 B5 原始设计和导入链接仅用于历史对照。

| 核对项目 | 结果 |
| --- | --- |
| 施工及游戏回读 | 567 批，共 145,066 格变更，含 145,063 格实体与 3 格空气，差异 0 |
| 首层可达区域 | 10,232 个站位的两格净空全部通过。中殿实测 1,088 点的平均方块光为 9.29 |
| 西门实走 | 备份恢复后，使用实际客户端测试玩家逐列前进。关闭飞行和自动跳跃，十列均登顶，另有两条路径走进中殿 |
| 再次回读 | 摄影后及独立备份恢复后各核对全部施工目标，均与合成蓝图一致 |
| 地面变化 | 施工刚结束有 230 处草方块变成泥土，摄影后为 2,528 处。均在直接编辑集合外，统计随世界运行变化 |
| 施工后备份 | 493 个世界文件哈希一致，加载后再次检查。原生项目恢复了 14 个构件和施工凭据，未沿用权限 |
| 摄影 | 47 张正式实例原片、22 张恢复副本原片及 3 张实走截图。无额外光影或材质包 |

## 打开与复核

[原生 Blueprint](../../../docs/architect/high-fidelity/blueprints/final.json) ·
[Java NBT](../../../docs/architect/high-fidelity/blueprints/paris-144.nbt) ·
[Sponge v3](../../../docs/architect/high-fidelity/blueprints/paris-144.schem) ·
[材料和文件摘要](verification.json) · [五轮程序与内容摘要](programs.json)

在双模式开发版选择「创造建筑 → 离线设计」，关闭联网查资料和自动勘测。可直接导入 NBT 或
Schematic。需要完整构件索引时选择「复刻地标 → 巴黎圣母院」，高度设为 144。独立几何文件不携带
施工许可。原生 JSON 通过 Blueprint 接口读取。

在仓库根目录使用项目的 Python 3.12 环境运行以下离线检查，输出可与 `verification.json` 比对。

```sh
PYTHONPATH=. python showcase/architecture/notre-dame/verify.py
shasum -a 256 -c showcase/architecture/SHA256SUMS
```

脚本读取 B1 至 B5 原生蓝图，核对历史摘要与材料。随后用临时档案导入、重开并重新导出两种交换格式，
逐格比对 B5。最后重放 B5 构件程序，检查 14 组选择掩码无重叠且覆盖全体，并解码 78 张历史图像。
五轮历史源代码的独立重放结果另见 `programs.json`。

## 审核要点

[西立面](../../../docs/architect/high-fidelity/views/final-west.jpg) ·
[飞扶壁](../../../docs/architect/high-fidelity/views/final-flyers.jpg) ·
[后殿](../../../docs/architect/high-fidelity/views/final-apse.jpg) ·
[中殿纵剖](../../../docs/architect/high-fidelity/views/final-nave.jpg) ·
[鸟瞰](../../../docs/architect/high-fidelity/views/final-aerial.jpg)

- 复核通过 15 项几何探针。按两格净空和同层通行假设，三门连通交叉厅、唱诗席和后回廊。
  玫瑰窗、雕像和后殿小堂仍有简化。原件无自发光方块，已选版本增加了嵌入式照明。
- 现场方案 S1 保留 B5-L1 的朝向、主体、照明和全部 13,976 格地基。西门入口新增 350 格，
  加上旧入口保留作支撑的 15 格，共 305 格石砖和 60 格石砖楼梯。另清除 3 格植被。
  合计变更 145,066 格，758 格受影响植被已计入，其中 755 格换成实体方块。没有浅挖。
- [入口程序](west_steps.py)读取已勘测的旧计划及实时地表，仅返回新提案。10 格宽入口以
  两列门心柱中间为轴，分两段各升三格，中间留两格深平台。十列逐列检查踏面高度，
  每次升高最多半格，入口上方检查三格净空。恢复实走验证通过。
- 2026-12-14 新复勘覆盖 66,049 列，无缓存。145,066 个目标、12,170 个支撑点和 306 个净空
  与悬空检查点全部匹配。实际 567 批。施工前世界备份在独立实例恢复后，复现相同合成蓝图。
  本次授权已执行。原版、照明版和入口设计分别归档，现场授权与私有世界信息不对外发布。
- [过去的 144 格施工试验](../../../docs/architect/high-fidelity/verification.json)已经撤回。
  [既有自然地形照片](../../../docs/architect/SHOWCASE.md)使用高 120 格、92,458 格的另一个版本。

## 设计来源

[测量依据与图片归属](../../../docs/architect/high-fidelity/REFERENCE.md) ·
[设计迭代](../../../docs/architect/high-fidelity/EXPERIMENT.md) ·
[逐项视觉评估](../../../docs/architect/high-fidelity/VISUAL.md) ·
[构件参数](../../../docs/architect/high-fidelity/design.json) ·
[标高与归属](../../../companion/architect/atelier.py) ·
[教堂构造程序](../../../companion/architect/gothic.py) ·
[重放入口](../../../companion/architect/precision.py)

保留项目 [MIT 许可](../../../LICENSE)与[第三方声明](../../../docs/THIRD_PARTY_NOTICES.md)。
参考照片仅提供链接和归属。原片、私有任务与世界数据不随本目录公开。

## 已选照明版 B5-L1

用户已在同机位对比后选定照明方案，原版保留。[程序](lighting.py)只接受 B5 的固定内容版本。
它在中殿柱列、侧廊、回廊、门洞和钟楼等处嵌入 304 格萤石，在拱顶与高窗等处使用 82 格海晶灯。
共替换 386 格，约占主体的 0.30%。主体尺寸、占用坐标、14 个构件的选区和首层可达性保持不变。
原版与照明版在旧入口条件下预览范围相同。此次 S1 仅调整入口，合成范围向西延长四格。

在仓库根目录运行以下命令，目标目录必须尚未创建。命令输出独立原生蓝图、完整构件数据、
逐格材料差异、NBT 和 Sponge v3 文件，同时验证导出结果。不覆盖原件。

```sh
PYTHONPATH=. python showcase/architecture/notre-dame/lighting.py .local/paris-b5-l1
```

[灯位分布与离线估算](lighting-review.json)使用六邻接距离估算方块光。每个光源初值 15，
穿过空气每格减一，其余实体不透光，多个光源取最大值。忽略天空光和真实材质，在首层局部
Y=2 采样。数值用于版本间比较。实测数据见[本轮验收](acceptance.json)。
