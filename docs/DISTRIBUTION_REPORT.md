# MineCompanion v0.2.0-preview.1 验证范围

## 公开预览版

[安装包与 SHA256SUMS](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1) 对应[构建提交 91f2a8c](https://github.com/Pawvelle/MineCompanion/commit/91f2a8cb05700aa4fa01525e001a303d01ff209e)。安装程序内部版本为 `0.2.0`。本次保留模型和 Agent 协议，调整首次连接依赖、Windows 系统运行库及同一版本推理引擎的编译选项。[再分发说明](DISTRIBUTION_LICENSES.md) · [教师验收指南](COURSE_ACCEPTANCE.md)

| 安装包 | 字节 | 验证范围 |
| --- | ---: | --- |
| macOS ARM64 | 102,154,273 | 本机 M4。DMG 校验、挂载安装、移动、无模型启动、Mod 修复及回滚、真实 GGUF 推理，Metal 卸载 33/33 层。另在禁外网和源码访问的副本上测试推理与已缓存的 Bridge，并替换 Qt offscreen 平台插件，确认加载后可启动。 |
| [Windows x64](https://github.com/Pawvelle/MineCompanion/actions/runs/49072524655/job/150949379378) | 64,226,544 | Windows Server 2025 托管运行器。安装、修复覆盖、卸载、用户数据保留、真实模型下载、CPU 推理与微软运行库下载校验。 |
| [Windows ARM64](https://github.com/Pawvelle/MineCompanion/actions/runs/49072524655/job/150949379405) | 57,649,644 | Windows 11 Arm 托管运行器。同上，x64 向导使用仿真，客户端和引擎为 ARM64。 |

两项 Windows 测试都在已装兼容运行库的机器上完成。另由实际 Setup 下载并校验微软安装程序，校验后退出，没有在运行器上执行第三方安装。缺少运行库的新机仍需[交互式验收](WINDOWS_LICENSES.md#verification-on-disposable-windows-accounts)。未完成个人 Windows 电脑和双账号游戏联机验收。Mac 仅有 ad hoc 签名，未经公证。Windows 安装包未签名。

三个安装包使用同一提交，均不含权重。Mac 的发行 DMG 在本机使用带完整依赖声明的 CPython 构建。Windows EXE 来自上述作业。三份 CycloneDX 1.6 清单通过对应 JSON Schema 验证。各平台随附独立声明和共用的五份 Qt 源码。完整性校验只证明文件与此次发行一致，不能代替发行者签名。

## 前期候选测试

以下记录只对应当时的候选构建。本次未改变的游戏行为沿用这些验收结果。

### 客户端和模型

| 验证对象 | 已观察到的结果与边界 |
| --- | --- |
| 源码回归 | Python、Qt、Node 和 Fabric 测试分别覆盖路径、进程清理、模型下载、游戏动作和客户端协议。模拟下载、Mock Bridge 与真实游戏分开统计。[开发验证入口](DEVELOPMENT.md#验证入口) |
| macOS ARM64 | Apple Silicon 本机预检从 DMG 安装，验证无模型启动、中文和空格路径、移动后启动，以及隔离实例中的真实 JAR 安装、回滚、修复和备份。另一次安装版测试禁止访问源码及外网，M4 上使用 Metal 完成本地推理。 |
| Windows x64 和 ARM64 | [早期 0.2.0 构建](https://github.com/Pawvelle/MineCompanion/actions/runs/49065455409)在对应架构的托管运行器上执行安装、覆盖、启动、静默卸载和数据保留检查。两种架构都用完整校验的外部 GGUF 完成安装后 CPU 推理。ARM64 的安装向导使用 x64 仿真。该结果仅对应当时的构建。 |
| 模型管理 | 源码 Qt 界面已实测下载、暂停、重开续传、校验和立即推理。macOS 预检的安装版也实际触发了取消和暂停。完整安装版下载须单独查看该构建的 `--download` 结果。 |
| 在线配置 | 使用合成密钥验证服务地址隔离和配置文件不含明文密钥。内存后端测试不能证明系统凭据库已持久保存。未调用付费推理服务。 |

[构建手册](DISTRIBUTION.md#安装后测试选项)区分无模型启动、外部模型推理及安装后下载。完整下载须与[模型清单](../models/manifest.json)所列的固定版本、3,032,091,584 字节和 SHA-256 一致。续传起点须匹配暂停时的字节数，随后检查立即推理、覆盖安装后复用和外部文件导入。只有限制了外网访问的测试才能证明断网推理。

### Minecraft Java 26.1

在 macOS 的独立 Loom 实例中，Fabric Loader 0.20.1 加载了桌面应用内的伙伴 Mod 0.1.14 和 Fabric API 0.145.1+26.1。测试驱动通过正常游戏菜单及按键映射操作，仅开放本机回环连接，保留原有认证要求，关闭作弊。

- 新建生存存档、退出后重进、再新建另一存档。三次均打开 G 和 Y 面板，经游戏菜单开放 LAN。桌面发现服务识别各次端口，另用安装包内的 Node 协议组件查询到游戏版本。
- 用实际发现的存档标识直接调用记忆服务写入测试标记。重进原存档可读回，另一存档不会带入。未通过伙伴对话写入。
- 真实 Mod 自动连接空闲的 Python 控制器。更换服务端口和会话后，WebSocket 自动重连。退出后临时凭据已清理，测试游戏进程未残留。

测试世界需要认证，缺少独立授权的伙伴账号。未验证伙伴实际加入、实时对话、跟随、导航、采集合成、交付、任务恢复与生存行为。相关自动化动作测试不能代替[真实游戏验收](client/acceptance.md)。

## 尚待实机验证

托管运行器或限制 PATH 的开发机仍有预装工具。需在全新消费级设备上复核图形安装、系统安全提示、缩放和主题、重启、跨版本升级与交互卸载。macOS 仅有 ad hoc 签名，未经 Apple 公证。Windows 安装程序未签名。请保持 Gatekeeper、SmartScreen 与防火墙开启。详见[实机步骤](DISTRIBUTION.md#负责人验收步骤)。
