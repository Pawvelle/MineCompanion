# 生存合成与采石恢复

本轮以 1314f70 为基线。旧解析器在“帮我采集制作一个石斧和石稿”中只保留了石斧。
旧配方规划器单独规划石斧时已能列出木镐。历史对话缺少逐步动作和背包快照，
因此无法还原实机中两次索要圆石的确切失败点。

## 行为

- 主玩家明确请求制作多件物品时，保留各项数量。支持最多六段已知中文合成物品，
  例如“帮我做两把石斧和一把石镐拿给我”。材料名后的“稿、搞”按“镐”理解。
- 每一步都用当前背包重新计算剩余配方，共用可用工具与上次合成的余料。
  空手做石斧和石镐时，在有原木、石头的模拟地形中取 3 根原木，合成木板、
  木棍、工作台和木镐，采集 6 块圆石，最后核对两件成品。
- 采石前检查安全与采集工具。优先回到本任务在同一世界和维度内见过石头的位置，
  到达后重新观察。找圆石只选石头，避免把附近的圆石建筑当作采石场。
- 没有可用岩面时，按预算尝试地表探索和阶梯探查。最多两个挖掘点，
  补充换向只在地表进行。受原有步数、时间、权限和取消机制限制。
- 掉落不足按差额补采，镐损坏后重新检查制作条件。安全搜索耗尽后询问岩壁位置。
  此时回复“你自己合成木稿去挖”可以继续原任务，不增加挖掘点预算。
- 要求交付时逐项交付，只有各项都收到拾取确认才报告已交到玩家手中。

## 验证

| 检查 | 结果 |
| --- | --- |
| ruff check . 与 git diff --check | 通过 |
| MC_TEST_BRIDGE=1 python -m pytest -q -ra -o faulthandler_timeout=15 | 240/240，含新增的 18 项模拟回归 |
| node --test --test-timeout=15000 tests/node/*.test.cjs | 38/38 |
| python -m scripts.check_local_model | 本地模型与模拟游戏 7/7 |
| 本地 Qwen3.5-4B 与模拟白桦林、第二次探索发现石头 | 原句、单做石镐、两件制作并交付 3/3 |

最后一组使用临时本地驱动，将 tests/test_resource_planning.py 中的模拟模型替换为
RecordingModel 包裹的本地模型，保留模拟技能和地形。未调用付费 API。
测试不覆盖真实 Minecraft 寻路、方块可达性、工作台放置和掉落物拾取。
没有验证钻石镐或地狱门等长任务。

实机复测时停止伙伴并重新打开开发版应用，在安全且有树和天然石头的世界中启动伙伴。
确认伙伴背包为空，再发原句。检查木镐是否先于采石出现，两件工具是否都在背包中。
完整合成加交付可直接用“做一把石斧和一把石镐拿给我”。

## 设计参考

只参考设计，未引入依赖或复制第三方代码。

- [Numen，LGPL-3.0](https://github.com/Dwinovo/minecraft-numen/blob/fceabd893dc104e2ce6b42bac33e2a00d70e85f7/README.md) 的原子动作组合。本项目沿用已注册的技能。
- [Mindcraft，MIT](https://github.com/mindcraft-bots/mindcraft/blob/e1c1fc3ffa481506c2445fc639e16dba504b5920/src/agent/npc/item_goal.js) 的物品目标与前置工具依赖。
- [Mindcraft CE，MIT](https://github.com/mindcraft-ce/mindcraft-ce/blob/6cfb4c402cb30e5179238666e482b62e1183abec/src/agent/library/skills.js) 的库存和合成材料约束。
- [Voyager，MIT](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/voyager/voyager.py) 的环境反馈与迭代纠错。
- [MineDojo，MIT](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/README.md) 的环境观测与程序化任务验证。
