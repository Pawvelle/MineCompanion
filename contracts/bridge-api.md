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

事件类型为 chat、action、connection，在 Bridge 进程范围内单调递增，新 Minecraft 连接产生新的 session。chat 数据含 player 和 text，身份取连接玩家表中的 UUID 映射。角色死亡时，活动动作以 failed 结束并附带 `data.code = "died"`，连接事件带 `connected = false` 和 `reason = "death"`。重生以新的 connected 为 true 的事件为准。普通断线可缺省 reason。最近 512 个事件可轮询，客户端按观察到的最大序号前进。Bridge 保留最近动作和取消记录，最多 512 条，重启后由新进程提供独立缓存。重试应复用原 ID。

未授权返回 401。非法 ID、参数、光标或聊天内容返回 400。同 ID 改变参数或断线时发聊天返回 409。已接收却无法执行的动作以 failed 及 reason 返回，例如玩家不在可见范围、游戏断开、或已有动作占用。库存是 `{name,count}` 列表，玩家列表来自可见玩家实体，坐标为 `{x,y,z}`。断线时健康、饥饿和坐标均可为 null。

## Phase 2 动作与观测扩展

`GET /capabilities` 列出 `follow` 与 `navigate_to`。后者的 arguments 必须恰含 `x`、`y`、`z` 三个整数，绝对值不超过 30,000,000。坐标是当前维度的绝对方块坐标。Pathfinder 确认机器人到达目标方块后，动作进入 succeeded 并返回 `data.position` 的真实坐标。其他动作也可返回 `data`，无结果时为 {}。旧快照缺少 data 时仍能由 Python 解析。

`GET /state` 增加 `resources` 和 `entities`。资源是已加载区块内约 12 格范围内的有限白名单样本，每项为 name 和 position。实体是 16 格内最近的最多 12 项，包含 name、position、distance 和 threat。threat 只表示已知危险类型，不能作为完整安全判断。断线返回空数组。快照最多缓存约一秒。旧数据缺字段时 Python 默认为空。

在 `bridge/actions/` 新建独立模块，导出 name、continuous、validate(args)、start(bot, args, signal, complete, registerDrain)。validate 应同步返回布尔值。start 可以注册同步 abort 监听以停止底层输入，用 complete(status, reason, data) 报告终态；长动作可在 Promise 完成后回报。操作需要等异步清理时，在启动时用 registerDrain(fn) 注册清理确认，Bridge 释放互斥前最多等两秒，失败时会断开自己的机器人。完成、取消、死亡、断线和超时都进入同一个收尾路径。动作模块由负责人加入 `bridge/actions/index.js` 的显式 allowlist，无需修改路由。长期插件不得在空闲时擅自移动、采集、战斗或进食。

## Phase 4 动作扩展

`GET /capabilities` 现列出 8 项显式注册动作：`follow`（持续）以及 `navigate_to`、`collect_block`、`craft_item`、`smelt_item`、`give_item`、`eat_food`、`explore_area`（有限）。共享辅助函数位于 `bridge/actions/helpers.js`（不作为动作注册）。

| 动作 | `arguments` 严格校验 | 结构化 `data` 输出与失败语义 | `registerDrain` 清理 |
|---|---|---|---|
| `collect_block` | `block`（小写标识符）、`count`（1..64） | 返回 `block`, `collected`, `requested`, `mined_blocks`；缺工具返回 `missing_tool: true`；工具中途损坏但已采集部分方块时返回 `succeeded` 与 `tool_broken: true` | 中止 `bot.stopDigging()` 并清理寻路目标 |
| `craft_item` | `item`（小写标识符）、`count`（1..64） | 返回 `item`, `crafted`, `requested`, `used_table`, `placed_table`；缺台返回 `requires_table: true`；缺料返回 `missing_ingredients: true` | 停止移动并关闭 `bot.currentWindow` |
| `smelt_item` | `input`、`output`、`count`（1..64）、可选 `fuel` | 返回 `input`, `output`, `smelted`, `requested`, `placed_furnace`；缺料/缺熔炉/缺燃料分别返回 `missing_ingredients` / `requires_furnace` / `missing_fuel` | 停止移动并关闭已打开的熔炉窗口 |
| `give_item` | `item`、`player`（1..16 合法用户名）、`count`（1..64） | 显式区分 `dropped_count`、`confirmed_received` 与 `delivery_status`（`confirmed_picked_up` / `dropped_unconfirmed` / `failed`）；机器人自捡回时判定失败 | 停止移动并注销 `playerCollect` 监听 |
| `eat_food` | `{}` 或可选 `food`（可空标识符） | 返回 `food`, `food_before`, `food_after`, `health_before`, `health_after`, `consumed`；自动跳过危险食物（优先安全高饱食度食物），满饥饿失败 | 调用 `bot.deactivateItem()` 并停止移动 |
| `explore_area` | 可选 `target`（可空标识符）、`distance`（4..48） | 返回 `position`, `found_target`, `target_position` 及探索移动距离 `moved` | 停止寻路目标与移动控制 |

