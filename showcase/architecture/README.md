# MineCompanion Architect · Architecture Showcase

[![Four builds photographed in Minecraft Java 26.1](images/cover.jpg)](index.html)

**[Interactive gallery / 实机影集](index.html)** · [Manifest / 清单](manifest.json) · [SHA-256](SHA256SUMS) · [Credits / 来源](SOURCES.md)

Download this directory and open `index.html` locally to browse the photographs. The four designs were programmed in Codex development sessions. Notre-Dame uses the earlier B5 model with deterministic lighting and entrance changes. MineCompanion imported the designs, surveyed the sites, built in batches with player approval, and verified every target in game. The app's live generation backend was not used to generate these designs.

四案均为原版客户端实拍。下载本目录，离线打开 `index.html`，点击图片后可用方向键切换。建筑由 Codex 开发会话辅助编程，巴黎圣母院沿用 B5，调整照明与入口。工作台负责导入、勘测、授权施工和回读。此处不将历史蓝图或专项程序标记为 App 内实时生成结果。

| Project · 建筑 | Blueprint · 蓝图 | Edits · 实建变更 | Batches · 批次 | Verified · 差异 |
| --- | ---: | ---: | ---: | ---: |
| [Notre-Dame de Paris · 巴黎圣母院](notre-dame/README.md) | 130,722 | 145,066 | 567 | [0](notre-dame/acceptance.json) |
| [Bank of China Tower · 香港中银大厦](bank-of-china-tower/README.md) | 47,730 | 57,573 | 225 | [0](bank-of-china-tower/acceptance.json) |
| [Malibu Residence · 马里布海景别墅](malibu-residence/headland/README.md) | 21,634 | 26,901 | 106 | [0](malibu-residence/headland/acceptance.json) |
| [Nocturne Citadel · 夜曲圣城](nocturne-citadel-r5/README.md) | 489,643 | 489,663 | 1,916 | [0](nocturne-citadel-r5/acceptance.json) |

Each case links to importable Sponge v3 files, a material inventory and the inspection record. The first three designs omit site-specific foundations. The citadel includes its designed plinths. Terrain adaptation and explicit vegetation clearing account for the difference between design counts and edits.

## Reproduce the blueprints · 离线重放

Run from the [project root](../../README.md) with its Python environment. Use a new output directory. These commands produce native JSON, Java NBT and Sponge v3 files, without a game connection or model call.

在[工程根目录](../../README.zh-CN.md)使用已安装依赖的 Python 环境。下列命令保留原档，向新目录输出原生蓝图、NBT 和 Schematic。程序不连接游戏或模型。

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

Import a schematic in Creative Architect, inspect the geometry and run a new survey. Every site needs its own plan and player approval. For the citadel, place each sector relative to the first three numbers in its [assembly bounds](nocturne-citadel-r5/assembly.json). Keep the same orientation and build in order G, B, A, W1, W2, E1, E2. No world, private coordinates, account data or build approvals are distributed.

各案目录中可直接下载 Sponge v3。前三案只提供主体，现场基础和植被处理随地形变化。圣城已含设计台基，保持七区相同方向，以每区 bounds 前三个数为相对原点，按 G、B、A、W1、W2、E1、E2 组合。新场地必须重新勘测和授权。巴黎采用实建的 S1 西阶，未套用后续地面研究稿。圣城北门外保留天然坑洞与岩浆，王座厅附近有一处全暗采样点。

Unofficial Minecraft community project by MineCompanion Contributors. Independent of Mojang and Microsoft.
