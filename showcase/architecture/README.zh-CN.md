# 从钟楼走到雪线

[回到项目首页](../../README.zh-CN.md) · [英文版](README.md) · [实建记录](manifest.json) · [校验清单](SHA256SUMS) · [图片与设计来源](SOURCES.md)

[![四座建筑的游戏实拍，下方为夜曲圣城北门全景](images/cover.jpg)](images/cover.jpg)

想看大图？下载仓库，在浏览器里打开[离线影集](index.html)，切到中文。点开任意照片，用左右方向键慢慢逛。

## 巴黎圣母院

从封面左上角那扇玫瑰窗下面进门，顺着中殿往里走，数数两边一共有几个开间。再绕到教堂外面，看看那些把拱顶撑起来的飞扶壁。

<img src="images/01-3.jpg" width="49%" alt="从中殿望向拱顶"> <img src="images/01-4.jpg" width="49%" alt="教堂外侧的飞扶壁">

**72 × 144 × 190 格** · 130,722 个方块 · [蓝图](notre-dame/blueprints/body.schem) · [材料](notre-dame/blueprints/materials.json) · [567 批施工记录](notre-dame/acceptance.json)

## 香港中银大厦

等天色暗下来，塔身上的白色斜撑就亮了。沿着它们往下看，入口正对着广场。玻璃幕墙里的银行大厅是我们想象的模样。

<img src="images/02-4.jpg" width="49%" alt="亮起灯的斜撑"> <img src="images/02-3.jpg" width="49%" alt="设想中的银行大厅">

**53 × 233 × 57 格** · 47,730 个方块 · [蓝图](bank-of-china-tower/blueprints/body.schem) · [材料](bank-of-china-tower/blueprints/materials.json) · [225 批施工记录](bank-of-china-tower/acceptance.json)

## 马里布海景别墅

往海里游一段，回头才看得清露台伸出了悬崖多远。太阳快落山时，记得回来抢客厅靠窗的位置。

<img src="images/03-2.jpg" width="49%" alt="从海面仰望悬挑露台"> <img src="images/03-3.jpg" width="49%" alt="透过客厅的玻璃幕墙看落日">

**99 × 24 × 101 格** · 21,634 个方块 · [蓝图](malibu-residence/headland/blueprints/body.schem) · [材料](malibu-residence/headland/blueprints/materials.json) · [106 批施工记录](malibu-residence/headland/acceptance.json)

## 夜曲圣城

![日落时分的夜曲圣城七区蓝图渲染](images/citadel-sunset.png)

上图是七区蓝图合并后的日落渲染，下方两张是游戏实拍。从北门拾级而上，穿过庭院，一直能走到中殿。王座厅附近有一处照不到光的角落。出了北门，当心天然坑洞和岩浆。

<img src="images/04-2.jpg" width="49%" alt="白天的北门中轴"> <img src="images/04-3.jpg" width="49%" alt="中殿的肋拱和彩窗">

**298 × 251 × 262 格** · 489,643 个方块 · [材料](nocturne-citadel-r5/blueprints/materials.json) · [1,916 批施工记录](nocturne-citadel-r5/acceptance.json)

### 拼装夜曲圣城

按下面的顺序逐个打开蓝图文件，在 GitHub 文件页点下载原始文件的按钮。

[G](nocturne-citadel-r5/blueprints/G.schem) → [B](nocturne-citadel-r5/blueprints/B.schem) → [A](nocturne-citadel-r5/blueprints/A.schem) → [W1](nocturne-citadel-r5/blueprints/W1.schem) → [W2](nocturne-citadel-r5/blueprints/W2.schem) → [E1](nocturne-citadel-r5/blueprints/E1.schem) → [E2](nocturne-citadel-r5/blueprints/E2.schem)

七区保持同一朝向。在[拼装清单](nocturne-citadel-r5/assembly.json)里找到各区的 `bounds`，把前三个数分别加到该区的局部坐标上。圣城包含设计台基，前三座建筑只提供主体。换到自己的世界，要重新勘测地形、生成方案并授权施工。

## 离线重放

四座建筑都来自开发期间用 Codex 辅助编写的设计程序。巴黎圣母院沿用 B5 主体、L1 照明和实建的 S1 西阶。MineCompanion 导入蓝图、勘测选址，经玩家授权分批施工。连同地基等场地处理，一共回读 **719,203** 处变更，全部吻合。项目不附存档、私人坐标、账号或施工许可。

按[源码指南](../../README.zh-CN.md#从源码运行双模式应用)准备好环境，在仓库根目录运行以下命令。程序会把原生 JSON、结构文件和蓝图写到新目录，不会连接游戏或调用模型。

```sh
dst="$(mktemp -d)"
src="$PWD/showcase/architecture"
export PYTHONPATH="$PWD:$src"
python "$src/notre-dame/lighting.py" "$dst/01"
python "$src/bank-of-china-tower/design.py" "$dst/02" 2
python "$src/malibu-residence/headland/home.py" "$dst/03" 3
python "$src/nocturne-citadel-r5/nocturne.py" "$dst/04"
(cd "$src" && shasum -a 256 -c SHA256SUMS)
```

本项目由 MineCompanion 贡献者制作，与 Mojang 和 Microsoft 无隶属关系，未获其赞助或背书。
