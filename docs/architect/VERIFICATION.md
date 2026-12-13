# 交付和发行验证记录

第三阶段的最新验证与现场限制见 [端到端验收](END_TO_END_VALIDATION.md)。

> 以下记录首轮基线。第二轮的巴黎圣母院、面片体素化、构件与模型能力见[高精度实验和审查](high-fidelity/AUDIT.md)。

本轮核对日期为 2026 年 12 月 13 日。分支 `feature/architect` 以
`7793e3fbf1848845a3e51e3f95db368e252a6517` 的 main 为基线，开始时工作区干净。
保留客户端 v0.2.0-preview.1、Mod 0.1.14 及原有依赖、锁文件、CI、发行流程。
本轮仅在本地提交，未发布安装程序，未修改个人游戏实例或正式世界。

[运行指南与架构](ARCHITECTURE.md) · [逐项迁移状态](FEATURE_PARITY.md) · [十座地标与性能](VALIDATION.md)
· [资料与算法](LANDMARKS.md) · [实机接口](FABRIC.md) · [模型配置与限额](DEEPSEEK.md)

## 可验证范围

| 层级 | 结果与边界 |
| --- | --- |
| 已实现 | PySide6 建筑工作台、地标资料、参数族、离线设计和模型配方、地理轮廓、网格和蓝图导入、预览、审查、档案、集成服务器施工、验收和按计划撤回。 |
| 离线验证 | 蓝图变换、格式往返、比例和标志性构件、合成网格、条件规则、采样统计、独立参考对比、桌面渲染和恶意输入拒绝。Celestial Forge 单文件在隔离环境中调用，三项内存 API 使用替身。实际覆盖见[示例对照](FEATURE_PARITY.md#celestial-forge)。 |
| Mock 验证 | HTTP 模拟模型和模拟游戏端覆盖工具回传、预算、图像、错误和中断，MockController 覆盖桌面交互。模拟模式不会发起施工。 |
| 真实资料访问 | 两次地标实测均成功加载十份有署名的 Commons 缩略图。来源、估计及许可见[资料档案](LANDMARKS.md)。未取得独立测绘网格。 |
| 真实 DeepSeek API | 未授权付费调用，未读取个人密钥、查询真实账户或执行推理。实机与离线地标流程的模型请求、Token 和模型费用均为零。 |
| 真实 Minecraft 26.1 | 临时集成服务器中两轮十例，各核对 178,987 个目标格，施工和撤回均无目标差异。另测七次合成输入与自由设计，验证暂停、重开、取消、跨进程续建和重新审批。授权由测试程序通过 Qt 确认框提交。详见[首轮](evidence/measurements.json)和[复测](evidence/verification.json)。 |
| 尚未验证 | 真人逐项授权体验、独立测绘和盲评、自然复杂地形大规模施工、Windows 原生安装、真实账号与 LAN、第三方权限插件、外部服务账单、异常断电及旧备份恢复。 |
| 尚未完成 | Workbench 全量对等、任意名称自动搜齐多模态资产、任意模型修复与贴图、Litematica 多区域读写、全部方块状态和实体施工、自动复杂场地整形、完整建筑物理与可达性推演、全世界原子快照和通用自动审美修复。 |

## 软件回归

测试在隔离的 MineCompanion 用户目录运行，使用 macOS arm64、Python 3.12.16、
Node 22.23.5、PySide6 6.11.1、JDK 25.0.3 与 Gradle 9.8.2。
Qt 使用 offscreen，禁止写入系统凭据库并启用 `MC_TEST_BRIDGE=1`。
已有 Bridge 依赖来自原工程。各套测试包含关系不同，不能简单相加。

| 检查 | 结果 |
| --- | --- |
| main 基线 | Python 547 通过、4 项原生 Windows 跳过，Node 40 通过，Ruff 无 lint 错误。 |
| 最终 Python 全量 | 833 通过、4 项跳过。耗时 42.71 秒。companion 和 main 合计语句覆盖率 88.30%，未计桌面、JS 和 Java。 |
| 桌面 | 新增五项 Qt 交互测试，包括档案、模型设置、图像隐私、同源拒绝与参考比较。完整套件包含既有生存、调度、记忆、原生桌面和分发脚本测试。 |
| Bridge | JavaScript 语法检查通过，40 项 Node 测试全部通过。Python 也运行了现有真实 Node Bridge 断开状态测试和感知回传。不代表真实账户登录或 LAN 成功。 |
| Fabric | 离线重新编译并执行 48 项 JUnit，无失败或跳过。实机使用独立 Loom 测试世界，未发送管理员指令。 |
| 静态检查 | `ruff check .`、本分支 37 个 Python 文件的格式检查、`pip check`、Git 差异空白与负责人路径检查通过。全库格式检查另列出基线文件 `companion/mcdata.py`、`scripts/freeze.py`、`tests/test_embodied_goals.py`，未改动它们。 |

在仓库根目录复核自动化结果。运行前需按项目现有方式准备好开发环境及 Bridge 依赖。
以下是本轮用的 POSIX 命令，Gradle 离线模式需要已有缓存。

```sh
export MINECOMPANION_HOME="$(mktemp -d)" MINECOMPANION_NO_KEYRING=1
export MINECOMPANION_PYTHON="$(command -v python)" QT_QPA_PLATFORM=offscreen MC_TEST_BRIDGE=1
export COVERAGE_FILE="$MINECOMPANION_HOME/.coverage"
python -m pip check
ruff check .
git diff --name-only -z origin/main...HEAD -- '*.py' | xargs -0 ruff format --check
python -m pytest -q -ra --tb=short --cov=companion --cov=main --cov-fail-under=60
for file in bridge/index.js bridge/perception.js bridge/actions/*.js; do
    node --check "$file" || exit 1
done
node --test --test-timeout=15000 tests/node/*.test.cjs
(cd client-mod && ./gradlew --offline --no-daemon build --rerun-tasks)
git diff --check origin/main...HEAD
python scripts/check_paths.py lead --base origin/main --head HEAD
```

## 本机构建

| 平台 | 实际结果 |
| --- | --- |
| macOS Apple Silicon | 完成原生 App 组装、资源与 Mach-O 审计、临时本机签名及严格签名核验。两次独立冒烟均通过。保留在忽略目录 `build/architect/86f8c06/MineCompanion.app`，磁盘占用约 261 MiB。没有制作 DMG、Developer ID 签名、公证或发布。 |
| Windows x64 | 当前主机无法运行原生测试。仅执行可在 macOS 运行的分发逻辑检查。未构建或验收 Windows 安装包。 |
| Windows ARM64 | 同样未经原生构建或实机验证。不能沿用此前发行版结论。 |

本机包来源为干净提交 `86f8c06ffe81c226c070703eb71c8bdcef83711c`。
之后只增加文档、复测证据和测试。使用既有便携构建环境 Python 3.13.17、
PyInstaller 6.22.3 和原项目的 `scripts.freeze.assemble`。工作目录、资源缓存和输出
重定向到临时目录以保护已有安装包。使用同一 Gradle 构建的 JAR，按锁文件执行离线
npm ci，禁用安装脚本。运行既有的引擎源码构建、许可和 SBOM 生成、资源检查及
`scripts.macos_audit.audit_macos`，以 `scripts.release.sign_mac(app, "-")` 做本机签名。
保留副本经 `codesign --verify --deep --strict` 和资源审计，内置 JAR 与本次实机文件字节相同。

两次 `--smoke-test` 分别从组装目录和移动后的含空格及中文的路径运行，使用新的临时 HOME、
禁用系统凭据、PATH 指向不存在的目录。验证引擎版本、26.1 数据、断开的 Bridge、
Fabric 资源、桌面打开与退出、离线 32 格胡夫金字塔首帧及无施工权限。
两次蓝图摘要均为 `b57d899820c9fd49f033c30faf8ec6d8ee4887623b14f5d2177b1f8d193c62d4`。
打包版 Bridge 首次准备会按原项目机制获取校验过的外部游戏数据，整个冒烟过程需要网络。
未提供模型权重，未测试本地推理。游戏全流程使用桌面源码及同一 JAR，打包版仅做上述冒烟。

## 交付与负责人复核

* [依赖审计](DEPENDENCY_AUDIT.md)中上游 Workbench 技能锁有四个高风险包，未引入。
  既有 Bridge 锁有六个中等风险包，涉及同一 uuid 依赖链。共享依赖仍需另行评估更新与认证回归。
* 保留原版资料与推演部分的区别。建议先检查悉尼壳顶、祈年殿基座与高度口径、伊丽莎白塔低分辨率钟面。
  需要独立参考资料和人工审批才能给出更强的外观结论。实际回读成功不能替代此项。
* 核准真实账户、预算和可发送资料后才能做真实模型验收。生产使用前还需原生 Windows 验证、
  专用世界备份和权限策略复核。当前实现仅覆盖自有集成服务器的受限施工场景。
* 完整提交记录保留在分支。以下命令固定起点，包含本地提交、文件统计和审查差异。

```sh
base=7793e3fbf1848845a3e51e3f95db368e252a6517
git log --reverse --format='%H %s' "$base"..feature/architect
git diff --stat "$base"...feature/architect
git diff "$base"...feature/architect
```
