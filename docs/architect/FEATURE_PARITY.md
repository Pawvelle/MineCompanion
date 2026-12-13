# Architect 功能迁移矩阵

第三阶段能力和原生 Codex 验收见 [任务架构](AGENT_HARNESS.md) 与 [验证矩阵](END_TO_END_VALIDATION.md)。下文为此前工作流记录。

> 以下记录首轮基线。第二轮的巴黎圣母院、面片体素化、构件与模型能力见[高精度实验和审查](high-fidelity/AUDIT.md)。

表内每一项都以 [Minecraft Architecture Workbench 3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77) 为基线。下表把 `skills/minecraft-architecture/` 简写为 `S/`。本地 Python 路径相对于 [companion/architect/](../../companion/architect/)。未直接打包上游代码、模型、安装器或 Codex 技能。Builder Skill 和 Lodestone 的固定来源另见[来源记录](UPSTREAM_SOURCE_MAP.md)。

“实现”仅指列出的行为存在可调用代码。“部分”给出已覆盖的子集和缺口。“替代”表示沿用原项目的需求，但执行方式或支持范围不同。“未完成”不能作为验收依据。测试标准列是复核条件，实测范围在下文单列。

## 需求、资料和设计

| 原始能力及路径 | 本地实现和迁移方式 | 测试标准 | 状态 |
| --- | --- | --- | --- |
| 任务分流与现场权限，S/SKILL.md | agent.py 的 prepare、place、save 和 run 分离预览与施工，Python 重写 | 离线仍可生成，预览及修改不调用 apply，重新选址须重新审批 | 实现 |
| 场地身份与观测，S/references/site-survey.md | game.py、site.py 对接 Fabric，记录世界、维度、玩家位置、边界、高度、群系和水域 | 未加载列不能补空气，未知和保护列不得参与选址 | 实现 |
| 地形融合、视线与增量复勘，同上 | site.locate 的积分表判断平整度及障碍，agent.fit 试算缩放，预检重读目标 | 检查世界上限、占地和玩家避让，找不到地点只预览 | 部分。仅平坦场地，未实现坡地修整、完整视域图和按接触面更新的缓存 |
| 建筑轮廓、结构关系、材料与入口，S/references/aesthetic-review.md | geometry.py、landmarks.py、quality.py 的尺寸与构件约束，design.py 的立面和入口 | 按[预定指标](LANDMARKS.md)检查轮廓或结构，破坏标志性构件时不应继续获准 | 部分。地标有专属指标，通用审美仍需人工 |
| 八项 0–3 分及一次修正，同上 | inspection.aesthetic_review 接收独立评分，低于 2 列出复核项 | 八项完整、类型严格，复审后不可继续自动修正 | 部分。仅评分与改进建议接口，未完成自动多角度审美和修补 |
| 铺地、分区、家具及门槛，S/references/floors.md | design.brief 与 compile_recipe 提供底座、铺地、边框、重复件、窗、净空和照明位置 | 多尺寸检查重复节奏、门口和楼板连接，避免多余灯孔 | 部分。缺少逐层功能分配、家具与任意图案收边器 |
| 园林、塔楼、市政厅案例，examples/{garden,pagoda,civic-hall}/ | 参考 CASE.md、layout.json、示意图的失效情形，分别检查水边、挑檐和分层照明 | 查水体外泄、构件悬空、暗层被整体均值掩盖 | 部分。原始案例为匿名设计资料，无作者世界文件，未宣称复刻 |
| 按任务选择领域指南，S/SKILL.md 与 S/references/{site-survey,aesthetic-review,floors,lighting,deployment}.md | [knowledge.guides](../../companion/architect/knowledge.py) 按模式、明确主题、关键词和导入后缀选取 29 个领域及 3 类风格中的相关方法，每次含模式提示最多 7 项 | [离线测试](../../tests/test_architect_knowledge.py)逐项核对可选性、复刻依据优先、推测性室内标记和本地路径隔离 | 已实现本地指南检索。输出为设计与检查建议，不代表已执行家具布置、实地验收、修复或授权 |

## 蓝图、三维和版本

