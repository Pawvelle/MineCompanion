# Architect 与 Minecraft Java 26.1

第三阶段的 terrain=2 扩展了原有只填空气的施工边界。新目标、覆盖层原值、限制与恢复见 [地形协议](TERRAIN.md)，现场数据见 [实机验收](END_TO_END_VALIDATION.md)。当前每个存档最多记录 128 个计划和 50 万格写入，账本上限为 [128 MiB](../../client-mod/src/main/java/com/minecompanion/client/mc/ArchitectJournal.java)。下文保留此前协议基线，旧版 32 MiB 限制仅适用于当时的测试。

## 权限与边界

该功能使用现有 Fabric 客户端内的集成服务器。只读勘测和施工都不需要开放 LAN。独立服务器、远程玩家或没有服务器的客户端没有此接口。放置和撤回必须由本机房主在创造模式、允许建造、拥有服务器 `COMMANDS_ADMIN` 权限时进行。每次请求重新核对房主、世界会话、当前维度和权限。没有通用指令、脚本或任意 NBT 写入端点。

玩家在桌面确认具体蓝图及范围。持有本机私有凭据的桌面控制器负责核对蓝图摘要、计划和玩家决定。Fabric 不接收整份蓝图，按摘要绑定世界、维度、范围和总数，在服务器线程独立检查每个坐标。这个信任边界包括同一用户下能读取凭据的本地程序。不要把凭据交给模型或不可信程序。

- `WorldBeacon` 继续发布原有发现文件，另为每次进入的本地世界创建临时回环端口与 256 位随机令牌。独立的 `architect-<pid>.json` 在现有共享目录每秒刷新，退出后清除。POSIX 下文件权限为 0600。Windows 依赖用户目录 ACL，未做本轮 Windows 实机测试。
- `ArchitectHttp` 只接受 127.0.0.1 上的 POST，Host 必须匹配该地址和端口，拒绝 Origin，要求 Bearer、application/json 和 Content-Length。请求至多 65536 字节，禁止重复键、嵌套对象、压缩、非整数坐标或查询参数。等待服务器超过 5 秒视为未确认，排队超过 4 秒的任务不再执行。重新连接后须先读回。
- `ArchitectWorld` 只查询 loaded chunk，未知列和未知格省略。高度图读取 WORLD_SURFACE 的最高非空格，群系取该位置所属的 quart。位置离玩家 X、Z 各不超过 128 格，Y 取当前维度实际上下界。检查原版边界、房主 mayInteract、方块实体和实体包围盒。第三方领地插件若只拦截原版点击事件，不确保能覆盖此接口。只在没有此类插件的自有临时世界测试。
- `ArchitectService` 只允许空气到 `/info.materials` 中无状态固体方块的转换，撤回仅限原计划有凭据且当前状态一致的格。排除流体、重力块、方块实体和依赖朝向或连接的构件。整批预检后逐格比较和写入，失败按反序恢复原值。无法完整补偿时明确报 `partial_write_recheck`，必须重新读取。断电和第三方修改可能影响原子性。相同计划同格同目标重试幂等，开始撤回后不能继续原计划施工。
- 仅向客户端同步受控写入，不主动触发相邻形状更新。游戏仍会进行自然随机刻，实际测试见到遮光后的草方块变为泥土。回滚撤销计划中的落块，无法保证还原自然演变、其他玩家编辑、同材质人工替换或其他 Mod 的连锁影响。施工前应保存独立世界备份。

## 本机协议

每个请求带 `world`，即当次世界 UUID。除 `/info` 外还须带 `dimension`。所有坐标为绝对方块整数，边界包含两个端点，原版方块省略命名空间，状态属性按名称排序。错误为非 200 与 `{"error":"固定代码"}`。

| 路径 | 附加字段 | 回执 |
|---|---|---|
| `/info` | 无 | world、saveKey、dimension、player、min_y、max_y、data_version、can_write、materials、resumed_plans |
| `/survey` | x、z、width、depth，至多 16641 列 | columns 中每项为 [x,y,z,block,biome,protected] |
| `/read` | positions，至多 1024 个 [x,y,z] | blocks 中每项为 [x,y,z,state,protected,block_entity,block_light,sky_light] |
| `/authorize` | plan 为 64 位小写十六进制，bounds 为 [minX,minY,minZ,maxX,maxY,maxZ]，count 为 1 至 250000，跨会话恢复附 resume=true | authorized 为 true |
| `/apply` | plan、bounds、changes，至多 256 项 [x,y,z,before,after] | changed 为已确认数，含相同请求的重试 |

## 本地恢复与隐私

首次明确授权后，`ArchitectJournal` 在本地世界根目录写入 32 字节随机标记 `.minecompanion-architect-v1`。共享目录保存独立密钥 `architect-v1.key` 及按存档隔离的 `architect-v1-<saveKey>.ledger`。施工记录按批次链式 HMAC-SHA256，签名绑定当前 26.1 格式、随机标记、存档真实路径和目录创建时间摘要、房主 UUID。世界标记不含密钥、账号或施工信息。打开预览及读取世界不会建立这些持久化文件。

重新进入同一存档后，先验证签名和账本顺序，`resumed_plans` 仅列出已恢复的当前维度计划。旧世界 UUID 和旧授权均失效。须重新预检并明确授权，使用新的世界 UUID 和原计划摘要、范围、数量，显式传入 `resume=true`。不能用同名新计划冒充历史记录。迁移存档、换房主、密钥或标记丢失、签名异常时写入关闭。回滚不能凭客户端历史单独授权。不要手工改动三者。

每个存档的安全上限为 128 个已记录计划、50 万格历史写入、32 MiB 账本。当前没有自动清理。记录落盘和 Minecraft 自己的世界保存是两次操作，崩溃或恢复旧备份时可能不一致。签名可发现内容篡改，不能证明整个历史未被换回旧的合法快照，也不防止本机密钥被同一用户下的程序读取。任何冲突应停止并核对世界备份。

## 2026-12-13 验证

- macOS arm64、Temurin 25.0.3、Gradle 9.8.2。执行 `cd client-mod && ./gradlew --offline --no-daemon build`，48 个 JUnit 测试全部通过，其中 14 个 Architect 测试包含真实回环传输、内存世界替身及临时文件签名恢复。其余测试包含既有 Mock Bridge 和 Mock 模型联调。
- 单独临时 Loom 实例使用本地 Gradle 缓存、Minecraft 26.1、Loader 0.20.1、Fabric API 0.145.1+26.1。限制外网和个人存档路径，独立 HOME、独立共享目录，临时测试驱动经游戏 API 创建允许命令的创造超平坦世界，未发管理员指令。未使用真实账号、LAN、付费模型或用户世界。
- 初版接口实机读到 DataVersion 4786、主世界 Y 从 -64 到 319。129 × 129 请求返回 16641 个地表格。旧会话、错误维度、未授权和越界批次均被拒绝。全部 43 种白名单材料各放置一格，重复请求、逐格读回、撤回、再次撤回及空气回读全部成功。
- 持久化版使用独立新世界。放置一格玻璃并回读，正常退出整个游戏进程，重新启动并打开同一世界。会话 UUID 改变、存档摘要不变，恢复列表包含原计划。拒绝旧会话、缺失恢复标志和未授权撤回，再次批准后撤回并确认空气。该次测试 JAR 的 SHA-256 为 `5ac67bec9ba41bcb832a226c21323af966a20c050a76df2df772dc614c140417`。这是实机服务端协议测试，授权由测试驱动显式提交。玩家点击、桌面工作台和各地标验收须分别核对。
