# 建筑工具协议与 Python 绘图 SDK

[工具服务](../../companion/architect/tools.py) 为一次设计会话持有独立的草稿、场地快照、
构件目录、渲染和提交结果。官方 App Server 动态工具调用绑定到该实例的 `call` 方法。
模型没有文件路径参数、游戏客户端、施工批准工具或可监听的 HTTP 端口。
日常使用只需在 App 查看蓝图、提出修改和审核场地。

**能力边界**　当前实现选择跨平台的可信编译器路径。绘图语言采用受限 Python 语法。
它可以定义函数、按数学公式计算坐标、组合几何、绘制任意逐格细节和反复修订。
它无法运行通用 Python 文件或 JavaScript，也不提供第三方包、终端或网络。
这里没有依赖开发机 Python 可执行文件的运行步骤。

## 入口与数据流

| 入口 | 实际能力 |
| --- | --- |
| Codex | 通过 [App Server 适配器](../../companion/architect/codex_turn.py) 使用下表的动态工具，程序或配方可从空白生成。模型支持图像时返回本地实际渲染的 PNG。 |
| DeepSeek | 继续使用 [低成本协议](../../companion/architect/model.py) 的 `palette` 和 `measure`，有勘测数据时还可用 `select_site`，复用相同的配方编译、构件、局部投影、地形摘要和选址算法。它没有自动获得完整的程序工具集。 |
| 离线和本地开发 | 原有确定性地标、导入、自由配方、导出和施工路径保留。开发者可直接调用 [SDK](../../companion/architect/sdk.py) 的 `compile_program(name, source)` 和 `compile_drawing(name, recipe)`。前者同样走受限解释器。 |

工具服务接收 Harness 给定的请求、可选 `Reference`、`Survey` 和所选 `Project`。
原始世界身份、绝对 XZ、存档路径和通信凭据留在本机。XZ 以玩家为零点，Y 保留海拔。
资料只取已校验目录或标为未核实的手工尺寸，附相关本地设计知识。
任务可另由 App 在用户同意后提供参考图。工具无法按任意网址下载内容。

[严格参数模型](../../companion/architect/tool_schema.py) 同时生成会话工具定义并校验实际输入。
未知字段、错误类型、越界值和跨版本修订都会被拒绝。
调用形式为 `await service.call(name, arguments)`。成功返回 `ok`、`result`，渲染另外返回
`_images` 中的 PNG 数据 URL。失败返回 `code`、`error` 和可用的版本提示。
`schema` 表示参数不符，`rejected` 提示修订或改方案，`workspace` 表示保存失败，
`budget`、`timeout`、`cancelled` 是预算或生命周期限制，`internal` 隐藏宿主错误细节。

| 工具 | 输入与反馈 |
| --- | --- |
| `get_task_status` | 返回有效 `revision`、可用资料与勘测、候选数、视角及剩余调用上限。 |
| `get_design_sdk` | 查询绘图语法、形状、调色板、约束和短示例。 |
| `get_building_reference` | 获取本任务的证据与设计知识。已知资料与估计分开表述。 |
| `get_terrain_summary` | `kind` 可选 `ground/surface/canopy/water/water_floor/slope`。返回最多 16×16 的抽样、起点与步幅，列数统计按完整勘测计算。 |
| `inspect_region` | `x,z,width,depth` 指定已批准勘测范围内最多 8×8 的列。未加载列为 `unknown`。地形工具只查询现有快照，重新读取游戏由 App 发起。 |
| `compile_program` | `name,program,revision`。生成完整草稿。仅首次允许省略版本或使用空字符串。 |
| `compile_recipe` | `name,recipe,revision`。`recipe` 是只含 `parts` 的 JSON 对象文本。 |
| `read_program` | `revision,start` 读取当前程序或配方，每页最多 3,000 字符，`start` 默认为零。 |
| `patch_program` | `revision,old,new` 替换唯一匹配的一段源码后重新编译。错误不会覆盖可用草稿。 |
| `modify_components` | 对纯配方传 `revision,changes`，`changes` 为按 ID 合并字段的 JSON 数组文本，每次最多 32 项。程序来源的草稿请修改程序。 |
| `inspect_blueprint` | `revision,focus,view,start` 返回最多 32 个构件 ID、局部声明、实际材料、方向投影、改动位置数、脱离底层的体素样点和适用的独立检查。 |
| `render_blueprint` | `revision,view,focus,layer,site`。支持 `front/back/side/top/iso/section/changes/site`。`focus` 选首个构件实例及邻域，`layer` 可截掉更高的层。差异和地形使用整图。 |
| `find_candidate_sites` | 依当前 `revision` 的实体轮廓筛选最多三个未授权计划，返回相对位置、朝向、分项扣分、地基和入口信息。 |
| `submit_blueprint` | `revision,summary,site`。有勘测时必须先取得当前版本的候选，`site` 从零开始，默认零。成功后本会话关闭设计修改。 |

