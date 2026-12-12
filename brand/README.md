# MineCompanion 标识

![应用图标和透明标识在深浅背景下的尺寸对照](../docs/client/refresh/scales.png)

保留原稿的对称菱形顶面、竖棱与两只短竖眼。侧面的小发夹、额前的一处折角和两点腮红来自默认角色。透明标识直接放在界面底色上。macOS 和 Fabric 列表图标使用同一块粉白底板，避免重复叠加圆角和阴影。

## 选用资源

| 场景 | 矢量 | 位图 |
|---|---|---|
| 深色背景 | [浅色线条](mark-on-dark.svg) | [透明 PNG](mark-on-dark.png) |
| 浅色背景 | [深色线条](mark-on-light.svg) | [透明 PNG](mark-on-light.png) |
| 单色反白 | [白色](white.svg) | [透明 PNG](white.png) |
| 单色正黑 | [黑色](black.svg) | [透明 PNG](black.png) |
| 应用入口 | [macOS ICNS](Companion.icns) | [1024 × 1024 PNG](MineCompanion.png) |

透明 PNG 均为 1024 × 1024。深色界面使用奶白轮廓 `#FFF9FB` 和浅粉 `#FFADC7`，浅色界面使用深梅灰 `#392D38` 和玫瑰粉 `#B04770`。图标底板为 `#FFEFF4`，发夹为 `#CE527C`。桌面与游戏面板的就绪状态共用对应主题的粉色，等待与错误仍有各自的提示。

## 伙伴形象

![官方 Slim 皮肤正面与背面](skins/preview.png)

短发以珍珠白为底，发缝从头顶斜向额前，刘海在中线偏右一格留出和图标对应的缺口。用淡粉反光和灰紫阴影区分鬓发、后脑和发尾。粉色交叉发夹、短竖眼和腮红沿用原来的位置。

墨蓝裙装用 `#393F62`、`#5D618E` 和 `#858BB9` 表现褶裥。奶白袖、玫瑰色领结和背后系带呼应发色，浅金色只出现在领扣与鞋扣。基础层保留完整面部与服装，第二层在发缝、发尾和裙褶间留空。Slim 和 Classic 的手臂分别宽三像素和四像素，共用同一套配色。

- [默认 Slim](skins/companion_slim.png) · [Classic](skins/companion_classic.png) · [实际游戏截图](../docs/client/refresh/skin-world.png)
- [像素源文件与色板](../scripts/build_skin.py) · [立体预览](../desktop/skin_panel.py) · [导入与本机显示范围](../docs/client/client-refresh.md#伙伴外观)

运行 `python -m scripts.build_skin` 同时导出两套 64 × 64 RGBA 贴图、Mod 内置副本及静态预览。句点是第二层的透明像素。预览与游戏使用相同的贴图，光照和姿势会有差别。

## 开场和眨眼

[深浅色并排预览](../docs/client/refresh/intro.mp4)由 Cocoa 窗口取帧。开场只显示居中的方块头像，进入首页后按随机间隔眨眼。图标、Dock 和游戏头像均使用静态资源。节奏由 [Qt 动画](../desktop/intro.py) 控制。

两个眼睛元素分别在自身中心建立局部原点，父组保留原稿的 −7° 倾角和旋转轴。眨眼只改变眼睛的 `scale(1 y)`，缩至原高度的 17% 再恢复。编辑时保留原点和局部缩放标记。切勿缩放整个眼睛组，否则两只眼睛的中心会因透视高度差而移动。

## 维护

- [标准 SVG](../desktop/assets/companion.svg) 使用 180 × 180 坐标系，菱形顶点依次为 (25, 51)、(90, 18)、(155, 51)、(90, 84)。竖棱长度为 71，轮廓线宽 5.7，刘海线宽 4.4。顶面和刘海使用 22% 不透明度的粉色。
- [小尺寸 SVG](../desktop/assets/companion-small.svg) 保留投影与眼睛中心，加粗外框与发夹。16 和 32 像素应用图标省去刘海与腮红，保留眼睛之间的空隙。
- [应用底板](../desktop/assets/app-tile.svg) 单独维护。标准图形和底板在 [Qt 渲染器](../desktop/brand.py) 中组合。透明标识、游戏头像和网页无需底板。
- [线性控件](../desktop/appearance.py) 使用 24 单位画布。游戏按 `UiDraw.Glyph` 顺序索引六个控件，调整图集顺序时须同步修改枚举。

在工程根目录使用已有 Python 和 PySide6 环境执行 `python -m scripts.build_brand`。该命令更新本目录、Fabric 图标与聊天纹理，macOS 同时通过 iconutil 导出 ICNS。再执行 `python -m scripts.build_app` 并构建客户端 JAR。请编辑源文件后重新生成，避免手改导出文件。
