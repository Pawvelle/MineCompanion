# Python 在项目中的应用与课程知识对应

## 1. Python 承担的不是“调一个 API”，而是整条后端

仓库规则写明：Python 实现 Agent 和技能，JavaScript 只做 Mineflayer 适配，桌面使用 PySide6。按当前源码，Python 覆盖：

- 进程入口与配置
- 模型网关
- Agent 主循环
- 规划、验证、记忆、生存
- 技能注册与调度
- Bridge 进程管理和 HTTP 客户端
- 客户端 API
- 桌面窗口与后台 worker
- 安装、打包、路径检查和测试脚本

Java 负责游戏内 UI，JavaScript 负责进入世界后的动作执行。Python 是课程分析的主语言，因为它连接了用户输入、模型和游戏。

## 2. 语言特性如何落到代码

### 2.1 类型标注与数据类

核心接口普遍使用类型标注。`ControllerStatus`、`SkillContext`、`TaskPlan`、`VerificationOutcome` 使用 `dataclass`。不可变上下文用 `frozen=True`，避免技能执行中被悄悄改写玩家身份或代际。

这对应课程中的“用类型表达接口”，也方便测试构造假状态。

### 2.2 Pydantic 严格模型

`StrictModel` 设置 `extra="forbid"` 和 `strict=True`。配置、游戏快照、动作、技能参数和模型决策都先校验再使用。配置校验失败时，错误信息只保留字段路径，避免把用户填入的 API Key 打进异常文本。

这对应课程中的输入校验、防御式编程，以及“边界上解析，内部用结构化对象”。

### 2.3 asyncio 并发

Agent、Controller、模型 HTTP、Bridge HTTP、动作等待都是协程。`Agent.run` 用任务集合限制同时处理的聊天数量，并为生存检查、自动跟随、恢复和待办队列使用具名后台任务。关闭时取消这些任务，并在时限内等待退出。

`TaskScheduler` 用 `generation` 和 `asyncio.CancelledError` 处理抢占。模型决策也登记到同一代际，停止时可以取消在途推理。

这对应课程中的事件循环、协程取消、超时和共享状态保护。项目没有把规划改成多线程抢同一份游戏连接。

### 2.4 上下文管理器与资源所有权

`processes.bridge` 和 `model_provider` 使用异步上下文管理器。启动失败或会话结束时，只回收本次持有的子进程。Windows 上还使用 Job Object 约束子进程树。`main.py` 的客户端凭证文件在退出时删除。

这对应文件、进程和网络资源必须成对释放的工程要求。

### 2.5 协议与可替换实现

`GameClient` 和 `ModelClient` 是 `Protocol`。生产代码走 HTTP 实现；测试和 Mock 演示可以换成内存替身。`ApplicationController` 与 `MockController` 共享桌面合同。

这对应面向接口编程，也解释了为什么课程实验可以先在无 Minecraft 的情况下检查权限和停止。

### 2.6 标准库与少量第三方库

运行时第三方依赖保持克制：`httpx`、`pydantic`、`PyYAML`、`python-dotenv`、`aiohttp`。桌面另需 PySide6 和钥匙串库。JSON、哈希、路径、日志、正则、队列、密钥生成都使用标准库。

没有把 LangChain 一类框架当作运行时依赖。课程里学过的模块化、异常处理和测试，在这个仓库里是直接可见的。

## 3. 软件工程结构

### 3.1 分层与目录规则

根目录 `AGENTS.md` 规定公共接口、依赖、Bridge 核心和发布流程由负责人维护。桌面、技能、Bridge 动作各有自己的目录规则。`scripts/check_paths.py` 按角色检查 PR 改动路径。课程文档任务本身也不应越界去改这些核心文件。

### 3.2 合同先行

`contracts/` 把 Controller、Bridge、技能和客户端 API 写成可核对的输入输出。示例 JSON 用于客户端反序列化。实现可以演进，但课程分析应以当前代码和合同共同核对；若合同段落落后于 `catalog.py`，要明确写出差异。

### 3.3 配置与密钥

YAML 分层合并，冻结安装后把记忆改到用户目录。密钥用 `SecretStr`，在线密钥按供应商和规范化服务地址隔离，系统凭据不可用时只留在内存。测试要求设置 `MINECOMPANION_NO_KEYRING=1`，禁止把真实凭据放进仓库。

### 3.4 测试分层

`docs/DEVELOPMENT.md` 区分：

- pytest：Agent、权限、规划、记忆、桌面
- Node 测试：Bridge 动作
- Gradle：Fabric 客户端
- 本地模型脚本：真实推理 + Mock Bridge
- 真实 LAN：必须单独记录

Mock 必须标明。课程报告若引用历史测试，也要沿用这套分层，不能把 Mock 通过写成实机通过。

### 3.5 可观测性

Controller 保留最多 200 条内存日志。任务事件带 `id`、`run`、步数、模型调用次数和 token 计数。这些字段用于面板和排错，不是对外承诺的性能基准。

## 4. 与 Python 课程知识点的对应表

| 课程常见主题 | 项目中的落点 |
| --- | --- |
| 函数、模块、包 | `companion` 包按职责拆分，技能按文件注册 |
| 面向对象 | `Agent`、`TaskRunner`、`ApplicationController` 持有协作对象 |
| 异常处理 | `GameError`、`ModelError`、超时、取消错误向上收敛为可读失败 |
| 文件与 JSON | 记忆原子写入、模型清单、发现文件、客户端凭证 |
| 正则表达式 | 停止、恢复、记忆指令、物品意图、假设句 |
| 数据结构 | `deque` 保存日志、计划历史、待办；字典做库存归一 |
| 面向对象中的组合 | Controller 组装 Agent，Agent 组装 Runner、Verifier、Memory |
| 网络编程 | 回环 HTTP、WebSocket 客户端 API、OpenAI 兼容推理接口 |
| 并发 | asyncio 任务、锁、超时、取消 |
| 第三方库 | Pydantic 校验、httpx 异步 HTTP、PyYAML 配置、PySide6 界面 |
| 测试 | pytest 异步测试、Mock、覆盖率门槛写在开发文档中 |
| 软件工程规范 | PEP 8、行宽 100、Ruff、合同、路径检查、禁止伪造结果 |

## 5. 一个适合课堂讲解的 Python 切片

`companion/registry.py` 很适合作为课堂代码：

1. 用 dataclass 保存技能定义。
2. 用 Pydantic 校验参数。
3. 先查权限和代际，再执行。
4. `asyncio.timeout` 限制技能时长。
5. 超时后按技能声明的取消方式收尾。
6. 捕获 `GameError` 和其他异常，返回统一的 `SkillResult`。

这段代码同时出现了类型、校验、权限、超时、取消和统一返回值，而且不依赖 Minecraft 画面就能讲清楚。真正的游戏效果仍要到 Bridge 和实机里看，课堂上应把“技能边界正确”和“世界里做成了”分开。

## 6. Python 侧已经实现、但课程中不应夸大的部分

- 在线模型适配器的代码存在；既有审计写明在线检查主要靠 HTTP 替身，未把付费服务的可用性写成已验证。
- 桌面、打包和跨平台脚本属于 Python/安装工程，不等于每一台 Windows 个人电脑都已完成现场验收。
- `scripts/` 中的评估脚本可以复现仓库记录的模拟评估，本次课程文档工作没有运行它们，因此不把脚本存在写成“本次复测通过”。

Python 在本项目中的价值，是把不确定的模型输出收进可测试、可取消、可核验的程序结构。这正是课程从“能跑的脚本”走向“能维护的软件”时需要看到的部分。