`bridge/perception.js` 保持 12 格资源采样与 16 格实体采样，并在位置移动 >= 2 格时使 1 秒缓存失效；当世界中存在 `crafting_table` 或 `furnace` 时额外保留 16 格内最多 4 处功能方块，避免被周围矿石/石头挤出观测窗口。

## v2 有限地形动作

默认移动只沿可通行路线，不挖矿、不放置支撑和不开门。有限 `navigate_to` 可以在步行路线失败后尝试近距离脚手架和向上阶梯。脚手架仅使用指定可用材料，计划最多六处放置，执行逐项复查。阶梯每次只向水平方向相邻的格子升降一级，检查支持、落脚空间、危险液体、重力方块和工具。到点回执新增 `movement`，其值为 `walk`、`scaffold` 或 `staircase`。取消仍通过同一动作互斥与 drain 路径处理。

`explore_area` 的可选 `strategy` 取 `surface` 或 `stairs`。后者从当前位置按可选 `heading` 开辟最多五级下降阶梯，heading 0–3 分别为 +X、+Z、−X、−Z。回执可附带实际踏过的 `trail`。目标只能通过当前视线发现。探索与采集不会向未观察矿物的坐标移动。采集找不到可见目标时返回 `data.code=resource_unseen`。

`navigate_to` 可带布尔值 `walk_only`，为 true 时禁止地形改动。Python 的返程和生存退避使用该选项。状态快照新增 `game_session`、`dimension` 和 `equipment`。库存和装备各槽可带 `durability_remaining`。只在有真实耐久数据时提供此值，旧快照仍可读取。

地形恢复会保留指定落脚点的支撑。探索回执的 `heading` 是实际采用的下降方向。`explore_area` 可带 `relocate: true`，用于目标已可见但当前路线通不过的情况，此时要移动后重新观察才算推进。合成结束后释放背包工作格，取消时等待合成调用退出或由 Bridge 执行既有超时断开保护。

一次采集的移动最多从起步高度再下降一格。进一步下降由独立阶梯探索显式执行。返回失败时 Python 可以从实际经过的最近检查点尝试同一套受控脱困策略。


## v2.1 局部恢复与客户端观测

跟随在距玩家 2.5 格内停止赶路，距离达到 4 格后再次开始。短暂无路径会尝试局部安全落脚点和重规划，玩家暂时离开观测范围时最多等待 240 个物理 tick。跟随不会修改方块。树冠脱困只在树叶支撑上启用，局部重新检查可见落点、净空和支撑，单步下降最多三格。跟随、导航、探索和采集在行动受阻或已入水时可检查相邻岸边及安全上浮空间，再恢复寻路。原有受限脚手架和向上阶梯继续由导航恢复使用。

`navigate_to` 的 `radius` 是受信任的近点导航参数，仅在 `walk_only: true` 时可用，取 0–3 的整数，按实际脚底方块到目标方块的三维欧氏距离验证。省略时仍要求到达指定格。新的 `movement` 取值 `water_recovery` 表示先完成了入水恢复，再验证导航到达。

`GET /state` 增加可选的 `inventory_slots`（玩家窗口中实际已占用的槽位，含 `slot`）与 `player_positions`（当前有实体的玩家名到坐标的映射）。既有 `inventory` 和 `players` 保持原格式。

## v3 环境与食物

实体可选布尔字段 `edible_source` 默认为 false，仅提示食物来源。
`hunt_food` 限 cow、pig、sheep、chicken、rabbit，可省略 target，count 为 1–8，
max_distance 为 4–24，按实际库存增量核验。探索可选 category 为 food、wood、ore、any，
返回 discovered 数组（kind、name、position）。矿石类别禁止 stairs。

## 本机设备登录

用户选择微软认证并发起会话后，Mineflayer 的 onMsaCode 回调只将一次性用户代码以
`MC_DEVICE <code>` 写入父进程私有管道。父进程验证格式，仅交给本机交互终端或启动器。
验证网址固定为 https://www.microsoft.com/link 。禁止持久化代码或向 HTTP、聊天、事件、
诊断和模型转发。身份与授权仍由 Microsoft、Minecraft 和用户完成。
