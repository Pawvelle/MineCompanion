# 从已有蓝图开始制作展示作品

在仓库根目录按[双模式启动说明](../../README.zh-CN.md#快速开始)准备环境。用 `git rev-parse HEAD` 记录作品所用提交。已发布的 v0.2.0-preview.1 安装包不含创造建筑，开发版与旧包版本号相同，请匹配同次构建的 App 与客户端 Mod。

## 先做离线检查

1. 运行 `python -m desktop.app`，选择「创造建筑 → 离线设计」。在「设计选项」关闭自动勘测与联网查资料。通过「导入蓝图」打开下列文件。
2. 查看三维预览、立面和剖面。通过「更多」检查构件、保存当前视图，或导出 Java 结构 `.nbt` 与 Sponge v3 `.schem`。独立文件传递几何与材料，不携带可编辑程序、构件索引、会话或施工授权。地基与入口的现场调整另见施工计划。
3. 需要复用设计过程时，在「建筑档案」查看原生版本，在「任务记录」恢复可续改任务。用户目录中的本地档案不随源码分发。请另存新版本，保留原始文件与出处。

| 资产 | 内容与验证方式 |
| --- | --- |
| [星潮观测馆](showcase/observatory.nbt) | 25 × 25 × 28，4,368 格。[绘图程序](showcase/observatory.drawing.txt)与[历史证据](showcase/evidence.json)可供核对。运行 `python -m pytest -q tests/test_architect_harness.py -k observatory` 离线重放。 |
| 巴黎圣母院 [NBT](high-fidelity/blueprints/paris-144.nbt) · [Sponge](high-fidelity/blueprints/paris-144.schem) | 72 × 144 × 190，130,722 格。要用命名构件，选「复刻地标 → 巴黎圣母院」并核对高度 144。[设计记录](high-fidelity/README.md)保留轮次与参考尺寸。 |
| [游戏截图与场地](SHOWCASE.md) | 巴黎圣母院自然地形实机截图采用高 120 格的版本，主体 92,458 格。观测馆预览与游戏画面各有标注，引用时保留来源。 |

## 开发入口与验收

- [Harness](AGENT_HARNESS.md) 管理任务、草稿和恢复。[建筑 SDK](BUILDING_SDK.md) 的 `compile_program(name, source)` 解释受限绘图文本，`compile_drawing(name, recipe)` 编译声明式配方。禁止把绘图文本作为宿主脚本运行。[格式实现](../../companion/architect/formats.py)支持受限无实体结构，游戏写入另有材料白名单。
- 用[独立参考](COMPARISON.md)和多视角检查比例与细节。保留参考来源、程序或配方、蓝图、视图、修改说明和评价。标明离线重建、直接设计、Agent 生成和 Mock 的区别。世界回读单独报告，不能据此判定建筑还原度。
- 联网设计前另行确认后端、发送内容和本轮预算。施工使用有备份的独立临时单人世界，停用生存伙伴，按[勘测与审核流程](ACCEPTANCE.md)逐计划授权。回滚另行确认。没有可沿用的历史推理或施工授权。
