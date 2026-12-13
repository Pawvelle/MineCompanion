# Python 技能模块

使用现有 SkillRegistry、SkillContext、StrictModel、SkillResult 和 TaskScheduler。通过 GameClient 读状态，所有有副作用的动作经调度器，传入当前 generation。验证权限、参数、结果、失败、超时及取消。技能只封装单项能力，组合规划由 Agent 负责。

新增模块提供 register(registry)，明确结果字段和实际验收步骤。仅修改分配的技能模块与对应测试。共享 catalog、核心及协议由负责人审核后修改。
