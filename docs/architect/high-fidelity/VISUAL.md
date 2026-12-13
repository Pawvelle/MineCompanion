# 巴黎圣母院目视复核

**两版都能辨认出巴黎圣母院，仍应暂停向其他地标推广。** B 的南横厅、屋顶和西门更接近实景，
A 的后殿双回廊在平面上更清楚。两版的后殿分隔、玫瑰窗花和人物雕饰仍有明显差距。

本次由 Codex 对照火灾前照片、历史图纸和正式离线渲染逐项复核。A 为 Workbench 实验终版，
B 为 MineCompanion 实验第 5 版（130,722 格），均由 Codex 直接设计。见[四版斜视](views/compare-oblique.jpg)与
[测量记录](views/benchmark.json)。渲染采用正交相机，实景有透视、遮挡及不同光照。
因此只比较构件、层次和相对位置，尤其不能从西面正投影中尖塔露出的长度推断塔高误差。
本页不对游戏施工或模型自主能力作结论。

## 正立面与南侧

| 对照 | 观察与原因 |
| --- | --- |
| [西面夜景，Glmdvd，2014](https://commons.wikimedia.org/wiki/File:West_facade_of_Notre-Dame_de_Paris,_1_August_2014.jpg) · [四版西立面](views/compare-west.jpg) · [A 西门](views/workbench-portals.jpg) · [B 西门](views/final-portals.jpg) | 旧版放大到 144 格后仍是矩形塔窗和三处近等大的平拱面。A、B 均有双长孔、退入的门券和横向廊带。A 的中央尖券高出两侧，B 的外券层次更清楚，但三道外尖高差太小。实景的门楣、鼓室和门柱密布雕饰。两版以色带或空白面代替，王像带近看像短栅栏，尚无法辨认 [28 尊王像](https://www.notredamedeparis.fr/en/understand/architecture/the-western-facade/)。 |
| [西玫瑰局部](views/compare-rose.jpg) · [教堂彩窗资料](https://www.notredamedeparis.fr/en/understand/architecture/the-stained-glass-windows/) | 旧版有蓝色折线。A 有明显粗辐，B 外圈有红蓝交替，中央却接近横向色带。真实西窗为三圈、24 辐。直径 9.7 米在当前尺度仅约 15 格，每条辐与相邻空隙在外缘合计约 1.9 格，往内更窄。单靠彩色块交替，无法证明有连续径向石棂。 |
| [南横厅，Rikkitracy，2012](https://commons.wikimedia.org/wiki/File:Notre_Dame_de_Paris_exterior_south_rose_window.jpg) · [A 南面](views/workbench-side.jpg) · [B 南面](views/final-side.jpg) | 照片自上而下可见山墙小玫瑰、大玫瑰、细长窗排、带尖山花的门。A 顶部是条纹三角面，大窗几乎直接压到门上。B 补出了小圆饰、窗排和尖山花，竖向关系更近。两版仍缺连贯花瓣、边角尖塔和门侧雕龛。 |
| [南侧远景，DXR，2014](https://commons.wikimedia.org/wiki/File:Notre-Dame_de_Paris,_South_view_20140131_1.jpg) · [A 鸟瞰](views/workbench-aerial.jpg) · [B 鸟瞰](views/final-aerial.jpg) · [A 扶壁](views/workbench-flyers.jpg) · [B 扶壁](views/final-flyers.jpg) | A 屋面深色横纹和跨间凸带突出，B 连续坡面与小老虎窗更接近照片。A 的飞券厚、墩顶短，B 能看到更多券下空隙，但远端像一格宽的折线。两版尖塔都分段突缩，A 顶部偏钝，B 的末段接近直杆，实景的细密透空支架和逐渐收尖仍需补足。 |

## 平面、室内和后殿

* [1884 年平面图，图 535](https://commons.wikimedia.org/wiki/File:140_of_%27The_Historical_Monuments_of_France%27_(11090136633).jpg)
  西侧在右，[四版近地剖面](views/compare-plan.jpg)西侧在左。旧版中殿被长墙隔开，东端是直角。
  [A](views/workbench-plan.jpg) 有四排柱和两道弧形支点，[B](views/final-plan.jpg) 的后殿柱点细而稀疏。
  [B4](views/iteration-4-plan.jpg) 两侧靠外墙各有一排孤立支点，图纸对应位置多为连到外墙的短墙墩。
  [B5](views/final-plan.jpg) 已在中殿侧堂处补墙。取 y=4、z=45，B4 的 x=8–10 支点
  与外墙隔两格，B5 自 x=2 至 10 连续有石材。横厅附近仍可见个别孤立点。
  [独立检查](REFERENCE.md)只在预期柱排附近采样，未能识别这次变化。A、B 四排主柱各有
  4 个站位落在历史图估计的 7 个容差区内，不能据此认定五廊及侧堂均已复原。
* [历史单跨横剖](https://commons.wikimedia.org/wiki/File:Coupe.voutes.cathedrale.Paris.png)
  与[渲染纵剖](views/compare-nave.jpg)方向不同，仅比层次。A 的楼廊开口、座椅可辨，
  B 的高窗尖券和柱头轮廓较强，下部拱廊却显得拥挤。现有纵剖难以确认
  [六分肋拱](https://www.notredamedeparis.fr/comprendre/architecture/larchitecture-interieure/)
  的交汇和落点。历史剖面的早期多段飞扶体系也不能直接套用于火灾前形态。
* **补看肋间有无拱面。** 对 [A](blueprints/workbench.nbt)、[B4](blueprints/iteration-4.json)
  和 [B5](blueprints/final.json) 各取中殿 x=28–43、z=34–88 的 880 个位置，在 y=39–53
  内向上查找实体，区间均含两端。B4 有 324 处命中，B5 与 A 都有 880 处。
  但 z=40 的横切中，A 的拱底由两侧 y=43 逐渐升至中央 48，B5 大片停在 y=50，
  仅局部肋条降至 45。补齐空缺后仍需检查曲率。这项追加观察未计入冻结的 15 项检查。
* [东端实景，Eutouring，2013](https://commons.wikimedia.org/wiki/File:Flying_buttresses_of_the_Notre_Dame.jpg)
  中的放射小堂各有尖山墙、复合尖窗和细长尖饰。[A 后殿](views/workbench-apse.jpg)
  呈阶梯状同心层，窗短而宽。[B 后殿](views/final-apse.jpg) 的高窗和扶墩更修长，
  底层仍近似连续弧墙。[A 东面](views/workbench-east.jpg)和[B 东面](views/final-east.jpg)
  均缺独立山墙的轮廓。距西端约全长 97% 处，图纸宽度粗读约 17 米，A、B 分别为
  24 和 22.67 米。四截面平均误差会掩盖末端偏宽。

## 下轮先验证三件事

1. 按柱网和放射小堂分跨重建东端。逐截面检查宽度、额外柱排、侧堂分隔、双回廊及通行路径。
2. 将西窗、南窗和三门分别做高分辨率局部样件，再按统一比例回投。核对辐条连通、
   中门相对高差与雕龛独立性，记录整格化丢失的细节。
3. 补同一开间的横剖、仰视和街面透视。沿肋拱追到柱头，沿飞券追到外墩，
   并从南侧核对尖塔轮廓。当前两版均通过 15 项几何检查，以上缺陷仍然可见。