| 原始能力及路径 | 本地实现和迁移方式 | 测试标准 | 状态 |
| --- | --- | --- | --- |
| Recipe API，S/scripts/run-build.mjs、S/references/recipe-api.md | design.Recipe 和 Part 用严格声明式数据替代 JS 调用，geometry.py 提供点列和体量 | 拒绝表达式和超预算构件，检查空心、重复、奇偶条件、布尔操作及镜像旋转 | 替代。不能执行任意上游模块，未实现全部嵌套构件 |
| 方块名、状态、旋转，S/references/lodestone/{structure,default-pack-block-states}.md | blueprint.state、transform 使用 26.1 数据与属性映射 | 未知状态拒绝，四次旋转回原图，镜像后核对朝向 | 部分。无通用连接状态再计算，不支持全部非整格施工 |
| 结构 NBT 写入回读，S/scripts/run-build.mjs、S/references/lodestone/nbt.md | formats.py 独立读写，blueprint.py 将显式空气与保留坐标分开 | 逐格比较尺寸、位置和属性，拒绝损坏、压缩超限、实体和重复坐标 | 部分。Java 1.21.8 / 26.1 有限导入，输出 26.1，无完整 DataFixer 或方块实体迁移 |
| 多区域格式，S/references/lodestone/{litematic,unsupported}.md | formats.py 支持 Sponge v3 调色板及 VarInt，参考独立格式规范 | 保留空白语义，合法稀疏坐标往返，错误版本拒绝 | 替代。尚无 Litematic、多区域、实体或 biome 回写 |
| 外部、内部与剖面，src/server.mjs、app/index.html、S/assets/viewer/src/main.js | desktop/architect_view.py 用 Qt 绘制可见合并表面，支持旋转、平移、缩放、截层、俯视和剖切 | 同一蓝图在多视角仍保持坐标和材料，可切换层与剖面 | 替代。用体素着色，不含原版纹理包、完整方块模型或第一人称漫游 |
| 昼夜、场地、版本变化显示，S/assets/viewer/、app/index.html | Camera 和 Scene 支持夜间配色、地基叠加与变更标色 | 夜景不能改变蓝图摘要，叠加仅使用已勘测数据，修改前后可区分 | 部分。地基覆盖非全景地形，夜景为示意 |
| 本机预览服务与窗口生命周期，S/scripts/preview.mjs、tests/preview.test.mjs | desktop/architect_view.py 通过 ControllerWorker 生成本机图像 | 旋转与刷新不得访问世界写接口，切换项目不混用旧渲染 | 替代。无需 Vite、浏览器或预览端口 |
| Celestial Forge 示例，S/assets/examples/celestial-forge.mjs | 隔离调用原几何函数与内存 API 替身，向本地编解码器和 Qt 渲染器传递纯数据 | 两次几何输出哈希一致，原生双格式逐格往返、旧标识映射和三个视角可复核 | 部分。[验证记录](#celestial-forge)覆盖原生处理，未验证 Lodestone 状态更新及原版渲染对等 |

## 施工、照明和验收

| 原始能力及路径 | 本地实现和迁移方式 | 测试标准 | 状态 |
| --- | --- | --- | --- |
| 项目清单、来源与修订，bin/mc-architecture.mjs 的 init、app/index.html | archive.py、blueprint.py 以分块调色板、摘要和本地 SQLite 记录蓝图、父版本、计划与事件 | 重开后版本不变，校验失败时拒绝，修订不延用旧授权 | 实现 |
| 兼容性门禁，src/core.mjs 的 checkCompatibility、tests/workflow.test.mjs | game.py 与 ArchitectService 核对世界、版本、维度、许可和可写材料 | DataVersion、世界、维度、授权或范围变化时不得落块 | 替代。只对接 Java 26.1 集成服务器，不走 1.21.x 数据包 |
| 差异与预检，src/core.mjs 的 planDiff、preflight 和 S/references/deployment.md | blueprint.diff、site.Plan、executor.execute 逐坐标读取和检查 | 省略格保持原状，未知、非预期状态、实体或保护位置阻断 | 部分。只向空气添置受控材料，不清地或覆盖他人建筑 |
| 条件批次，src/core.mjs 的 stageDatapack、bin/mc-architecture.mjs 的 stage | companion/skills/architect.py、executor.py、Fabric 服务，接入 ActionRuntime 和 TaskScheduler | 每批至多 256 格，预检后逐格复核，失败中止，取消使旧代失效 | 替代。无需命令或数据包，不表演逐块移动 |
| 逆序回滚与备份，src/core.mjs 的 inverse、S/references/deployment.md | archive.py 写前日志与 ArchitectJournal 签名记录，执行前验证当前计划的所有权 | 中断后重读并重新授权，其他玩家改动或旧世界不能触发撤销 | 部分。计划落块可撤回，未提供整份世界备份，无法恢复自然随机刻 |
| 结构与动线，S/SKILL.md、S/references/aesthetic-review.md | inspection.inspect_build 做六面连通、重力、门配对、梯块净空、玻璃、流体边界和显式通路筛查 | 区别未知支撑与显式悬空，有障碍时通路缩小，报告示例数量受限 | 部分。静态筛查不模拟物理、精确碰撞箱或全部屋檐受力 |
| 照明普查，src/core.mjs 的 lightingCensus、S/references/lighting.md | inspection.light_positions、lighting 和 executor.py 分离天空光和方块光并按眼高分层 | 声明范围与测点严格一致，按层核对均值、中位数、最小值、P05 和低于目标的位置 | 部分。按层而非自动辨认房间。可传目标区间，默认不套用特定建筑阈值 |
| 分层抽样，src/core.mjs 的 stratifiedLightEstimate、tests/workflow.test.mjs | inspection.draw_sample、estimate_light 用固定种子分层无放回抽样、有限总体修正及近似区间 | 重放样本一致，拒绝错误测点，零方差非普查不发区间，不认证总体低分位 | 实现为独立 Python 接口。实际施工使用测点普查 |
| 最终回读，S/references/deployment.md | executor.py 核对目标与地基，quality.py 单独对比地标参考 | 实际方块和参考复刻分别报告，不能以成功回执替代回读 | 部分。未建立对整个授权区域之外的持续变更监控 |
| 安装器及 MCP 连接，install.cmd、src/setup*.mjs、src/bridge-*.mjs、tests/{setup,transaction}.test.mjs | 原生工作台和现有 Fabric Mod 取代外部安装流程 | 不改 Codex 设置、不自动安装 MCPFabric、不开放任意命令 | 明确排除外部工具链 |

## Celestial Forge

**输入。** [安全审计](UPSTREAM_SECURITY_AUDIT.md)记录了上游文件散列、沙箱限制和三项内存 API 替身。两次独立调用原几何函数都产生相同 JSON，SHA-256 为 `56b4f2559bbf4995c8e423a23106f34ef02c9cd5265f9c7e3dfdd797a023c598`。后续 Python 进程先校验此散列，只读取坐标与方块字符串。未将示例、蓝图或输出图像打入项目。

**映射。** 把逗号分隔的键转成整数 XYZ。原始 60 种状态中仅 `minecraft:chain[axis=y]` 不在本地 26.1 注册表内，共 50 格，改为 `minecraft:iron_chain[axis=y]`。按 `Blueprint("Celestial Forge", "隔离几何测试", blocks, (200, 190, 200))` 构造蓝图，保留 111,769 个不同坐标、60 种规范状态。蓝图摘要为 `b4e765d14f1422b1e7295fc77055303e2815c9220bd1ad20d45a5ee3b98ebe8e`。

**原生读写。** 依次对两种格式执行 `formats.encode` 与 `formats.decode`，核对尺寸和完整坐标到状态的映射，均无差异。另将两个导出的 NBT 在内存中改为 DataVersion 4440 并将调色板里的 `iron_chain` 还原为 `chain`，再压缩并导入。两个合成旧版样本都恢复了 50 格竖链和所有其余状态。旧版样本只测试该映射，未由原版游戏或上游 NBT 工具生成。

| 26.1 输出 | gzip 字节数 | 首轮编解码用时 | 压缩文件 SHA-256 |
| --- | ---: | ---: | --- |
| Java 结构 NBT | 356,907 | 0.933 秒 | `466adfbb22dbc122ab5da6f2cc5df71a77ba8d93afebea93677a4bd35118a2d9` |
| Sponge v3 | 90,066 | 1.415 秒 | `964f10849ace9bd45f2035dd9a42c9d2508da3f8ce268601a9a27a3d95e4de80` |

**原生渲染。** 以同一 `Scene(bp)` 依次运行 `render(800, 600, camera)`。两轮都获得非空 QImage，各视角的 RGB32 原始缓冲区散列在两轮间分别相同。

| 相机参数 | 首轮用时 | QImage.constBits() SHA-256 |
| --- | ---: | --- |
| `Camera()` | 0.289 秒 | `8eddb5c2db96254fc19c31c1ea8c58f9f29e8c1f65453a48534ee395c39a6f06` |
| `Camera(night=True, cut=True)` | 0.151 秒 | `3fd3475b3c56f64a83ac6230f81e226727d28e11dd7b6771e9ef7da0e9485744` |
| `Camera(floor=True, layer=62)` | 0.024 秒 | `0ab30a7bbf44e5327e58779571f72a111fbad6864881de82aadad36de6fe2145` |

**验证边界。** 本机为 macOS arm64、Python 3.12.16、PySide6 6.11.1。首轮 Python 进程峰值常驻内存约 251.5 MiB，含模块、读写和三次离屏渲染。单次耗时不作为持续帧率或跨机器基准。压缩库与 Qt 版本变化可能影响字节散列，优先复核解码后的逐格结果。未运行原版 Lodestone、Three.js 或原版写入链路，未证明方块连接状态、游戏内外观或像素级等价。此例未向世界写入，也未调用付费模型。

## 本轮验证的边界

* [静态结构和照明测试](../../tests/test_architect_inspection.py) 使用合成读数。普查检查预声明测点、精确均值和最近秩 P05。分层估计按总体占比加权，方差取各层均值方差乘权重平方与有限总体修正之和。自由度取 Satterthwaite 近似，参考 [NIST t 表](https://www.itl.nist.gov/div898/handbook/eda/section3/eda3672.htm) 向下选择自由度并向上保守取值。固定格网、非随机挑点或空间相关的簇样本不可当成该设计的独立抽样。
* [施工测试](../../tests/test_architect_execution.py) 使用 Mock HTTP 服务。真实集成服务器、授权方式和版本另见 [Fabric 验证](FABRIC.md)。测试驱动不能替代玩家点击验收。
* 地标资料、参数族、几何指标和[网格体素化](VOXEL.md) 属于本次新增能力。没有把合成几何、示意图、模型点评或软件截图当作实测建筑网格。端到端结果须以同一次运行的实际记录为准。
