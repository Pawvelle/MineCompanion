# 02 · 香港中银大厦 / Bank of China Tower

![Bank of China Tower · 实机摄影](../images/02-1.jpg)

Sponge v3　[body](blueprints/body.schem)　·　[材料](blueprints/materials.json)　·　[竣工验收](acceptance.json)　·　[重放与影集](../README.md)

复刻以花园道一号的塔体为主。四个三角形筒体共用正方形基底，前三个沿斜面依次收束，最后一个在双桅下折起。白色交叉带沿外侧及退台新露出的对角面排布，幕墙后设置深色背板和节点灯。入口抬高三阶，银行大厅上部设采光井。折返楼梯通往办公区及南侧观景厅。所在世界、坐标、地形及授权资料独立保存在本机。

## 尺度依据与取舍

- [中银香港 · 大厦资料](https://www.bochk.com/en/aboutus/corpprofile/boctower.html)给出主体 315 m、双桅总高 367.4 m、地上 70 层。按 33/52 的统一比例取整，主体高 200 格，桅顶 233 格。塔宽 33 格，含前场的外包尺寸为 53 × 233 × 57 格。
- [Pei Cobb Freed & Partners 项目页与图集](https://www.pcf-p.com/projects/bank-of-china-tower/)记载 52 米立方体起形、三角形分段及斜切中庭。[香港政府介绍](https://www.gohk.gov.hk/en/spots/spot_detail.php?spot=Bank+of+China+Tower)说明竹节意向。
- [Texas A&M 结构案例第 8 页](https://faculty.arch.tamu.edu/anichols/courses/applied-architectural-structures/projects-631/Files/BankofChina.pdf#page=8)检索摘要与[平面及立面图索引](https://www.jmhdezhdez.com/2013/07/bank-of-china-tower-hong-kong-drawings.html)中的 25、38、51、70 层用于退台节奏参考。斜面起点和折脊位置为体素近似值。外观交叉核对参见 [ArchDaily 图集](https://www.archdaily.com/153297/ad-classics-bank-of-china-tower-i-m-pei)。
- 楼层净高为可游走空间让步，代表层每 8 格一层。大厅、办公、设备交通、观景层、入口广场均为推测设计。两侧水景用有色玻璃表现。未复刻地下车库、周边城市及全部办公室。资料图片不随包提供。

## 制作与验证

本会话使用 Codex 辅助编写确定性 Python 程序，调用 MineCompanion 几何、Blueprint、构件掩码和格式模块。没有发起 App 内独立模型任务。R1 检出广场切角外两根孤立灯柱。R2 将灯柱移入场内，增加幕墙内衬、核心柱、灯带与观景区座椅。R2 为 47,730 格，9 个可选构件，主体逐格保留。实际施工追加 6,907 格基座、2,913 格入口和前广场，另清理 23 格配对植被。共 57,573 格，225 批，施工后与计划逐格一致。白色石英与金属收边衔接原有幕墙，入口采用 17 格宽楼梯，保留自然河岸。
