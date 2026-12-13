# MineCompanion 本机客户端 API v1

Fabric 26.1 客户端直接连接 Python 服务。使用 [HTTP 与 WebSocket 实录](client-api-v1.examples.json) 进行反序列化和界面联调。示例来自普通难度 Java 26.1 LAN 和本地 Qwen，测试玩家统一化名为 Player。示例文件按端点分组，`http` 是响应状态码，线上只传 `request` 或 `response` 对应的对象。WS 数组每项为一个独立文本帧。主例省略了序号 16 至 24 的连续位置更新，`equipment_session` 来自另一次真实连接。`return_session.journal` 是返程时从后端事件缓冲区截取的任务及完成帧，包含经验证的导航和统计字段。样例的会话和命令 ID 仅用于回放。

## 启动和身份

在工程根目录启动本地模型与独立面板通道。以下命令适用于接受离线测试角色的 LAN，实际使用时替换端口和身份。

```sh
python main.py --edition full --provider local --auth offline --port 63374 \
  --owner Player --bot-username MineCompanion --client-port 0 --no-native-chat
```

- `--port` 是游戏端口。`--client-port 0` 为客户端服务分配独立端口，省略此选项则关闭服务。CLI 额外生成 `.local/client-v1-<端口>.json`。CLI 与启动器均会原子写入 `~/.minecompanion/active-client.json`（目录权限 0700，文件权限 0600），供 Minecraft Fabric 客户端零配置自动发现；退出时仅清理与自身 `session` 匹配的记录。文件含 `host`、`port`、`token`、`session`（可选附加 `pid`、`bot_username`、`owner_username`、`provider`、`model`），禁止包含任何模型 API Key，且禁止在日志、聊天、URL 或存档中记录令牌。
- HTTP 使用 `http://127.0.0.1:<端口>`，WebSocket 使用 `ws://127.0.0.1:<端口>`。两者均须在请求或握手设置 `Authorization: Bearer <token>`。Host 必须为 `127.0.0.1:<端口>`，省略 Origin。凭证具有当前授权玩家的操作权限。Bridge 和模型密钥只在后端使用。
- `--no-native-chat` 关闭原版聊天输入和输出。开启兼容入口时，客户端请求的直接回复仍经 API 返回。服务可能同时收到原版消息和主动通知。连接断开时后台任务继续执行。

## HTTP

| 端点 | 成功结果 |
|---|---|
| GET /v1/snapshot | 200，完整状态，含 `session` 与 `seq` |
| GET /v1/config | 200，`{session,config}`，无序号 |
| GET /v1/chat/history | 200，`{session,seq,messages}`，最近 200 条输入回显和有正文的完整回复，按事件顺序排列 |
| POST /v1/commands | `Content-Type: application/json`，请求体限制 8192 字节。仅接受下表字段和三个公共字段 |

每条命令包含当前 `session`、新 `id` 和 `type`。ID 匹配 `[A-Za-z0-9_-]{8,64}`，例如无连字符 UUID。命令的会话与 ID 一起持久化到重试队列，等待超时后重发原 JSON。

| type | 额外字段 | 首次接受 |
|---|---|---|
| chat.send | `text` 为字符串，去空白前最多 512 个 Unicode 码点，去两端空白后非空 | 202，`{id,accepted:true}`，已排队 |
| task.stop | 无 | 200，`{id,accepted:true,confirmed:boolean}`，直接请求取消并等待确认。false 表示取消未获确认，重新读快照检查 |
| task.resume | 无 | 202，已排队，执行前复查危险、物品和目标。未能恢复时观察 `task.resume_rejected` |
| config.update | `config` 为非空对象，只提交需要修改的字段 | 200，`{id,accepted:true,config}`，含更新后的完整公开配置 |

配置仅作用于本进程。`native_chat` 为布尔值，`max_steps` 为 1 至 30 的整数，对新目标生效，`eat_threshold` 为 1 至 19 的数值。模型和供应商需在后端启动时选择，v1 不支持运行时模型切换。

会话内缓存最近 4096 个已接受的命令 ID。相同 ID、相同内容的重试返回 200，保留首次结果并增加 `duplicate:true`。并发重试停止会等待同一确认。历史窗口外或服务重启后应先核实目标再决定是否重发。首次返回 202 只表明入队成功，实际结果由事件和快照确认。

| HTTP | JSON 的 error 字段 |
|---|---|
| 400 | invalid_json、invalid_command、invalid_text、invalid_config、invalid_cursor |
| 401 / 403 | unauthorized / invalid_host_or_origin |
| 409 | session_changed（另附当前 session）、id_conflict、nothing_to_resume |
| 415 | expected_json |
| 429 | queue_full（待处理队列 32 条）、too_many_subscriptions（最多 8 个同时订阅） |
| 503 | agent_unavailable |

超限 413、路由错误以及握手错误可能返回框架文本。只在确认内容类型后解码 JSON。玩家面板使用本地化提示，诊断码留给开发日志。

## 快照与渲染

后端约每 0.5 秒采样游戏状态，动作结束时快照可能短暂落后。客户端以 `session` 和非负整数 `seq` 定位事件流，游戏重连可能沿用同一客户端会话。推荐在 Java 中用 long 保存序号。状态字段如下。

