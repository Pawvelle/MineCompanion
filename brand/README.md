# MineCompanion 标识

![应用图标和透明标识在深浅背景下的尺寸对照](../docs/client/refresh/scales.png)

草方块的正面留给两只短竖眼。顶部和右侧共用一组平行斜线，草皮沿正面和侧面连续折转。透明标识直接落在界面底色上。只有 macOS 应用图标和 Fabric Mod 列表图标使用炭灰底板。请勿再叠加圆角、阴影或描边。

## 选用资源

| 场景 | 矢量 | 位图 |
|---|---|---|
| 深色背景 | [浅色线条](mark-on-dark.svg) | [透明 PNG](mark-on-dark.png) |
| 浅色背景 | [深色线条](mark-on-light.svg) | [透明 PNG](mark-on-light.png) |
| 单色反白 | [白色](white.svg) | [透明 PNG](white.png) |
| 单色正黑 | [黑色](black.svg) | [透明 PNG](black.png) |
| 应用入口 | [macOS ICNS](Companion.icns) | [1024 × 1024 PNG](MineCompanion.png) |

透明 PNG 均为 1024 × 1024。深色模式使用近白轮廓 `#F5F5F4` 与鼠尾草绿 `#97B392`，浅色模式使用炭灰 `#202021` 与深苔绿 `#537755`。缩小后优先保留眼睛之间的负空间。头像下方的在线圆点属于界面状态，不能画进标识。

## 维护

- [标准 SVG](../desktop/assets/companion.svg) 以 100 为坐标宽度，轮廓线宽 5.5，眼睛线宽 7.5，圆端点。正面圆角半径 10，纵深向右 20、向上 15。
- [小尺寸 SVG](../desktop/assets/companion-small.svg) 加粗并把正面草皮简化为一级台阶，避免 16 和 32 像素图标糊成一团。
- [应用底板](../desktop/assets/app-tile.svg) 单独维护。标准图形和底板在 [Qt 渲染器](../desktop/brand.py) 中组合。透明标识、游戏头像和网页无需底板。
- [线性控件](../desktop/appearance.py) 使用 24 单位画布。游戏按 `UiDraw.Glyph` 顺序索引六个控件，调整图集顺序时须同步修改枚举。

在工程根目录使用已有 Python 和 PySide6 环境执行 `python -m scripts.build_brand`。该命令更新本目录、Fabric 图标与聊天纹理，macOS 同时通过 iconutil 导出 ICNS。再执行 `python -m scripts.build_app` 并构建客户端 JAR。请编辑源文件后重新生成，避免手改导出文件。
