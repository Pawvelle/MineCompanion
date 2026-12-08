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
