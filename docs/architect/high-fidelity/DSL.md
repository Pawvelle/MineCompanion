# 声明式建筑配方与模型修订

## 从配方到蓝图

[原型的 Recipe API](https://github.com/richard20061103-gif/minecraft-architecture-workbench/blob/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77/skills/minecraft-architecture/references/recipe-api.md) 允许作者用 JavaScript 组合绘制、填充和逐格操作。此前的自由设计可以执行 12 类静态几何、布尔运算和简单阵列。它缺少局部坐标系、同级定位和构件身份，模型每次改动一个窗洞都需要重发整份配方。离线关键词入口只有三类房屋。原有 `measure` 只返回尺寸、方块数与用料。这些限制会妨碍复杂立面的设计与复查，单靠源码无法推断不同模型的质量差距。

新版保留旧入口，允许模型自行选择构件、拓扑关系、材料、尺寸与布尔顺序。[编译器](../../../companion/architect/design.py) 只接收数据。局部作用域参考 [CityEngine CGA](https://doc.arcgis.com/en/cityengine/latest/cga/cityengine-cga-introduction.htm)，同一声明复用于多个实例的方式参考 [OpenUSD](https://openusd.org/release/glossary.html#instanceable)。未引入这两个运行时。构件名不触发特定建筑生成器，模型无权执行脚本、访问文件、检索外部地址、授权施工或控制游戏。

## 可重放的三联窗实验

以下是 [HTTP 模拟测试](../../../tests/test_architect_assembly_model.py) 的第一次 `measure` 参数。直接调用 `compile_recipe` 或从离线 JSON 入口试用时只取 `parts` 字段和它的数组。

```json
{
  "parts": [
    {"id":"bay","shape":"group","at":[0,0,0],"size":[15,22,2],"repeat":3,"offset":[17,0,0]},
    {"id":"window","parent":"bay","shape":"tracery","material":"smooth_quartz",
     "at":[0,6,0],"size":[15,15,1],"spokes":8},
    {"id":"back","parent":"bay","relative_to":"window","socket":"back",
     "shape":"box","material":"glass","at":[0,0,0],"size":[15,15,1]}
  ],
  "focus":"window","view":"front","max_size":[46,23,3]
}
```

首次结果包含 `violations=["max_size"]`。第二次 `measure` 用实际返回值引用当前草稿，修改开间间距与辐条数，并从侧面复核单个窗框。

```json
{
  "revision":"eda32b8874e30904413d97c6",
  "patch":[{"id":"bay","offset":[15,0,0]},{"id":"window","spokes":12}],
  "view":"side","focus":"window"
}
```

| 本地编译结果 | 初稿 | 修订 |
|---|---:|---:|
| 蓝图宽 × 高 × 深 | 49 × 21 × 2 | 45 × 21 × 2 |
| 方块 | 1,035 | 1,071 |
| 面连通分量 | 3 | 1 |
| 声明体积工作量 | 1,350 | 1,350 |
| 超限项 | max_size | 无 |

本轮新增、移除或替换共 396 个位置。最终回复可直接用 `{"revision":"a4d4956fa9f20b44b5cd84d4"}`。修订请求的紧凑 JSON 为 139 字节，完整新版配方为 348 字节，最终引用为 39 字节。此比较仅含相应 JSON 对象。服务端还会接收工具定义、上下文、历史及工具反馈，字节数不能替代实际 Token 或账单。

实验通过预先编写的响应驱动本地编译，在 Chat、Responses 两条协议上执行同一流程。窗花尺寸、改动及顺序均来自测试用例。这里没有真实模型推理、外部收费请求、插件或 LAN 施工，也没有因此确认建筑的史实还原度。例中的最低实体位于 Y=6，单个连通分量不保证着地。

## 空间语义

- 每项要求 `shape`、`at`、`size`。整数顺序为 X、Y、Z，Y 向上，正面朝 −Z。声明尺寸为旋转前的局部宽高深。蓝图尺寸按各轴最大已占坐标加一计算，包含原点至最低已占坐标之间的留空。
- `id` 可选，限 1–32 位，ASCII 字母开头，后接字母、数字、下划线或短横线。具名项全局唯一。`group` 需要 ID，由子项声明材料。`parent` 必须是已声明的组。子项须落在父组声明盒内。组内先按同级声明顺序完成布尔运算，整组再以该组在其上级的声明次序参与合成。
- `relative_to` 只能引用已有的同级构件。`socket` 默认为 `origin`，取参考阵列包围盒的最小角。`left/right`、`bottom/top`、`front/back` 沿相应轴放置在紧邻面，其他轴起点沿用最小角。`center` 令双方阵列的盒中心对齐，半格向下取整。`at` 在锚点基础上偏移。
- 先执行 `mirror` 沿 X 镜像，再以 `turns` 次应用 `(x,z) → (深度−1−z,x)`，最后用 `repeat` 和 `offset` 在父坐标系内平移副本。`when` 可选 `always/even/odd`，从 0 计数。`add` 覆写，`subtract` 仅移除同级已生成的蓝图方块，`intersect` 仅保留与当前副本并集重叠的已有方块。省略位置在游戏中仍表示保留。
- 硬限制包括 1–256 个声明、最多 6 层（含叶子）、每项 1–64 次重复、各轴 0–511、最终蓝图 1–250,000 个实体方块、包围盒最多 1,200 万格。每个叶子的工作量为声明体积乘以重复数再乘有效祖先副本数，叶子被跳过的重复也计费。总计上限 200 万。工具禁止任意代码与未知字段，叶子材料来自 `palette`。

## 新增几何

[曲线实现](../../../companion/architect/curves.py) 使用局部整数点，可被其他受信任的建筑规划器直接复用。[SVG 路径规范](https://www.w3.org/TR/SVG2/paths.html) 说明二次与三次贝塞尔的控制点语义。此处逐段补齐体素之间的面连接，未引入 SVG 解释器。

| 形状 | 参数及适用场景 | 近似边界 |
|---|---|---|
| `line` | `points` 指定两个局部 XYZ 点 | 跨面补点的直线可呈阶梯 |
| `bezier` | 三或四个局部点，含首尾点，可构造空间拱肋与曲线边缘 | 固定单格截面，控制点须在声明盒内 |
| `ogive` | XY 平面双圆心尖拱，宽至少 3，矢高为声明高度减 1，沿 Z 拉伸 | 矢高不足半跨时用椭圆，`thickness` 为离散厚度 |
| `vault` | 取两个正交拱面较高处并补齐相邻阶差，适合交叉拱顶 | 不含独立装饰肋，可用曲线叠加 |
| `tracery` | XY 平面正方形，直径至少 5，`spokes` 为 3–48，沿 Z 拉伸 | 较大直径增加内圈与瓣环，低分辨率可能并线，需复核开孔 |
| `surface` | 局部三角面片给三点，双线性曲面给四个沿周界排列的角点。按扭转量细分，再用本地网格裁剪器栅格化 | 三点不能共线，四点按各三角形面积绝对值之和选取主投影，轮廓须严格凸。单元内理想线性插值偏差界 0.25 格，栅格化后另有离散误差。各面按长宽最大两轴乘积、至少 64 计费，累计上限 25 万 |

旧形状仍为 `box/wall/cylinder/sphere/dome/cone/pyramid/gable/arch/stair/frustum/lattice`。可用局部布尔运算开洞并另置玻璃。当前配方没有任意三角网格、任意角度旋转、连续实体求交或通用约束求解器。单个实例需差异化时可拆开该阵列，单独声明变体。

## 检查、修订与安全边界

[草稿管理器](../../../companion/architect/assembly.py) 每个生成请求只保留一个有效草稿。`revision` 取配方与测量约束的规范化 JSON 的 SHA‑256 前 24 位十六进制，供当前请求校验版本。它没有施工权限，也不能跨请求取回数据。

- 不传 `revision` 即用完整 `parts` 新建草稿。带版本可用 `view`、`focus` 单独复查，用 `patch` 按 ID 合并字段，用 `drop` 删除 ID，用 `parts` 追加。每次至多修改 32 项、删除 32 项。删除后悬空的引用会被拒绝。无效尝试保留当前草稿，返回受限错误和可继续使用的版本。
- 反馈包含尺寸、材料分布、方块数、工作量、变化位置数、面连通分量及未连到最低实体层的格数。`max_size/max_blocks/max_components` 是设计方的可选诊断目标，修订沿用旧目标，亦可显式更新。`violations` 仅报告违反的目标。这些检查不能证明立面还原度、建筑力学或真实地形安全。
- `nodes` 默认返回前 8 个已放置的具名声明，也可用 `focus` 指定一项。`copies` 含祖先阵列副本。`bounds` 包括所有副本及中间空隙，`first` 是首个有效副本在蓝图中的声明盒，含首尾坐标。布尔裁剪和后续覆写都可能改变盒内最终方块。
- `front/back/side/top` 分别从 −Z、+Z、+X、+Y 正交观察。`focus` 按首个副本的声明盒裁剪，保留盒内其他最终可见材料。投影最多 32 列、20 行。`stride` 表示每像素合并的边长，`#` 为一般方块、`G` 为玻璃、`*` 为灯、空格表示该区域没有方块。近表面会遮蔽后方结构。投影只用于快速复查轮廓，细节仍需高分辨率渲染和独立参考。
- Python 集成先调用 `spec2 = patch_recipe(spec, [{"id":"roof","material":"gold_block"}])`，再调用 `bp, summary = compile_overview(name, spec2)` 完成完整编译。前者不改输入，后者提供完整组件目录与正侧顶投影。需要背面或局部时使用 `projection(compile_assembly(name, spec2), "back", "roof")`。编辑后应按新蓝图重审与授权。已整体旋转或镜像的独立蓝图须单独处理坐标映射。

## 带资料设计与跨请求续改

调用方可向 `generate(..., reference=ref, prior=spec)` 独立选传两个关键字。传入前仍需用户确认本次数据范围与预算。省略两者时，模型只收到原有需求、允许的参考图、设计提示和工具定义。它不会自动取回历史项目或上传场地数据。

1. **资料。** [摘要构建器](../../../companion/architect/briefing.py) 按名称、类别、三轴尺寸、来源重新匹配本地目录，使用目录原文，忽略档案中可能被修改的描述。无来源的手工尺寸只传匿名 XYZ 和未核实标记。无法匹配的带来源记录、无效配方在发请求前拒绝。资料放在用户消息的独立 JSON 段，链接仅标识出处，工具没有外部访问能力。
2. **尺度。** 巴黎记录沿用[冻结的 ND-West-1 协议](REFERENCE.md)，包含火灾前时点、[公布尺寸](https://www.notredamedeparis.fr/en/understand/architecture/plans/)、[西立面](https://www.notredamedeparis.fr/en/understand/architecture/the-western-facade/)、[飞扶壁](https://www.notredamedeparis.fr/comprendre/architecture/facades-architecture-exterieure/)、[内部](https://www.notredamedeparis.fr/comprendre/architecture/larchitecture-interieure/)、[彩窗](https://www.notredamedeparis.fr/en/understand/architecture/the-stained-glass-windows/)和[尖塔](https://www.notredamedeparis.fr/comprendre/architecture/la-fleche/)，另列读图估计与冲突。模型收到的 `whole_if_full` 按当前高度等比换算宽深，报告目标 XYZ 和实际减目标的 XZ 偏差。这个提示适用于完整建筑。三联窗之类的片段、带额外地坪或留白的蓝图都需要单独解释，不能按总体偏差打分。
3. **续改。** 传入项目的 `meta["recipe"]` 即可。调用方从当前档案重建请求内草稿，无需上传之前的对话。匿名声明自动分配无冲突的 `part_N`。首轮仅发当前版本、尺寸、工作量、方块与连通统计、全部 ID、最多 8 项抽样和一张投影。若需求中提到确切 ID，优先展示该构件。用 `measure` 带当前 `revision` 与 `focus` 可再取一项完整局部声明和其他方向的投影。模型只能引用当前版本继续修订并最终返回版本，直接重发替代配方会被拒绝。用户可在下一次授权时选择另一个已保存的配方重新开始。
4. **记录与预算。** 初始配方在本地测量一次，不占模型调用与工具次数，计入最近 6 次测量摘要。统计可含公开资料摘要的 SHA‑256、初始版本和附加 JSON 的 UTF‑8 字节数。资料、构件摘要及后续查询结果全部参与请求预算估算。实际测试中巴黎资料 JSON 为 1,757 字节，三个既有离线房屋的旧配方摘要约 1.5–1.6 KiB。合成的 256 项长 ID 配方仍保留完整索引，初始摘要在 12 KiB 内。已知限制包括抽样构件可能遗漏关键关系、投影分辨率有限、续改保留配方但不自动继承上次的临时测量目标。

## 低成本模型验证计划

[模型客户端](../../../companion/architect/model.py) 延续单独的建筑模型配置、模型目录检查、显式预算、限速和本地校验。默认 DeepSeek，预算为零。可改服务商、模型 ID、协议、推理强度、单价、调用次数与输出上限。两种协议均仅暴露 `palette` 与 `measure`，最终配方仍在本地完整编译。一次请求默认最多 4 轮、硬上限 6 轮。每轮最多 4 个工具调用，每请求合计最多 6 个。使用记录至多包含 6 份紧凑测量摘要，省去原始需求、图片、构件名和投影。模型对话仍受上下文上限限制。

获得单独费用授权后再固定同一资料包、建筑尺度、任务和工具预算，对比直接输出、先测量再修订、不同模型使用同一协议三类结果。分别记录无效配方比例、改动范围、独立几何误差、人工盲评、耗时、输入输出与缓存用量。另以同一已验证配方绕开模型测试编译器，以区分模型规划错误与几何误差。优先尝试单个开间或立面的小任务，按版本复查与修改，确认有效后再扩大任务。模拟通过不能证明供应商支持或模型质量。

## 回归

运行 `python -m pytest -q tests/test_architect_assembly*.py tests/test_architect_blueprint.py tests/test_architect_model.py`。[构件测试](../../../tests/test_architect_assembly.py) 覆盖端点、轮廓、旋转、层次约束、局部布尔、失效修订、投影和旧几何。三个离线房屋增加构件 ID 后，蓝图摘要与[原验证记录](../evidence/verification.json) 相符。仅更换 `roof` 为金块时，日式别墅、现代博物馆和哥特教堂分别变化 644、391 和 1,604 格，全部位于相应屋顶声明盒内。
