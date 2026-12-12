# MineCompanion 标识

![应用图标和透明标识在深浅背景下的尺寸对照](../docs/client/refresh/scales.png)

沿用提供的草方块原稿。顶部是对称菱形，两只短竖眼留在左侧面，草皮沿两组平行斜线折转。透明标识直接落在界面底色上。只有 macOS 应用图标和 Fabric Mod 列表图标使用炭灰底板。请勿再叠加圆角、阴影或描边。

## 选用资源

| 场景 | 矢量 | 位图 |
|---|---|---|
| 深色背景 | [浅色线条](mark-on-dark.svg) | [透明 PNG](mark-on-dark.png) |
| 浅色背景 | [深色线条](mark-on-light.svg) | [透明 PNG](mark-on-light.png) |
| 单色反白 | [白色](white.svg) | [透明 PNG](white.png) |
| 单色正黑 | [黑色](black.svg) | [透明 PNG](black.png) |
| 应用入口 | [macOS ICNS](Companion.icns) | [1024 × 1024 PNG](MineCompanion.png) |

透明 PNG 均为 1024 × 1024。深色模式使用近白轮廓 `#E2E8DF` 与鼠尾草绿 `#91B795`，浅色模式使用炭灰 `#242925` 与深苔绿 `#537755`。缩小后优先保留眼睛之间的负空间。头像下方的在线圆点属于界面状态，不能画进标识。

## 开场动效

[深浅色并排预览](../docs/client/refresh/intro.mp4)由首页控件按 60 帧每秒导出。正式客户端仅在第一次展示首页时运行一次 [Qt 动画](../desktop/intro.py)。图标、Dock 和游戏头像均使用静态资源。

两个眼睛元素分别在自身中心建立局部原点，父组保留原稿的 −7° 倾角和旋转轴。眨眼只改变眼睛的 `scale(1 y)`，缩至原高度的 17% 再恢复。编辑时保留原点和局部缩放标记。切勿缩放整个眼睛组，否则两只眼睛的中心会因透视高度差而移动。

## 维护

- [标准 SVG](../desktop/assets/companion.svg) 使用 180 × 180 坐标系，菱形顶点依次为 (25, 51)、(90, 18)、(155, 51)、(90, 84)。三条竖棱长度均为 71。轮廓线宽 4.1，草皮线宽 3.6，顶面保留 15% 填充。仅等比缩放。
- [小尺寸 SVG](../desktop/assets/companion-small.svg) 保留相同顶点和投影，加粗并把每侧草皮简化为一级台阶，避免 16 和 32 像素图标糊成一团。
- [应用底板](../desktop/assets/app-tile.svg) 单独维护。标准图形和底板在 [Qt 渲染器](../desktop/brand.py) 中组合。透明标识、游戏头像和网页无需底板。
- [线性控件](../desktop/appearance.py) 使用 24 单位画布。游戏按 `UiDraw.Glyph` 顺序索引六个控件，调整图集顺序时须同步修改枚举。

在工程根目录使用已有 Python 和 PySide6 环境执行 `python -m scripts.build_brand`。该命令更新本目录、Fabric 图标与聊天纹理，macOS 同时通过 iconutil 导出 ICNS。再执行 `python -m scripts.build_app` 并构建客户端 JAR。请编辑源文件后重新生成，避免手改导出文件。
