# MineCompanion Architect · 巴黎圣母院

**可用成果**　主堂高 144 格，共 130,722 个方块。可在「建筑工作台 → 真实建筑复刻」
输入「巴黎圣母院」生成带 14 个可选构件的方案。关闭自动勘测即可离线查看。
[Java NBT](blueprints/paris-144.nbt) 和 [Sponge v3](blueprints/paris-144.schem)
均已重新导入并核对所有坐标、材料和外框。独立文件不含原生构件索引、游戏授权或施工档案。
需要局部换材时请在 App 生成原生方案。

![第一行旧版 64、144 格，第二行原版 Workbench 和 MineCompanion 的 Codex 实验](views/compare-oblique.jpg)

**结论**　首轮地标主要依赖名称确认和预设参数族。对旧版删去说明与图片网址后几何零变化。
把同一算法从 64 提到 144 格，独立探针从 6 项提高到 7 项。改变分解、几何和迭代后，
Codex 的两条 144 格路线都通过 15 项。两版在窗花、东端小堂、雕像和拱顶等处仍有明显误差。
暂缓把这套效果推广到埃菲尔铁塔、伊丽莎白塔和悉尼歌剧院。

## 交付导航

| 需要核对的内容 | 入口 |
| --- | --- |
| 旧系统究竟做了什么，问题如何定位，哪些能力可以复用 | [源码审查、消融和架构边界](AUDIT.md) |
| 历史版本、官方尺寸、照片、历史图纸和误差 | [研究资料和预先冻结的 ND-West-1](REFERENCE.md) |
| A 原版构建和审核 | [实验 A](WORKBENCH_A.md) · [原版 Recipe 与两次修改](a/RECIPE.md) · [依赖审计和工具调用](a/REVIEW.md) |
| B 的五次设计、全部视角、消融、实施和复现 | [A/B 报告](EXPERIMENT.md) · [14 项构件明细](design.json) · [归档输入](blueprints/) |
| 建筑还原度 | [逐处实景复核](VISUAL.md) · [11 组测量和相机](views/benchmark.json) · [73 个高度](resolution.json) |
| 施工一致性 | [三次临时世界结果](verification.json) · [安全与回滚边界](../FABRIC.md) |
| 模型、工具、几何和局部修订 | [配方协议与三联窗实验](DSL.md) · [模型设置](../DEEPSEEK.md) · [构件检查面板](component-inspector.png) |

[正面](views/final-west.jpg) · [侧面](views/final-side.jpg) · [背面](views/final-east.jpg) ·
[鸟瞰](views/final-aerial.jpg) · [西门](views/final-portals.jpg) · [玫瑰窗](views/final-rose.jpg) ·
[飞扶壁](views/final-flyers.jpg) · [后殿](views/final-apse.jpg) · [中殿纵剖](views/final-nave.jpg) ·
[平面](views/final-plan.jpg)

## 使用和权限

* 120–192 格整数高度启用精细方案。地面不足时仅尝试少量较低精细档，逐档重新检查。
  低于 120 格保留旧几何。更高分辨率需要另评估 25 万格和现场加载范围。
* 「光影」显示方向光与凹部遮蔽。配合正侧背、剖面和层高滑条检查局部。
  「更多 → 检查与调整构件」可查看西玫瑰等单独构件并按掩码换材。
  自由配方可修改具名构件的声明。另存后在「版本差异」查看影响，重新勘测再审批。
* 「更多 → 模型另行设计或续改」对地标使用带来源的证据摘要独立设计，
  对已存配方使用紧凑上下文继续。专用重建没有自动转换成通用 DSL。
  调用前检查服务地址、模型、推理强度、发送内容和预算。模拟模式与零预算禁止推理。
* 真实施工另需现场预检和批准。本轮只在隔离临时世界验证。B5 施工和回滚各核对
  130,722 格，目标差异都是 0。回滚后另有 2,361 格草方块变泥土。请保留独立备份。
  游戏回读无法证明实景还原度，15 项探针也不能证明全楼可用或达到照片级精度。

## 验证记录

2026 年 12 月 13 日，macOS arm64。继承首轮完整标签
`architect-baseline-20261213-58d8164`，保留原有 App、版本号、Bridge、Mod、施工和回滚。
新本地 App 来自干净提交 `a06a8ad`，输出位置为仓库内
`build/architect/a06a8ad/MineCompanion.app`，旧构建仍在。该文件位于 Git 忽略目录。
使用现有冻结流程和已缓存依赖，执行本地 ad hoc 签名、包审计、原位及移动后
`--smoke-test`，验证 arm64、引擎启动条件、建筑预览与 Bridge 断开状态。
再次对落地 App 执行 `codesign --verify --deep --strict`，内置 Mod 与实机版 SHA-256 一致。
未使用开发者身份签名或公证，未创建正式 Release。打包冒烟不等于运行包内真实模型或 LAN。

| 范围 | 结果 |
| --- | --- |
| Python 3.12.16 全套，独立临时用户目录 | 962 通过，4 项原生 Windows 跳过，63.83 秒。companion 和 main 合计覆盖率 89.43%，未计桌面、Java 或 JS。 |
| 建筑桌面离屏复跑 | 21 通过，含局部三维预览、变更、过时响应、无变化付费模拟和授权保护。这些用例也在全套内。 |
| Node 22.23.5 | 40 通过。未使用实时外部服务器或玩家账号。 |
| Fabric 和 JDK 25 | 离线 build 成功，另行强制重跑 test，48 通过，无跳过。实际施工为 Java 26.1 本地集成服务器。 |
| 静态与数据检查 | Ruff、25 个修改过的 Python 文件格式、pip check、差异空白和负责人路径检查通过。77 张渲染图可解码。 |
| 明确未验证 | 真实 DeepSeek、其他远端强模型、真实供应商价格及账单、跨平台安装、第三方插件及 LAN、独立实测网格和人类盲评。 |

```sh
export MINECOMPANION_HOME="$(mktemp -d)" MINECOMPANION_NO_KEYRING=1
export MINECOMPANION_PYTHON="$(command -v python)" MC_TEST_BRIDGE=1 QT_QPA_PLATFORM=offscreen
ruff check .
ruff format --check $(git diff --name-only 58d8164 HEAD -- '*.py')
python -m pip check
python -m pytest -q -ra --tb=short --cov=companion --cov=main --cov-fail-under=60
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && ./gradlew --offline --no-daemon build && ./gradlew --offline --no-daemon test --rerun)
git diff --check origin/main...HEAD
python scripts/check_paths.py lead --base origin/main --head HEAD
```

## DeepSeek 低成本验证计划

本轮未调用收费 API，模型协议由 MockTransport 模拟。Codex 直接操作、离线重放与模拟结果分开。
下一阶段先在明确授权的上限内选定一个开间、一组窗花和一个交叉拱顶。每项冻结尺寸、
材料、镜头和验收条件。先用同一份配方在本地重放，锁定工具误差。再将同一模型的直接输出
与测量后修订相比较，最后保持工具和预算一致只换模型。每次保存失败样本和人工看图记录。
使用官方目录实际列出的 ID，先按现有 DeepSeek 低成本配置试验，禁止自动切换高价模型。

建议首轮每项最多一次初稿和一次修订，按调用前保守预留、返回用量和服务账单分别记账。
优先发送来源摘要、当前构件和小投影。只有明确授权且模型支持时再附图。
若局部设计未超过旧几何或无法稳定重放，停止扩大任务并按资料错误、工具限制、
布局决策、观察缺失、成本中止分类。没有这些对照前，不给出供应商质量排名或整栋费用承诺。