| 字段 | 取值和语义 |
|---|---|
| lifecycle / model / auth | 分别为 idle、starting、running、stopping、error 中的一项，idle、loading、configured、ready、error 中的一项，以及 idle、connecting、device_login、connected 中的一项 |
| simulated / connected | 两个布尔值。connected 描述游戏连接。WS 在线和游戏在线分别显示 |
| position / dimension | 浮点数对象 `{x,y,z}` 和维度字符串，未获取时为 null |
| health / food | 数值或 null，允许小数，普通生存下按 20 显示满值 |
| inventory | 玩家常规背包的物品堆数组。同名堆可重复，客户端按需按 name 求和 |
| inventory_slots | 兼容扩展，真实玩家库存窗口已占用的槽位数组。字段缺失表示旧后端无槽位信息，空数组表示当前没有已知物品 |
| equipment | 按 hand、off-hand、head、torso、legs、feet 键控的对象。空位省略，收到更新时替换整个对象 |
| task | 空闲为 null。活动目标可含 id、goal、status、steps、skill。单独调度的动作可能只有 status 和 skill。暂停时 id 可以为 null，skill 可能缺失或为 null |

每堆含 `name` 和整数 `count`。槽位对象另有整数 `slot`。可用耐久以 `durability_remaining` 表示，取上限减已用值，最小为 0。缺失表示未知或不适用。v1 未提供最大耐久、NBT、附魔列表及选中快捷栏序号。槽位 0 为合成输出，1–4 为合成格，5–8 为头、身、腿、脚，9–35 为普通背包，36–44 为快捷栏，45 为副手。主手复用快捷栏中的一格。按槽位绘制时避免再叠加装备或普通库存。实录中副手的 15 个泥土只出现在 45 和 off-hand。

任务的 `id` 标识目标，`run` 标识一次执行，`message_id` 关联输入，可为 null。三者与具体游戏动作 ID 各自独立。任务状态包括 idle、planning、executing、running、paused 和 waiting_for_player。等待时 `task.help` 含 `kind`、`target`（可为 null）、`options` 字符串数组和 `count`。类型有 tool、materials、mine、route、player、safety。带路时可同时出现 waiting_for_player 和 `skill: "follow"`。选项和技能名供结构化面板使用，聊天栏只渲染正文。

协作中可以发「继续」「跟我去」或「矿洞在 -30 64 12」。坐标限当前维度 32 格内。可观测的补给及危险解除可触发自动复查。手动停止后需要显式恢复。死亡清理旧任务，重生后等待新指令。

## WebSocket 订阅与恢复

1. 首次连接 `GET /v1/events` 完成升级。首帧为 `{session,seq,type:"state.snapshot",data}`，data 与完整快照同形，内外 session、seq 相同。再读取历史与配置。将历史按会话和事件序号合并，独立保存已经应用的 WS 光标，避免用历史响应的 seq 跳过其他事件。
2. 每帧处理成功后保存 `(session,seq)`。重连到 `/v1/events?session=<session>&after=<seq>`。after 取 0 至 2⁶³−1 的整数。同会话且在最近 512 条事件的可续接范围内，按序重放严格晚于 after 的帧。已追平时等待新事件，不额外发送欢迎帧。
3. 缺少任一参数、会话不同、游标过旧或超前时，以新的 state.snapshot 重置状态和光标，重取历史及配置。同会话内丢弃重复增量；发现跳号，从最后成功应用的位置重连。遇到服务重启重新读取凭证。服务内存中的历史、去重与暂停任务均有会话边界。
4. 订阅只读，客户端响应协议 Ping 即可。心跳 15 秒，批次写入预算 5 秒。客户端发业务文本或二进制帧可导致关闭码 1008，入站帧上限 1024 字节。服务关闭使用 1001，发送超时或连接错误可能收到 1011。网络断开也可能没有关闭帧。

### 事件内容

| type | data 的处理 |
|---|---|
| chat.received | id、from、origin（client 或 vanilla）、text。用 id 对齐本地待发消息 |
| chat.delta | id、text。当前每次回复在得到完整结果后发一段，**不支持逐 Token 流式生成** |
| chat.completed | id、status。completed 用 text 替换草稿，interrupted 可以没有正文。主动消息可有独立 id，无输入回显 |
| agent.status | lifecycle、model、auth、connected、position、dimension |
| agent.health | health、food |
| agent.inventory / agent.equipment | 分别给出 inventory 和 inventory_slots，或完整 equipment。各组独立更新 |
| task.started | id、run、goal、message_id。恢复生产时可用同一 id 进入新 run |
| task.progress | 活动变化携带 skill、phase、steps 和可选 text。持续任务开始时另有 status 为 continuous_started 的统计帧。带路中断可回到 waiting_for_player |
| task.help_requested | id、run、goal、help 和可显示的 text，跟随的 task.paused 会带统计信息 |
| task.completed / task.failed / task.cancelled / task.paused | 一般含 id、run、status、steps、model_calls、recoveries、prompt_tokens、completion_tokens。跟随中途失败可仅含 id、run、skill、phase、steps。交付的 received 仅为 true 时确认拾取 |
| task.stopped / task.resume_rejected | 均用 request_id 关联命令，前者还给出 confirmed。停止通知和目标终态分开处理 |
| config.updated | data 直接为完整公开配置 |

- 连续跟随恢复可能只发与恢复命令同 ID 的聊天回复。停止、恢复、切换目标、死亡或断线恢复后重新读快照，尤其注意任务有时只更新快照。取快照期间继续缓存新帧，拒绝用更旧的同会话快照覆盖新状态。
- 进度提示、协助文案和最终聊天可表达同一件事。面板独立展示任务状态，正文用 `chat.completed.text` 定稿。聊天完成代表本次回复已经生成。任务是否成功看目标事件和快照。原版玩家输入属于用户内容，按纯文本渲染。
- 兼容 v1 时忽略新增字段及未知事件类型并推进光标。客户端仅可提交上述四种命令。库存、装备、移动明细和日志没有直接写入接口。v1 不提供持久事件存档、任意技能调用、原始模型输出或逐帧游戏同步。
