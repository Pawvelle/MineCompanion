# 游戏内客户端 API v1

与游戏协议分开运行。使用 `python main.py --edition full --port <LAN端口> --owner <玩家名> --client-port 0 --no-native-chat` 启用。自动选择的端口及独立随机令牌写入终端指出的 `.local/client-v1-<端口>.json`，文件权限为 0600，正常退出时删除。如需兼容游戏聊天，可以省略最后一个参数。客户端发来的消息无论如何都由 API 回复。服务固定监听 IPv4 `127.0.0.1`。HTTP 及 WebSocket 都带 `Authorization: Bearer <token>`，Host 使用实际 `127.0.0.1:<端口>`，不发送 Origin。令牌授予当前进程中的玩家所有者权限，模型 API Key 和 Bridge 令牌不参与此接口。

| 请求 | 语义 |
|---|---|
| `GET /v1/snapshot` | 返回进程 `session`、当前 `seq`、连接、坐标、维度、健康、饥饿、库存、装备及活动或暂停任务。 |
| `GET /v1/chat/history` | 最近最多 200 条玩家消息和已核实的完整回复，按原事件序号排列。 |
| `GET /v1/config` | 读取 `native_chat`、`max_steps`、`eat_threshold`。 |
| `GET /v1/events?session=…&after=…` | WebSocket 只读订阅。每条事件为 `{session, seq, type, data}`。初次连接省略 session 以获取快照。 |
| `POST /v1/commands` | 所有命令经 HTTP JSON 发送，包含 `session`、`id`、`type`，以及该命令的额外字段。 |

`chat.send` 携带 `text`（1–512 字符），`task.stop` 无额外字段，在返回前请求 Bridge 确认取消，`task.resume` 无额外字段，排队复查暂停任务、所需协助和当前危险。 `config.update` 携带 `config` 对象，支持部分更新上表的三个公开字段。配置更新作用于本进程，`max_steps` 用于新目标。

消息 ID 是客户端生成的 8–64 位 ASCII 字母、数字、下划线或短划线。重试使用同一 id 和完全相同的请求。最近 4096 个成功接收的 ID 在同一会话去重。已接收但尚未执行的聊天和恢复返回 202，重复返回 200。同 ID 内容冲突或进程会话已变化返回 409。在客户端确认收到完整回复前，保留原 id 及会话。进程重启需先读快照再决定是否重新发送命令。

客户端以最后成功消费的序号重连。同一会话且光标在最近 512 条事件内逐条重放。光标太旧、属于其他会话或缺失时，发 `state.snapshot`，客户端以快照序号继续并按需拉取历史。WebSocket 连接关闭不会取消目标。旧序号或与已应用事件重复的消息应丢弃。

- `chat.received` 回显来源为 `client` 或 `vanilla` 的输入。
- `chat.delta` 携带已审核正文。本版 ModelClient 以完整 JSON 返回，所以作为一段可显示文本发送。
- `chat.completed` 使用与输入相同的 id（主动通知会有独立 id），终态为 `completed` 或 `interrupted`。完成消息携带 `text`。
- `agent.status`、`agent.health`、`agent.inventory`、`agent.equipment` 分别报告快照字段变化。
- `inventory_slots` 是快照和 `agent.inventory` 的可选兼容扩展，返回真实玩家库存窗口中已占用的槽位。每项含 `slot`、`name`、`count` 和可选 `durability_remaining`。空槽不发送，沿用原本的 `inventory` 聚合来源和形状。`equipment` 使用 `hand`、`off-hand`、`head`、`torso`、`legs`、`feet`，空槽省略。
- `task.started`、`task.progress`、`task.completed`、`task.failed`、`task.paused`、`task.cancelled` 携带目标 id 和运行编号，恢复时目标 id 保持不变。涉及投掷交付的终态会带 `received`。仅当其为 true 时才有接收者拾取确认。`task.stopped` 确认停止请求，`task.resume_rejected` 表示当前无法安全恢复。
- `task.help_requested` 使用相同的目标 id，附带 `goal`、`help` 和可直接显示的 `text`。快照的 `task.status` 此时为 `waiting_for_player`，含 `task.goal`、`task.steps` 及 `task.help`。协助类型当前为 `tool`、`materials`、`mine`、`route`、`player`、`safety`。当对应的领路动作正在运行时，快照还包含 `task.skill`。
- `task.progress` 可带 `text`，用于展示当前尝试的活动。完成或等待结果以对应终态、协助事件和聊天正文为准。客户端应使用 `text` 渲染对话，在任务面板内使用结构化的 `skill` 和 `help` 字段。
- 通过 `chat.send` 发送「继续」会检查协助是否落实。「跟我去」可以为等候矿点、路线或玩家的任务启动对所有者的跟随。可提供当前维度 32 格以内的坐标，例如「矿洞在 -30 64 12」。所有这些操作沿用原有授权和取消机制。普通聊天回复由接口直接返回。可观测的工具、材料或危险解除可以触发主动恢复。显式停止后仍需玩家请求恢复。
- `config.updated` 回报更新后的公开配置。工具回执、日志、异常详情及密钥留在后端。
