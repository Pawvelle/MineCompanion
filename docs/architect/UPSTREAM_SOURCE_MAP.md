# Architect 上游来源记录

核对日期为 2026-12-13。GitHub 仓库元数据中，16 个项目均公开且未归档。表中记录当时默认分支的 HEAD，另列 Arnis 历史分支和 npm 中 Lodestone 0.6.0 关联提交。未归档只说明仓库状态，不能据此判断仍有维护、软件可用或适配 Java 26.1。点击项目名可查看固定提交中的原文件。

## Git 快照与许可

| 仓库 | 分支或来源 | 固定 SHA | 许可依据（默认取根许可证） |
| --- | --- | --- | --- |
| [richard20061103-gif/minecraft-architecture-workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77) | `main` | `3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77` | Apache-2.0，根和技能目录各含 NOTICE |
| [louis-e/arnis](https://github.com/louis-e/arnis/tree/225d393143698218b7597cee6c26fa7aaa0d9940) | `main` | `225d393143698218b7597cee6c26fa7aaa0d9940` | Apache-2.0 + NOTICE，分项例外见下文 |
| [louis-e/arnis](https://github.com/louis-e/arnis/tree/21659c66e069d7a64d8cebac76c256fd472ab5ec) | `python-legacy` | `21659c66e069d7a64d8cebac76c256fd472ab5ec` | GPL-3.0 |
| [avdstaaij/gdpc](https://github.com/avdstaaij/gdpc/tree/d93406efabecb3eb4af5b7b2de6d2e0983415c36) | `master` | `d93406efabecb3eb4af5b7b2de6d2e0983415c36` | MIT |
| [mattzh72/minecraft-builder-skill](https://github.com/mattzh72/minecraft-builder-skill/tree/ce57d4804290d8dd2d9d4abbce564db09cd2bd92) | `main` | `ce57d4804290d8dd2d9d4abbce564db09cd2bd92` | Apache-2.0 |
| [mattzh72/lodestone](https://github.com/mattzh72/lodestone/tree/dc777081417cf5ca441891eb2f8d56b006702eb6) | `main` | `dc777081417cf5ca441891eb2f8d56b006702eb6` | MIT |
| [mattzh72/lodestone](https://github.com/mattzh72/lodestone/tree/66116aea2080c64ea09dd3a9f964baa8d8dfe321) | `npm gitHead` | `66116aea2080c64ea09dd3a9f964baa8d8dfe321` | MIT |
| [mikedh/trimesh](https://github.com/mikedh/trimesh/tree/b185452cfbb1059bb17349df0f5f41c30d44d582) | `main` | `b185452cfbb1059bb17349df0f5f41c30d44d582` | MIT |
| [EngineHub/WorldEdit](https://github.com/EngineHub/WorldEdit/tree/8e3978f25df6b8bba35509dc41c2d2a2a91e0154) | `version/7.4.x` | `8e3978f25df6b8bba35509dc41c2d2a2a91e0154` | GPL-3.0-or-later（HEADER.txt） |
| [maruohon/litematica](https://github.com/maruohon/litematica/tree/27efd02b5f691a8999f1ac3854269f9fa202b5ca) | `ornithe/1.12.2` | `27efd02b5f691a8999f1ac3854269f9fa202b5ca` | LGPL-3.0 |
| [Amulet-Team/Amulet-Map-Editor](https://github.com/Amulet-Team/Amulet-Map-Editor/tree/5f7b20ae011ca266a48bfedd51b40ffb96a94b8c) | `0.10` | `5f7b20ae011ca266a48bfedd51b40ffb96a94b8c` | 保留全部权利，使用需购买许可 |
| [SpongePowered/Schematic-Specification](https://github.com/SpongePowered/Schematic-Specification/tree/8e6be2d980d3bd794bc29df5fdca5921129fac5d) | `master` | `8e6be2d980d3bd794bc29df5fdca5921129fac5d` | 未见明确许可，只参考格式 |
| [MineDojo/Voyager](https://github.com/MineDojo/Voyager/tree/55e45a880755d0c8c66ca7fb5fe7962ac8974f89) | `main` | `55e45a880755d0c8c66ca7fb5fe7962ac8974f89` | MIT |
| [mindcraft-bots/mindcraft](https://github.com/mindcraft-bots/mindcraft/tree/e1c1fc3ffa481506c2445fc639e16dba504b5920) | `develop` | `e1c1fc3ffa481506c2445fc639e16dba504b5920` | MIT |
| [mindcraft-ce/mindcraft-ce](https://github.com/mindcraft-ce/mindcraft-ce/tree/4b19b55299c14aaa583d39d8551725805dabfb15) | `develop` | `4b19b55299c14aaa583d39d8551725805dabfb15` | MIT |
| [MineAnyBuild/MineAnyBuild](https://github.com/MineAnyBuild/MineAnyBuild/tree/5b1840f39c6048ded350d4cba64cfe9ec8532e25) | `main` | `5b1840f39c6048ded350d4cba64cfe9ec8532e25` | 无根 LICENSE，数据许可另核 |
| [NoblerWorks-HQ/minecraft-agentic](https://github.com/NoblerWorks-HQ/minecraft-agentic/tree/435943680077ac159c7d5bd66d3d1006b1f03703) | `master` | `435943680077ac159c7d5bd66d3d1006b1f03703` | MIT |
| [harrynull/mcbuild](https://github.com/harrynull/mcbuild/tree/34ce86372d4c23f4d83d4e24fc256cb399d6c3e3) | `main` | `34ce86372d4c23f4d83d4e24fc256cb399d6c3e3` | MIT，纹理例外 |

## 采用判断

* **工作流和预览。** Workbench 的 `skills/minecraft-architecture/SKILL.md` 将资料、选址、设计、预览、授权和施工回读分开。`src/core.mjs` 处理差异及照度，实际兼容范围比通用设计目标窄。逐项对照见[迁移矩阵](FEATURE_PARITY.md)。Builder Skill 的 `scripts/run-build.mjs` 和 `assets/viewer/` 是其声明的上游。Lodestone 的 `src/core/Structure.ts`、`src/nbt/NbtFile.ts`、`src/litematic/LitematicLoader.ts`、`src/render/{ChunkBuilder,ThreeStructureRenderer}.ts` 提供结构、分块和渲染参考。其 `docs/unsupported.md` 明确排除光传播、实体模拟及通用 DataFixer。客户端预览不能作为游戏状态证据。
* **地理重建。** Arnis 的 `src/retrieve_data.rs`、`osm_parser.rs`、`projection/`、`elevation/`、`osm_tiles.rs`、`element_processing/buildings.rs` 展示数据分块、轮廓拼接、投影、地形和屋顶处理。OSM 轮廓加推定高度只能提供粗体量。地标还可通过 `src/landmarks.rs` 做身份匹配，利用 `src/models_3d/voxelize.rs` 做三角形覆盖及纹理采样，或 `src/structures/` 中按层、拱段、球面切片等方法生成轮廓。其 `assets/structures/landmarks/build_eiffel_tower.py` 是基于法国 IGN LiDAR HD 的专用派生建模脚本，附带的成品 .schem 不代表实测网格。本次未运行或分发这些资产。历史分支 `src/getData.py`、`processData.py`、`bresenham.py` 可参考栅格化顺序，旧版小数位标准化、密集数组、直接世界输出和 GPL 许可均不适合作为本项目依赖。
* **局部几何。** GDPC 的 `src/gdpc/{world_slice,geometry,transform,block_state_tools}.py` 将切片观测、几何、朝向分开。它依赖 GDMC HTTP 服务，不沿用其写入通道。Trimesh 的 `trimesh/exchange/`、`repair.py`、`voxel/{creation,morphology}.py` 区分网格读取、修复、表面采样与填充；封闭性不明时不能把空洞一律填实。其通用读取器、外部解析器和可选后端未引入。
* **调色板与验收。** Sponge 的 `versions/schematic-3.md` 定义磁盘格式，涉及 Palette、VarInt、Offset、DataVersion 及独立方块实体列表。没有获得复印规范的许可。WorldEdit 的 `worldedit-core/src/main/java/com/sk89q/worldedit/` 下 `EditSession.java`、`extent/clipboard/BlockArrayClipboard.java`、`extent/clipboard/io/sponge/` 提供受限会话、历史和版本化读写参考。Litematica 默认分支的 `src/main/resources/fabric.mod.json` 目标是 1.12.x；只参考 `src/main/java/litematica/schematic/verifier/SchematicVerifier.java` 的分类差异及独立虚影世界。Amulet 根许可证要求采购，排除代码、依赖和插件，仅记录其离线编辑定位。
* **规划和反馈。** Voyager 的 `voyager/agents/{skill,critic}.py` 将技能检索与成效判断分开。Mindcraft 的 `src/agent/{action_manager,history}.js` 分离动作和对话，CE 试验分支的 `src/agent/topography/{seen,loaded_columns}.js` 区分观测与加载。对本项目的启发是保留真实回执和观测来源，不启用在线造代码。MineAnyBuild 的 `mineanybuild/evaluator.py` 包含空间推理评测和模型判别，仅研究指标设计，未拉取数据集或重用提示词。
* **施工。** Minecraft Agentic Builder 的 `src/{ops,preflight,repair,critic}.js` 分离构件、预检、修复与批评，README 指向 1.20.1，不能继承其命令施工。mcbuild 的 `src/mcbuild/{agent/loop,render/views,voxel,export/schem}.py` 串联多视图、稀疏体素与导出，可参考其工作顺序；不迁入解释执行器、NeoForge 服务或 `assets/NOTICE.md` 所列游戏纹理和注册表。

## 许可与数据边界

此次审阅无需把上游仓库、示例网格、贴图、网页或安装器打包进 MineCompanion。若后续分发改写或原始片段，应按固定版本逐文件复审。Apache 衍生文件需附[许可全文和适用声明](https://www.apache.org/licenses/LICENSE-2.0#redistribution)，注明改动并保留原版权。MIT 源码或实质部分需保留授权和版权。当前不复制或链接 [GPL](https://www.gnu.org/licenses/gpl-3.0.html) / [LGPL](https://www.gnu.org/licenses/lgpl-3.0.html) 源码，不将其换标为 MIT。

Arnis 的 `NOTICE` 另指向 `src/gui/js/license.js`，部分测绘数据有独立归属，`src/luanti_block_map.rs` 标出 LGPL 例外。若引入地理数据库需检查 [OpenStreetMap 的归属与 ODbL 条件](https://www.openstreetmap.org/copyright)。软件许可不能替代图片、蓝图、三维模型、数据集或 Minecraft 游戏资源的许可。真实建筑事实与图片来源由具体建筑档案列出。

## 取证摘要

下列 SHA-256 来自该次 GitHub codeload 响应的压缩字节。GitHub 重新打包时这些字节可变化，源码身份以表中提交为准。文本数含清单及文档，非文本按含 NUL 或非 UTF-8 判断，并非可执行文件数。

| 快照 | UTF-8 文本 | 非文本 | tar.gz SHA-256 |
| --- | ---: | ---: | --- |
| minecraft-architecture-workbench | 71 | 0 | `c93a97b48023100040dddd0e5ad75cc8289dc55f50fc4c9070bd5b2c4794a160` |
| arnis | 1454 | 4442 | `07e37028a601f9f6aa6f6321a17f3b6c8527e5570641d5e35d7b7261252c4056` |
| arnis-legacy | 21 | 9 | `8e320233d2acb6c57e568a75c6cc17252501ef27e22f5e469b9ff67f13ddb0bb` |
| gdpc | 89 | 20 | `956036bc6a9abfcc478d4b4c9329e3625fdc8e103f26a7b839c5f1937248e100` |
| minecraft-builder-skill | 27 | 0 | `de6eaaeffb1e8ad5ebf55345cf898a5663005a4596e13417024619c81a1f5937` |
| lodestone | 147 | 7 | `f400f68eebccd2081a5f6c28e6c78aa4b9b93d5eeb3f9a50ca15c7f3bb3bd977` |
| lodestone-package | 135 | 7 | `2f66cbd9db85a700ea5cd2bbab303f4c7f9cab4d7017a15e3899d684d0530aef` |
| trimesh | 470 | 104 | `851a81cfbaf0089926af3db660aee784af43bee96cef5d0dc0e0404920f95295` |
| WorldEdit | 1204 | 5 | `78366b3f2f0dfac2d4967af666ed6e129cb73343aa029b1e6bb6ee61567afb41` |
| litematica | 256 | 4 | `e45a944a133fcb61177fd29eabe76b276677424729058c133aa8808ca85d8806` |
| Amulet-Map-Editor | 238 | 404 | `465628f0c351b0003fe34f43b4861901594cff1382b3f27c65cf5beb6ab2fbbc` |
| Schematic-Specification | 5 | 0 | `bae68bb5c79c5e5b2d397c79fc3304b91bad86fee612a4c1f60cff00babc925e` |
| Voyager | 438 | 19 | `45660c53bba03cc9db99e93ea44bd28c3f7216df6e01e71bf6663a955a65f8da` |
| mindcraft | 193 | 1 | `4e237885a01d3658531d7848660becbcb253784ffa83a81536ddc52e7c49a17a` |
| mindcraft-ce | 432 | 2 | `b4a87cad0b8aa6a42d2dd03fdf7b733287878fbbdeedb360063e7d3000d8a0c2` |
| MineAnyBuild | 20 | 1 | `af994eeb7dc558fbfe8d4448be01c7509112456c439912978fa7066d60cdd9cc` |
| minecraft-agentic | 78 | 5 | `2cf3fcbeb54428f944c3581402077583ce0b01f9ac15772036987d2cae93140c` |
| mcbuild | 1247 | 1018 | `4c68b4b559bd8792411af48d28b7f1c2d5a33af8e50f1da2fb3a255fc9afe5e3` |

## 第三阶段源码复核

基线为 `architect-phase2-1d65ba0`。下列 Python 项目通过 GitHub 读取默认分支源码、根 LICENSE、包清单及测试，记录主文件 **blob** SHA，区别于上表的提交 SHA。只研究设计，不引入依赖或复用实现。

| 项目及许可 | 复核位置 | 工程决策 |
| --- | --- | --- |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python/blob/main/src/agents/run_state.py) MIT | `04e96633f89a372d6e6cef5df07ca3ac5d3f7c19`，RunState 的 _find_current_approval_item 核对当前中断，tests/test_run_state.py 检验审批状态、缺失上下文和 JSON 恢复 | 建筑任务的检查点与施工计划分开。重新打开只恢复设计和执行事实，审批必须由当前界面对当前计划发出 |
| [LangGraph](https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/langgraph/pregel/_loop.py) MIT | `426258c00519c85ecd60a2837492b3f113ba56f0`，调度前后中断、_put_checkpoint，邻近 _retry.py 的异常分类，tests/test_pregel.py 中 pending_writes_resume | 对阶段及子任务记账，保留旧写入意图，失败后从检查点重规划。付费调用和有不确定回执的游戏写入禁止外围自动重试 |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai/blob/main/pydantic_ai_slim/pydantic_ai/_agent_graph.py) MIT | `74995df591a41b5a6664fd78f868da6951769126`，consume_output_retry，usage.py 的 check_before_request 和 check_before_tool_call，tests/test_usage_limits.py 的子调用和压缩前限额 | 在下一次请求或工具执行前检查上限，输出校验失败也计成本。Codex 继续用原生推理循环 |
| [OpenAI Codex](https://github.com/openai/codex/tree/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs) Apache-2.0 | 本机官方 0.177.4，app-server、协议类型与 CLI 加载行为见 [协议说明](CODEX_INTEGRATION.md) | 可选本地进程，独立身份配置，不将凭据、CLI 或其依赖打包 |

沿用上表的 Minecraft 版本快照。复查 Workbench 的 tests/preview.test.mjs 中多视图资产和路径校验、Builder Skill 的 preview.mjs、Lodestone 的 Mesh.test.ts（索引宽度）、mcbuild 的多朝向渲染测试、minecraft-agentic 的 preflight.js 与 critic.js。视图需绑定同一版蓝图，材料/几何预检与主观评价分别展示。Voyager 的 critic.py 有次数限制，Mindcraft 的 coder.js 将程序落地，CE 的 terrain_queries.test.js 独立表达水面和河床。这里仅接受受限绘图语言。

GDPC 的 world_slice.py 按用途解码多张高度图，Arnis 的 data_processing.rs 将地表数据引入空间处理。Litematica 的 SchematicPlacement.java 先变换局部原点再确定区域端点，WorldEdit 的 EditSession.undo/redo 依赖变更记录。取其分层与可回溯原则，权威状态由本地 Fabric 服务提供。Trimesh 的 voxel/creation.py 有细分、射线及外部程序路径，继续沿用现有离线网格导入，不给模型提供启动外部程序的能力。

## 第四阶段复核

沿用表中快照和许可。只读核对设计与测试思路，未引入或执行上游程序，没有新增依赖、安装脚本、模型权重或再分发内容。

| 对照来源 | 本轮采用的判断 |
| --- | --- |
| [Workbench 的多视图测试](https://github.com/richard20061103-gif/minecraft-architecture-workbench/blob/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77/tests/preview.test.mjs) | 复用相同蓝图上的检查结果，限制过期视角输出 |
| [Voyager](https://github.com/MineDojo/Voyager/tree/55e45a880755d0c8c66ca7fb5fe7962ac8974f89) 的 critic.py 与 [Mindcraft](https://github.com/mindcraft-bots/mindcraft/tree/e1c1fc3ffa481506c2445fc639e16dba504b5920) 的 coder.js | 限制重复无效修正，取消时作废后续回调。程序解释继续在本地受限语言内 |
| [Mindcraft CE 的地形测试](https://github.com/mindcraft-ce/mindcraft-ce/blob/4b19b55299c14aaa583d39d8551725805dabfb15/tests/terrain_queries.test.js) 与 [GDPC](https://github.com/avdstaaij/gdpc/tree/d93406efabecb3eb4af5b7b2de6d2e0983415c36) 的 world_slice.py | 区分表面与承重层，对过期切片和水下状态保守处理 |
| [Codex App Server](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/app-server/README.md) | 会话归属、订阅窗口与中断处置。使用本机安装的可选官方进程 |
| 上表 LangGraph 与 Pydantic AI 两个相同 blob | 用实际检查点和调用前限额支持恢复，保留既有 Python 控制器 |

此次查看的六个文件按表内项目顺序取 Git blob 前缀 `af0b1d5e`、`34639bb8`、`f3ed726d`、`7f5cee10`、`3223d284`、`8d035293`。没有重新评估全部既有软件的漏洞状态。依赖一致性检查与构建许可校验的范围见本地验收报告。