## 绘图约定

1. 局部三轴按 XYZ 排列，Y 向上，正面朝 −Z。`at` 为起点，`size` 为宽、高、深的格数。
   建筑须落在 Y=0。坐标、尺寸、控制点为整数，连续公式先用 `round` 取整。
2. 支持 ASCII 变量名、普通赋值、拆包、短数组和下标、算术与比较、`if`、三目表达式、
   `for`、`range`、`def` 和 `return`。使用 `"pier" + str(i)` 组合构件名。
   数学函数包括 `sin/cos/tan/atan2/radians/hypot/sqrt/ceil/floor/min/max/abs/int/round`，
   可用 `pi` 和 `tau`。不支持属性访问、字符串格式化、转义、推导式、循环外部状态和动态函数。
3. `part(id,shape,at,size,material,...)` 与 `box(id,at,size,material,...)` 等形状简写均可。
   `group` 无材料，子项使用组局部坐标。复用 [19 种形状及布尔、镜像、阵列和锚点](high-fidelity/DSL.md)。
   三角面与双线性面通过既有网格栅格器生成。任意外部网格或 NBT 文件仍由用户在 App 导入。
4. `put(id,x,y,z,material)` 将细节加入最终覆盖层，后写的细节覆盖此前同位置的细节。
   所有细节都在声明式几何之后合成，与调用位置无关。同一细节 ID 可重复使用，不能与声明 ID 重名。
   混合程序只保存完整可重放的程序，构件检查仍有包围盒。桌面 JSON 编辑器无法代表任意程序逻辑。
5. 程序和配方材料限 `get_design_sdk` 返回的调色板。导入和执行层的其他方块状态支持范围
   由各自校验器和现场插件控制。`subtract` 只移除设计中的实体，未绘制的位置在施工时保留。

## 可重放的五跨拱廊实验

这是开发期直接调用本地 SDK 的几何实验。设计由开发会话编写，不计入 App 内真实模型或游戏验收。
把下段文本作为 `compile_program` 的 `program`，名称用“多开间柱廊”。以下绘图样例只交给
受限编译器，普通玩家无需操作代码。

```python
stone = "smooth_sandstone"

def archbay(z, face):
    wall_id = "facade" + face
    group(wall_id, [0, 1, z], [11, 19, 3], repeat=5, offset=[11, 0, 0])
    for rib in [0, 9]:
        box(face + "rib" + str(rib), [rib, 0, 0], [2, 17, 3], stone, parent=wall_id)
    ogive(face + "hood", [1, 7, 0], [9, 10, 3], stone, thickness=2, parent=wall_id)
    box(face + "lintel", [0, 17, 0], [11, 2, 3], "cut_sandstone", parent=wall_id)
    for i in [0, 8]:
        box(face + "capital" + str(i), [i, 6, 0], [3, 1, 3], "stone_bricks", parent=wall_id)

box("floor", [0, 0, 0], [55, 1, 17], "stone_bricks")
archbay(0, "front")
archbay(14, "rear")
for i in range(5):
    vault("vault" + str(i), [11*i, 19, 1], [11, 8, 15], "cut_sandstone")
for x in range(55):
    for z in range(17):
        y = 28 - abs(z-8)
        mat = "gold_block" if z == 8 else "dark_oak_planks"
        put("roof", x, y, z, mat)
        put("roof", x, y-1, z, "dark_oak_planks")
```

初稿为 55 × 29 × 17，共 7,150 格，连通检查通过。斜视图和侧视图都能看到拱顶穿出木屋面。
用 `patch_program` 将 `28 - abs(z-8)` 调成 `35 - abs(z-8)`，再将唯一的
`for x in range(55):` 替换为以下文本，保留下方屋面循环体。两次修订分别取最新版本。

