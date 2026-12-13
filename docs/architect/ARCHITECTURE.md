# MineCompanion Architect

第三阶段从 [统一任务](AGENT_HARNESS.md)、[后端](BACKEND_PROTOCOL.md)、[现场地形](TERRAIN.md)、[验收](END_TO_END_VALIDATION.md) 和 [展示](SHOWCASE.md) 开始。下文保留前两轮的设计与历史验证条件。

建筑工作台在桌面主页内提供地标复刻、自由设计、本地导入和档案修改。当前开发分支是
`feature/architect`。公开的 v0.2.0-preview.1 安装包不含这项功能。本分支保留原有版本号，
核对本地客户端和配套 Mod 时请使用构建提交与散列。

[实机和质量报告](VALIDATION.md) · [测试与发行验证](VERIFICATION.md) · [迁移矩阵](FEATURE_PARITY.md)
· [上游审计](UPSTREAM_SECURITY_AUDIT.md) · [依赖与 SBOM](DEPENDENCY_AUDIT.md)
· [固定来源](UPSTREAM_SOURCE_MAP.md) · [许可证和资产](../THIRD_PARTY_NOTICES.md#minecompanion-architect)

## 第二轮构件重建

在地标中选「巴黎圣母院」后，默认高度为 144 格。120–192 格走测量站位和 14 个构件的专用路径，
低于 120 格可重放原简版。模型调用为可选项。使用「更多 → 检查与调整构件」查看局部、换材或修订
自由设计配方。「更多 → 模型另行设计或续改」另行确认模型费用和发送内容。施工仍须单独审批。
详见[完整交付与回归](high-fidelity/README.md)、[审查](high-fidelity/AUDIT.md)、[视觉对照](high-fidelity/VISUAL.md)与[配方协议](high-fidelity/DSL.md)。

## 试用

1. 按[源码开发说明](../../CONTRIBUTING.md)准备现有环境。执行 `python -m desktop.app --mock`
   可在模拟模式打开 **建筑工作台**。选择「埃菲尔铁塔」，高 96 格，点击 **生成蓝图**。
   也可运行本分支本机构建的 macOS App。没有相应游戏实例时，关闭 **自动勘测** 即可离线设计。
2. 在 **真实建筑复刻** 查看真实尺寸、估计项、比例、方法和检查结果。左键旋转，右键平移，
   滚轮缩放。选择正面、侧面、俯视、楼层或剖面，用滑条查看内部。**夜景** 是明暗示意。
   勾选 **联网查资料与参考图** 后再生成，允许按名查询并对照 Commons 缩略图。
3. **调整方案** 支持旋转、镜像、替换材料，再用 **版本差异** 检查变更。**更多** 可导出
   NBT、Sponge v3 和当前视图，查看完整报告，进行八项人工复核或[独立参考对比](COMPARISON.md)。
   无需模型就能完成这些操作。自由设计使用可选的[独立模型设置](DEEPSEEK.md)。
4. 要测试写入，先独立备份并选择自有临时创造世界，先停止生存伙伴。用 JDK 25 在
   `client-mod` 执行 `./gradlew build`，在单独的 Java 26.1 实例安装本分支构建的伙伴 JAR
   与 Fabric API。实测 Loader 0.20.1、Fabric API 0.145.1+26.1。正式预览版同版本号的旧
   JAR 缺少此接口。未安装、开多个游戏、未加载区块或没有足够权限时无法施工。
5. 用真实桌面模式 `python -m desktop.app` 打开工作台。保持单人游戏运行，房主需要创造、
   允许建造和服务端管理员权限。**勘测选址** 后检查蓝图、世界、维度、范围和材料。
   点击 **授权施工** 并确认后才开始预检。返回档案可重新选择计划，继续或撤回均须再次批准。
   初次授权会在世界中创建身份标记。请先阅读[权限与撤回限制](FABRIC.md)。

## 数据与权限

```mermaid
flowchart TD
    UI[PySide6 工作台] --> Worker[ControllerWorker]
    Worker --> Agent[Architect]
    Agent --> R[地标资料和参数族]
    Agent --> I[本地模型、地理轮廓和蓝图]
    Agent --> D[离线配方或可选的模型设计]
    R --> B[Blueprint]
    I --> B
    D --> B
    Agent -->|只读| Survey[现场勘测和选址]
    Survey --> P[场地计划]
    B --> P
    B --> Check[结构与参考一致性]
    Check --> Review[预览和人工复核]
    P --> Review
    Review -->|明确批准当前计划| Preflight[核对现场和写入条件]
    Preflight --> Runtime[Controller 单一调度槽与 ActionRuntime]
    Runtime -->|受限批次| Server[Fabric 集成服务器]
    Server --> Verify[现场回读与照明检查]
    B --> Archive[(本地 SQLite 档案)]
    Runtime --> Archive
    Verify --> Archive
    Archive -->|打开历史项目| Review
```

### 生成与审查

* [agent.py](../../companion/architect/agent.py) 依次处理需求、资料、勘测、尺度与选址、
  重建、编译和复核。生成失败保留错误，勘测不可用时仍可看离线蓝图。中间状态
  用于界面提示，恢复依据是蓝图、计划及事件，未实现任意阶段的进程快照。
* [landmarks.py](../../companion/architect/landmarks.py) 将中英文名称及别名绑定资料档案，
  区分已知尺寸、来源、估计和范围。使用米制高度统一缩放，几何算法按构件或截面生成，
  不存成品方块坐标。内置十份档案。卡夫拉和胡夫金字塔共用同一生成算法。其他目标支持
  自报尺寸的四类体量，或导入有授权的模型及地理轮廓。[资料与阈值](LANDMARKS.md)列出细节。
* [research.py](../../companion/architect/research.py) 使用固定 HTTPS 域、禁重定向、响应类型、
  大小和超时限制。审核过的图片按 SHA-256 核对并缓存在进程内。用户主动联网后，
  未识别名称可能发送到 Wikidata。候选数值供核对，未经证实的数据不会自动选作目标。
  没有通用网页抓取、自动下载任意外链资产或远端模型检索。
* [voxelizer.py](../../companion/architect/voxelizer.py) 支持受限 OBJ、STL、PLY、GLB 和 glTF。
  [模型说明](VOXEL.md)列出轴向、单位、着色、内联缓冲、封闭检测及填充限制。
  [geodata.py](../../companion/architect/geodata.py) 接收标注来源和授权的本地 WGS84 Polygon，
  保留内庭，把高程和屋面属性与程序化立面组合，推演部分明确标注。尚不能自动融合
  多个测绘网格、照片和历史地图。
* [design.py](../../companion/architect/design.py) 将有限自然语言需求或严格 JSON 配方编译为
  局部坐标。离线可试「现代博物馆 25×8×19」「日式别墅」「哥特教堂」。给定尺寸作用于主体，
  挑檐、台基和塔楼会扩展包围盒。配方可组成箱体、柱、墙、穹顶、拱、梯、格构、收分等形体，
  支持布尔运算、重复、奇偶条件、旋转和镜像。至多 256 项，计算量以包围盒体积乘重复数累计，
  上限 200 万。没有脚本、表达式求值和递归程序。可将下列单行数据粘贴到自由设计输入框。
* [knowledge.py](../../companion/architect/knowledge.py) 含 29 个主题和三组风格建议，
  由任务、词语或文件后缀选取至多七项。指南用于工作台复核和模型提示，不能批准施工。
  生存模型与原有记忆不变。建筑资料使用项目档案，避免把私人路径、世界信息或参考图发送到聊天。

```json
{"parts":[{"shape":"arch","at":[0,0,0],"size":[15,12,3],"material":"stone_bricks","repeat":3,"offset":[16,0,0]}]}
```

### 蓝图、地形与预览

[Blueprint](../../companion/architect/blueprint.py) 使用局部 XYZ，Y 向上。省略格表示保持原状，
显式空气要核对为空气，结构空位导入为省略。未知读数、保护标志和方块实体保存在观察层，
不推断为空气。版本摘要覆盖标题、方法、尺寸、规范调色板、按 16×16 列分块的稀疏坐标和
DataVersion。单边最多 512 格，包围盒最多 1,200 万格，显式格最多 25 万。

[formats.py](../../companion/architect/formats.py) 支持 Java Structure 和 Sponge v3 的受限读写。
校验 DataVersion 4786，兼容 4440 的有限映射，包括 chain 改名。文件上限 24 MiB，
解压后 48 MiB，不执行文件内容。拒绝实体、方块实体和未知属性。省略的状态属性仍然省略。
完整注册表来自既有 minecraft-data。游戏组件还未安装时仅使用内置调色板和空位类型，
部分复杂导入须待组件就绪并重开客户端。Litematica 和完整历史版本转换尚未实现。

[site.py](../../companion/architect/site.py) 获取玩家周围最多 257×257 列的只读数据，用障碍、
高程和高程平方积分表排除有高差、未知、受保护或不合适的地面。固定正面为局部负 Z，
优先靠近玩家且留有正面距离的位置。高度受维度和可用占地限制，最多试四档缩放和四个
避障候选。可手动调整朝向重新勘测。当前无坡地改造、全视域优化或跨会话地形增量缓存。

[Qt 渲染](../../desktop/architect_view.py) 只提交朝向相机的外露面，按共面、颜色和深度合并，
缓存当前剖切和朝向下的表面。后台生成 QImage，主线程绘制。地形开关显示实测地基。
方块为近似颜色和完整立方体，未模拟游戏资源包、楼梯碰撞网格、透明材质或动态光传播。
[地标验收](VALIDATION.md)将外观参考、几何特征、主观评分和实际方块回读分开。

### 执行与恢复

[executor.py](../../companion/architect/executor.py) 在规划完毕后核对本次审批、世界、存档、
维度、材料和档案。审批摘要还绑定范围、蓝图版本、原始地基、随机计划标识、当前世界会话和
操作方向。审批摘要用于识别计划。HTTP 身份认证和服务端权限检查另行执行。

通过[桌面接口](../../contracts/frontend-api.md)与[私有批次技能](../../contracts/skill-protocol.md)
复用 GameClient、Registry、TaskScheduler、ActionRuntime 和 ExecutionVerifier。聊天技能不能调用
建筑写入。只从空气放置 43 种无状态材料。对门、床、楼梯、台阶、液体、重力和带属性方块，
能解析的蓝图可供复核，无法按原状态安全写入的材料阻断施工。不会自动删改地形或替换材料。

每批至多 256 格，施工自下而上，撤回次序相反。执行器在提交前写意向，随后记回执。
暂停和取消在批次边界生效，取消保留已完成部分。失败或断线时保留计划，后续重新预检、
核验服务端签名记录和当前状态。回滚开始后只能继续回滚或重新勘测。逐格读回目标、
另记地基差异和有效眼高测点的方块光、天空光。不监控全世界的其他行为。

[Archive](../../companion/architect/archive.py) 在用户数据目录的 `architect/projects.sqlite` 保存
压缩蓝图、方案来源、父版本、计划、测量和恢复事件。相同蓝图再次导入会保留来源事件。
已施工计划保留当时的资料快照。SQLite 记录包含本地需求、文件名和游戏位置，未经加密，
请勿共享。不得将其与世界标记、签名账本、私有密钥或玩家数据一同发布。
签名恢复和批次回滚不提供整份世界的原子备份。具体上限与故障模式见 [Fabric 说明](FABRIC.md)。
