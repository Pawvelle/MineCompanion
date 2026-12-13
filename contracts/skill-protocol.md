# 技能注册协议

每项技能注册名称、描述、参数模型、异步执行函数、执行超时、owner_only 和取消方式。注册表将参数 Schema 与权限下发给模型。执行时再次校验权限、参数和当前指令代际。所有技能返回 `SkillResult`，包含动作状态 `status`、可显示中文 `message` 及结构化 `data`。

```python
from companion.registry import Skill, SkillContext
from companion.schemas import SkillResult, StrictModel


class ReadHealthParameters(StrictModel):
    pass


async def read_health(context: SkillContext, params: ReadHealthParameters) -> SkillResult:
    state = await context.game.state()
    if not state.connected or state.health is None:
        return SkillResult(status="failed", message="暂时无法读取生命值。")
    return SkillResult(status="succeeded", message=f"生命值 {state.health:g}。")


registry.register(Skill(
    "read_health", "读取当前生命值", ReadHealthParameters, read_health,
    timeout=5, owner_only=False, cancellation="read-only",
))
```

上述示例在技能组装处注册。生产示范在 [basic.py](../companion/skills/basic.py)，已提供 `follow`、`stop`、`get_state`。新增技能通常复用 `context.game` 读取状态，通过 `context.scheduler.start` 执行有一个动作 ID 的独占操作。传入 `context.generation`，让已经收到停止命令的旧决策失效。对持续动作设 `continuous=True`，立即回报运行状态，由调度器监控终态。取消方式 `scheduler` 表示超时时请求调度器取消当前动作，`read-only` 用于可直接取消的查询。底层动作也要有独立的执行时限。

操作型技能设 `owner_only=True`。错误用 `failed` 与可读原因表示。只有确认结果后使用 `succeeded`。至少用 MockBridge 覆盖参数、权限、执行状态和取消，再在真实游戏复验行为。

## 有限步骤与导航示例

`companion/skills/navigation.py` 演示有限动作，严格校验绝对方块坐标，经 Scheduler 调用 `navigate_to` 并等待终态。成功回传 Pathfinder 已确认的坐标证据。开发时从 `test_integration_navigation.py` 复用位移、权限和取消检查。真实世界先选一个可通行的方块，用中文说「走到 X 7 Y 64 Z -4」并按实际世界改坐标。核对终态位置、不可达失败和中途停止。禁止用传送替代验收。

每个技能模块提供 `register(registry)`。负责人在 `companion/skills/catalog.py` 集中注册获审查的模块。现有基础技能组装保持可用。

模型 Decision 增加可选布尔字段 `continue_task`，默认 false。目标来自玩家消息，下一步是已注册技能和严格参数。成功后，仅当授权用户且指定继续时，将实际 SkillResult 与刷新后的状态交给模型做下一步。失败允许授权用户在剩余步数内调整方案，重复的动作与参数会中止。持续动作启动后返回并由后台监控，取消立即结束本轮并使旧 generation 失效。没有下一步、到达决策上限或发生不可恢复失败也会终止。更完整的目标拆分和成功判据由后续规划层负责。

## Phase 4 生产技能清单（`companion/skills/catalog.py`）

`create_registry()` 集中注册以下 10 项技能（全部使用 `StrictModel` 严格校验与 generation 隔离）：

| 技能名 | 模块 | 参数字段 | 时限（Python / Bridge） | `owner_only` / `cancellation` | 说明 |
|---|---|---|---|---|---|
| `follow` | `basic.py` | `player` | 15s / 1800s | `True` / `scheduler` | 持续跟随指定玩家 |
| `stop` | `basic.py` | 无 | 15s / - | `True` / `scheduler` | 递增 generation 并取消当前动作 |
| `get_state` | `basic.py` | 无 | 10s / - | `False` / `read-only` | 读取坐标、生命、饥饿、库存与任务 |
| `navigate_to` | `navigation.py` | `x`, `y`, `z` | 35s / 30s | `True` / `scheduler` | 绝对方块坐标寻路并校验到点 |
| `collect_block` | `collect.py` | `block`, `count` | 120s / 45–115s | `True` / `scheduler` | 搜索、近路/浅层清理、选工具挖掘并拾取 |
| `craft_item` | `craft.py` | `item`, `count` | 35s / 30s | `True` / `scheduler` | 校验配方、2×2/3×3 合成与工作台放置 |
| `smelt_item` | `smelt.py` | `item`, `count`, `fuel?` | 180s / 45–170s | `True` / `scheduler` | 映射原料与产物、管理熔炉燃料与产物取回 |
| `give_item` | `give.py` | `item`, `player`, `count` | 35s / 30s | `True` / `scheduler` | 接近目标玩家丢出物品并区分拾取确认 |
| `eat_food` | `eat.py` | `food?` | 15s / 10s | `True` / `scheduler` | 选择安全食物进食并供 `SurvivalMonitor` 抢占调用 |
| `explore_area` | `explore.py` | `target?`, `distance` | 35s / 30s | `True` / `scheduler` | 附近缺失目标时向周围探索移动 |

## 仅限已授权建筑事务

`companion/skills/architect.py` 将 `architect_batch` 注册到当前事务专用的 SkillRegistry。
聊天与模型的 `create_registry()` 不包含该能力。它复用 ActionRuntime、TaskScheduler
和 GameClient，走[集成服务器接口](../docs/architect/FABRIC.md)，不改变 Mineflayer 协议。

输入为 64 位十六进制计划摘要、六整数闭区间和 1–256 个 `(x, y, z, before, after)`。
仅允许空气与服务端白名单方块之间的单向变更。owner_only 为真，取消由 scheduler 处理，
技能时限 12 秒，调度时限 10 秒。未确认全部坐标时停止，重新授权前核验实际状态。
成功的批次回执只表示服务端确认，整体验收还须执行器逐格回读。
