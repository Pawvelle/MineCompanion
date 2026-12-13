# 开源复用计划

新增动作默认使用已锁定的 Mineflayer 和 Pathfinder，Python 负责授权、规划、协调及结果验证。本轮直接引入的新依赖只有可选桌面的 PySide6 Essentials。下列插件是候选，当前依赖锁未加入它们。版本号来自对应提交的 package.json，带版本号不代表同名 npm 包已验证。

| 项目与源码 | 版本或提交 / 许可证 | 复用策略、依赖、取消及验收 |
|---|---|---|
| [Mineflayer loader 与插件](https://github.com/PrismarineJS/mineflayer/tree/5a252e6d258882b042e60e21c37d552cdf3b3380/lib) | npm 4.39.0 / MIT | 已直接依赖。原生 findBlocks、dig/stopDigging、equip、recipesFor/craft、tossStack/toss 用于 P0。Minecraft 26.1 的连接和跟随曾在真实 LAN 通过；新技能分别测实际方块或库存变化。合成和交付中止时记录已完成的数量。 |
| [Pathfinder index 与 goals](https://github.com/PrismarineJS/mineflayer-pathfinder/tree/0eb15c14c441df8a93501430ff42c2130cc11ec9) | npm 2.4.5 / MIT | 已直接依赖。低难度。动态 GoalFollow 与有限 GoalBlock/goto。取消清目标和按键。禁挖掘、垫方块和开门。纯原生。26.1 已实测跟随。Phase 2 交接验收已在真实 LAN 验证 `navigate_to`：到达方块 (69, -60, 6) 并返回实际位置，行进中取消后静止，不可达目标动作超时。记录见 [验收记录](VALIDATION.md)。 |
| [CollectBlock.ts](https://github.com/PrismarineJS/mineflayer-collectblock/blob/2e3a79cc1ba6d233272287cb8eb54cd74b599099/src/CollectBlock.ts) | 1.7.0 / MIT | P0 候选，中等难度。调用 collect(block/entity)，依赖 Mineflayer、Pathfinder、Tool。默认 append=false。cancelTask 首先停止 Pathfinder 并等待 collectBlock_finished。装备、挖掘、背包满和临时订阅的清理都需实测。按库存增量或拾取事件验收。26.1 待验证。 |
| [Tool.ts](https://github.com/PrismarineJS/mineflayer-tool/blob/8e5aab7cabed475cfbdcf4bfbf7d27fe9ee8f521/src/Tool.ts) | 1.3.0 / MIT | P0 候选，低至中等。equipForBlock 根据实际方块选择现有工具，依赖 Mineflayer、Pathfinder、prismarine-nbt。单次装备等待真实手持物验证。超时结束后不重新触发装备，已同步的切换按实际结果报告。26.1 待验证。 |
| [PVP.ts](https://github.com/PrismarineJS/mineflayer-pvp/blob/82e19b6ac66555f81d1e8e2f749233b4ae0bac4f/src/PVP.ts) | 1.3.2 / MIT | P1 候选，中高难度。attack(entity) 后会在 physicsTick 更新，依赖 Mineflayer、Pathfinder、mineflayer-utils。只准受调度的怪物目标。用 stop/forceStop 和清控制验证后续无攻击。26.1 待验证。 |
| [Auto Eat new.ts](https://github.com/link-discord/mineflayer-auto-eat/blob/9d45ea9f2fbe0425739141e73a22c0027d259054/src/new.ts) | 5.0.3 / MIT | P1 候选，中等难度。使用 eat/cancelEat，关闭 enableAuto，避免 physicsTick 抢占。依赖 Mineflayer 4.30+、nxg util 插件。对照饥饿值与食物数量，核对取消后无连续消耗。26.1 待验证。 |
| [Prismarine Viewer lib/mineflayer.js](https://github.com/PrismarineJS/prismarine-viewer/blob/8a3ce60b40f1ff7a26422a8f8904fbedbe808688/lib/mineflayer.js) | 1.33.0 / MIT | P2，高难度。读取 WorldView 并提供 Express、Socket.IO、Three.js 视图。当前源码监听接口需审查，接入时显式限制本机、验证模型资源及关闭 viewer。26.1 渲染待验证。 |

已实现并在 26.1 LAN 验证的是跟随和 `navigate_to`。计划中的演示能力是采集、合成、交付和进食；拾取、装备和库存操作服务于这几项，尚未实现。候选插件仍未进入依赖锁，也未做 26.1 实测。每次最多试装一个插件，先在隔离目录验证加载和冻结版本，然后跑真实 26.1 的完成、失败、停止及后续任务场景。经负责人审查后才改锁文件。对于异步插件，动作使用 AbortSignal 停止底层操作，并登记清理确认。无可信取消或出现兼容性问题时保留原生实现。阶段内未直接复制上游源码。

## Agent 设计参考

- Mindcraft 的 `src/agent/library/skills.js` 中 `followPlayer`、`goToPosition`、`collectBlock`、`craftRecipe`、`giveToPlayer` 提供低层行为接口参考。用真实反馈定义技能成功。
- Mindcraft CE 的 `src/agent/agents/task.js` 用结构化工具区分目标完成与阻塞，`src/agent/action_runtime.js` 管理停止和超时。沿用受限步骤和可中断执行的思路。
- Voyager 的 `voyager/voyager.py` 中 `step`、`rollout`、`decompose_task` 与 `voyager/agents/critic.py` 参考目标分解、观察、结果验证、失败调整。复用设计，技能限于已审查的静态代码。

这些项目的固定提交、许可证及源码链接见 [参考与课程记录](REFERENCES.md)。