```python
for z in [0, 16]:
    f = "clerestory" + str(z)
    box(f, [0, 19, 1 if z == 0 else 15], [55, 8, 1], "lapis_block")
    box("mullion" + f, [0, 19, z], [2, 8, 1], "sandstone", repeat=5, offset=[11, 0, 0])
    box("mullionB" + f, [9, 19, z], [2, 8, 1], "sandstone", repeat=5, offset=[11, 0, 0])
    tracery("rose" + f, [2, 19, z], [7, 7, 1], stone, repeat=5, offset=[11, 0, 0], spokes=4)
    box("trim" + f, [0, 26, z], [55, 1, 1], "stone_bricks")
for x in [0, 54]:
    box("gable" + str(x), [x, 26, 1], [1, 1, 15], "oak_planks")
    for z in range(1, 16):
        h = 34 - abs(z-8)
        for y in range(27, h):
            mat = "oak_planks" if z % 4 == 0 else "bricks"
            put("siding", x, y, z, mat)
for x in range(55):
```

重新渲染可见完整坡屋面，前后立面各五个圆窗和两端山墙。终稿为 55 × 36 × 17，共 8,922 格，
一个面连通分量。局部可查 `roseclerestory0` 和 `fronthood`。这个例子说明体素连通检查
无法单独判定外形质量，也说明改变设计时须检查周围构件。

## 隔离与提交

[解释器](../../companion/architect/sandbox.py) 仅用 Python 词法和语法树解析输入。自有求值器
按节点解释数值、短文本、布尔和有界数组。变量表中没有宿主对象、模块、文件、凭据或可调用引用。
绘制调用只有宿主固定注册的几何原语。没有 `exec`、`eval`、字节码执行、外部解释器或
以 AST 审查为前置条件的任意脚本执行通道。受信任的几何算法仍在应用工作线程中运行，
未配置操作系统级的任意代码容器。

| 资源 | 本地上限 |
| --- | --- |
| 绘图语言 | UTF-8 48 KiB，12,000 个语法节点，120 万步，4 秒解释时限，函数调用 12 层，单次循环 65,536 项。 |
| 值 | 绝对值至多十亿，指数限 −8 至 8 的整数，短数组至多 32 项、64 个标量，字符串值至多 128 字符。 |
| 几何 | 256 项声明、256 组细节、6 层组装、每项最多 64 次重复。声明式体积工作量 200 万，曲面投影工作量 25 万。 |
| 蓝图 | 每轴至多 512，包围盒至多 1,200 万格，实体至多 25 万。现场还有高度、施工、材料与地形约束。 |
| 会话 | 服务最多 96 次调用，后端预算可更低。单次处理 40 秒，每版最多 16 张 864 × 648 PNG，单图至多 2 MiB，文本结果至多 16 KiB。 |
| 文件 | 单文件至多 5 MiB，单服务实例累计至多 64 MiB。文件名由宿主生成，使用排他新建。 |

串行处理每个会话。后台计算返回候选状态，取消或超时后不能发布迟到的状态。
已有受信任的编译、地形与绘图工作可能在后台收尾，未提交的文件不授予任何权限。
[工作区](../../companion/architect/tool_artifacts.py) 只读取该实例创建且身份、大小和摘要一致的普通文件。
提交时回读原生 Blueprint，复核版本、方块、范围、预算、整体预览、接地和脱离底层的实体。
指定参考建筑时复用独立地标评审。有现场时还需验证候选与当前蓝图、世界以及允许材料一致。

`revision` 是会话专属版本。重新编译使旧图和候选失效。恢复所选项目时重新编译其程序或配方，
核对原蓝图内容版本后分配新 `revision`。未提交草稿需在“任务”中按本机检查点重编译，原会话 revision 不能重用。
清单记录生成程序或配方、蓝图、图像及校验信息、材料、比例、构件和已完成的工具事件摘要。
原始程序保存在本机任务工作区。成功交付仍为 `world_authorized=false`。
游戏预检、用户批准、分批施工、回读与回滚继续由原有执行链路处理。

## 回归方法

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_architect_sandbox.py \
  tests/test_architect_sdk.py tests/test_architect_tools.py
```

测试覆盖非法宿主访问、资源消耗、几何重放、跨版本保护、程序修订、配方修订、PNG 渲染、
合成坡地候选、取消与超时、工作区链接和产物篡改。测试不需要登录、外部模型请求或游戏写入。
