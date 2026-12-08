# 架构

```mermaid
flowchart LR
    LAN["Minecraft Vanilla LAN"] <-->|Minecraft 协议| Bridge["Node.js Mineflayer Bridge"]
    Bridge <-->|回环 HTTP JSON| Game["Python GameClient"]
    Game <--> Agent["Agent"]
    Agent --> Gateway["ModelClient"]
    Gateway --> Local["本地 llama.cpp"]
    Gateway --> API["OpenAI-compatible API"]
    Agent --> Registry["SkillRegistry"]
    Agent --> Memory["JSON Memory"]
    Registry --> Scheduler["TaskScheduler"]
    Scheduler --> Game
```

`main.py` 合并默认配置、版型配置、自定义配置以及 CLI 参数，管理子进程和连接。Full 和 Lite 使用相同的入口、技能、调度、游戏协议及测试，版型描述资源是否随发行物提供。Play 启动 Bridge，Mock 使用同一接口的内存替身。Bridge 和本地推理监听回环地址，Bridge 的随机 Bearer 凭证按进程生成，在线模型密钥仅供 API 客户端使用。

`Agent` 轮询聊天事件，读取世界快照及该玩家的有限记忆，提交当前注册技能和输入给模型。统一 `Decision` 指定中文回复、候选技能及参数。注册表按权限、参数 Schema 和超时执行技能。失败时最多三步，模型可根据实际错误调整，重复决策中止。状态回复由实际快照生成，连续行为回复按 Bridge 确认的运行状态生成。

Local 与 API Provider 使用相同 OpenAI-compatible 协议和 Pydantic 决策校验。本地要求结构化 JSON，关闭思考。在线优先使用 JSON Schema，服务拒绝该格式时要求普通 JSON 并执行同样的本地校验。设置有限重试和整次决策超时。API 模式只创建 HTTP 客户端。Local 模式由 Python 监管子进程和回环健康检查。

调度器持有互斥动作 ID。持续动作在运行确认后由后台协程监控，所以聊天和状态查询能继续处理。停止先递增指令代际再请求取消，已经在推理中的旧动作因此失效。Bridge 用动作 ID 去重，通过取消记录处理先收到取消再收到旧动作的情况。跟随用 Pathfinder 动态目标，取消清空目标与控制状态。连接会话变更时取消旧动作，重新生成后等待新指令。持久记忆是有界本地 JSON，使用原子替换。
