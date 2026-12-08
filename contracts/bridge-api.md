# Bridge HTTP JSON 协议

Python 启动 Bridge 后从 stdout 的 `BRIDGE_READY <port>` 读到临时端口。监听地址为 `127.0.0.1`。每次请求使用进程专用的 `Authorization: Bearer <token>`。失败响应形如 `{"error":"DISCONNECTED"}`。

| 方法和路径 | 请求与响应 |
|---|---|
| `GET /health` | `connected`、`session`、可空的 `error` |
| `GET /state` | `connected`、`username`、`version`、`position`、`health`、`food`、`inventory`、`players`、`action` |
| `GET /capabilities` | 操作字典及持续、取消属性 |
| `GET /events?after=0` | `{"events":[...]}`，各项为 `{seq,session,type,data}` |
| `POST /chat` | `{"text":"你好"}`，成功返回 `{"sent":true}` |
| `POST /actions` | 提交动作，返回动作快照。新请求 202，同 ID 同参数重试 200。 |
| `GET /actions/{id}` | 查询动作快照，未知 ID 返回 404。 |
| `POST /actions/{id}/cancel` | 清除目标及移动控制，返回终态。先到的取消会预留该 ID，后到的提交返回 cancelled。 |

跟随请求示例为 `{"id":"0123456789abcdef0123456789abcdef","name":"follow","arguments":{"player":"Steve"},"timeout":1800}`。ID 为 32 位小写十六进制，timeout 单位秒，取 1 至 3600。动作快照形如 `{"id":"0123456789abcdef0123456789abcdef","name":"follow","status":"running","reason":null}`。

状态依次经过 `accepted`、`running` 及 `succeeded` / `failed` / `cancelled` / `timed_out` 中的终态。跟随是持续动作，Bridge 确认已设置目标后返回 running，靠近目标不会清除持续动作。目标不可见、无可通行路径或断线会进入 failed。超时会清空目标并进入 timed_out。聊天不会等待动作完成。

事件类型为 chat、action、connection，在 Bridge 进程范围内单调递增，新 Minecraft 连接产生新的 session。chat 数据含 player 和 text，身份取连接玩家表中的 UUID 映射。最近 512 个事件可轮询，客户端按观察到的最大序号前进。Bridge 保留最近动作和取消记录，最多 512 条，重启后由新进程提供独立缓存。重试应复用原 ID。

未授权返回 401。非法 ID、参数、光标或聊天内容返回 400。同 ID 改变参数或断线时发聊天返回 409。已接收却无法执行的动作以 failed 及 reason 返回，例如玩家不在可见范围、游戏断开、或已有动作占用。库存是 `{name,count}` 列表，玩家列表来自可见玩家实体，坐标为 `{x,y,z}`。断线时健康、饥饿和坐标均可为 null。
