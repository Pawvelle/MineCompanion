# 夜曲圣城 · Nocturne Citadel R5

![Nocturne Citadel · 实机摄影](../images/04-1.jpg)

Sponge v3　[G](blueprints/G.schem) · [B](blueprints/B.schem) · [A](blueprints/A.schem) · [W1](blueprints/W1.schem) · [W2](blueprints/W2.schem) · [E1](blueprints/E1.schem) · [E2](blueprints/E2.schem)　·　[材料](blueprints/materials.json)　·　[竣工验收](acceptance.json)　·　[重放与影集](../README.md)

MineCompanion Architect 展示案例 04，原创哥特式幻想建筑群。升级要求是保留原有塔群、彩窗和正面结构，把浅色收在线脚和雕饰上，通过中殿、侧翼、庭院和前场扩建。锁定 R5 已获用户授权并完成实建。七区共 1,916 批，489,663 格变更，四轮回读零差异。原版 R4 单独保留。

## 构图与细节

- 主立面仍以十二瓣玫瑰窗为焦点。向后增设一跨，重排唱诗席与放射礼拜堂。主尖塔顶从 Y295 提至 Y313，旧双塔仍在原位。
- 从北门前两跑宽阶经过星盘，轴线穿过门廊和庭院直到祭坛。雪线一侧增设抄经室、星盘与观景塔，湖侧展开观潮厅与长廊。保留院中绿地及湖岸方向的开口。
- 深板岩砖、灰色混凝土和石砖分出柱束与墙身，银灰、石英和少量金属勾出檐口与窗棂。高窗后方的光源藏在琥珀色玻璃与暗砖之间。饰池由固体玻璃组成，不放置流体。
- 原外围 221 × 213 格，现为 298 × 262 格，竖向跨度 251 格。实际落在水平面上的非空列从 29,148 增至 43,932。八个水平方向上，去除地形遮挡后，浅色材质占首层可见方块并集的 13.89%。此值包含可见屋面及玻璃。
- 共 489,643 格，含台基。七份原生蓝图共享设计坐标。没有合成超出单蓝图上限的导入文件。

## 程序与重组

由 Codex 开发会话基于 R4 程序直接参数化设计，沿用 MineCompanion 的 kit.Studio、beam、Blueprint 与格式转换工具。设计程序可离线重放，正式施工通过工作台执行。没有调用 App 模型服务或独立收费 API。使用对应版本的 MineCompanion 工程与已安装的项目依赖。程序需要工程内的 companion 和展示目录中的 kit.py。

在工程根目录使用全新输出目录执行下列命令。

```sh
PYTHONPATH="showcase/architecture:." python -B showcase/architecture/nocturne-citadel-r5/nocturne.py .local/nocturne-replay-r5
```

- relief.json 只保留 321 × 321 的相对地形网格。按 Z 后 X 的逐行顺序解码每组长度与编码，整除 4 后加 86 得标高。最低位记录下方空洞，次低位标记不可用列。joints.json 保存连接点。
- [assembly.json](assembly.json) 记录坐标、依赖、方块数与哈希。各区将导入文件局部 XYZ 加上该区 bounds 的前三项即可回到整体设计坐标。+Z 朝北门，+X 朝正面观察者的右方。按 G、B、A、W1、W2、E1、E2 重组。重组前不应分别旋转单个分区。
- 生成时校验组合内容哈希和七个原生版本，并将每区原生 JSON、结构 NBT、Sponge Schematic 解码后逐格比较。压缩文件字节可能包含时间戳，复核以解码方块状态和位置为准。
- 本设计适配指定地形。迁移时必须重新勘测、校验世界高度、支承、地表与所有安全预算并取得授权。包内不含世界、绝对锚点、原始照片、身份、可执行施工权限或用户数据。施工授权与展示世界均不随包分发。
