# 建筑资料与重建口径

> 以下记录首轮基线。第二轮的巴黎圣母院、面片体素化、构件与模型能力见[高精度实验和审查](high-fidelity/AUDIT.md)。

## 预先定义的离线质量门槛

首轮以 48、64、96 格高的独立生成结果验收，不能把几何自检当作实机回读。
对照对象是原尺寸、已发表的关键构件及解析几何轮廓。没有实测网格时不报告实测体素 IoU
或 Chamfer 距离。所有结果还要人工对照照片，特别留意塔身格构和屋面比例。

* 相同坐标系按成品高度和资料高度归一。X 和 Z 尺寸各容许 1.5 格或 3% 中较大者。
  每层有方块，所有体素必须通过共有面连到地基。对称轴反射后重叠率至少 98.5%。
* 金字塔正、侧面与理想三角形投影 IoU 均须达到 0.925，顶边至多两格，底边闭合。
  卡夫拉金字塔使用独立资料与相同的方锥算法，不设专用分支。
* 格构塔必须有四个分离支座，边长与 25 米换算值相差不超过 1.5 格。检查 57、115、276 米
  三处平台的中心区、下部中央拱洞、收窄的上塔和顶端天线。24–47 格仅作缩略预览。
* 祈年殿检查白色圆坛、朱柱、三重独立蓝檐逐层收分和金色宝顶。坛及殿体的高度口径有冲突，
  选择值和估算见下文。
* 斜钟塔检查八层分隔、实测体素中心偏移和横向镜像。倾斜方向的包络同时包含基部直径、
  轴心偏移及钟室收分，因此按基部测宽，轴心位移容许 1.5 格误差。
* 手工补充的尺寸只能检查约束、连通与尺度，缺少已核资料时不得据此宣称真实还原通过。

## 资料口径与重建方法

`companion/architect/landmarks.py` 的每份档案保存名称、别名、构件族、米制外形尺寸、资料链接、
资料口径和近似项。目录内只保留自行编写的事实摘要、数字和链接。测绘图、照片、模型和
第三方蓝图均不随仓库分发。保留区域不会因内部简化而被当作应挖空区域。

| 对象与来源 | 尺度与主要算法 | 不确定性 |
| --- | --- | --- |
| [埃菲尔铁塔官网](https://www.toureiffel.paris/fr/le-monument/chiffres-cle) | 按现状总高 330 米、底边 125 米、塔脚 25 米换算。在三层平台标高之间插值弦杆、复制面连通斜撑，四向映射拱架。 | 采用官网现行数据。初建高度与加装天线后的高度不能互换。未按铆钉、升降机或餐厅建模。建议 96 格以上。 |
| [埃及旅游和文物部](https://egymonuments.gov.eg/monuments/the-great-pyramid/)及 [Stadelmann 的研究](https://gizamedia.rc.fas.harvard.edu/documents/stadelmann_treasures_112-137.pdf) | 胡夫金字塔采用 146.5 米原高及 230.37 米底边。相邻方锥截面以露台搭接，转角处保持面连通。 | 后者对原高的估计大 0.09 米。只复原外皮，照片为失去大部分贴面后的现状。 |
| [埃及旅游和文物部](https://egymonuments.gov.eg/monuments/pyramid-complex-of-khafre-khefren/)及 [Kenyon College 的馆藏说明](https://baly.kenyon.edu/slides/5008) | 卡夫拉金字塔使用 143.5 米原高和 215.5 米底边。仅替换档案参数。 | 此例验证同族泛化，不说明能自动推断任意复杂建筑。 |
| [北京旅游网资料一](https://www.visitbeijing.com.cn/article/47QkVhmQwWT)和[资料二](https://www.visitbeijing.com.cn/article/47QrN2jwry4) | 祈年殿取 33.3 米加 5.6 米圆坛。三重台地直径 91、80、68 米。椭圆扫描线生成台阶、墙圈和蓝瓦。三圈 12、12、4 柱的柱头用放射梁连接檐口。 | 两文的殿高分别为 38 米和 33.3 米。两者有无计入基座未核清。38.9 米是估算值，屋檐标高、配色和门窗节奏是设计近似。 |
| [托斯卡纳旅游局的斜塔资料](https://www.visittuscany.com/en/attractions/the-leaning-tower-of-pisa/)、[倾角说明](https://www.visittuscany.com/en/attractions/piazza-dei-miracoli/)及[截面资料](https://ocw-camins.upc.edu/materials_guia/250131/2023/problemes-enunciats-tema6.pdf) | 比萨斜塔用 56 米地上高度、15.5 米塔径、约 4° 倾角。八层环廊按标高横移，轴心错位处补齐支撑。 | 按直轴剪切近似倾角，未模拟多期修建造成的弯曲。 |

### 参考图片

按需从 Wikimedia Commons 读取 500 像素 JPEG 缩略图。必须用 `credit` 和 `photo` 一起展示。
下列文件按各自许可使用，未改变作品内容。更换图片或上游重编码时须重新核实文件与许可，
通过审核后更新 `research.py` 中的 SHA-256。

* [埃菲尔铁塔日景](https://commons.wikimedia.org/wiki/File:Eiffel_Tower_from_the_Champ_de_Mars_under_a_clear_blue_sky%2C_Paris.jpg)，NYC-Man2026，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
* [胡夫金字塔](https://commons.wikimedia.org/wiki/File:Giza_Great_Pyramid_of_Khufu_%289793898043%29.jpg)，Gary Todd，[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。
* [祈年殿](https://commons.wikimedia.org/wiki/File:Temple_of_Heaven_-_Hall_of_Prayer_for_Good_Harvests.jpg)，xiquinhosilva，[CC BY 2.0](https://creativecommons.org/licenses/by/2.0/)。
* [比萨斜塔](https://commons.wikimedia.org/wiki/File:Leaning_Tower_of_Pisa_vert.jpg)，FunkUgly，[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。

### 未收录的建筑与在线查询

`identify("自有模型 金字塔 30.5×32×42")` 使用宽、高、深的米制尺寸。支持金字塔、方塔、圆塔和穹顶，
仅作为手工给定外轮廓。未命中或匹配多个内置对象时会明确报错。

`research.lookup(name)` 只接受短名称。通过 [Wikidata 查询接口](https://www.wikidata.org/wiki/Wikidata:Data_access)
取得最多三条候选，并仅提取非废弃的米制高度、宽度、长度和直径。保留冲突测量值。
[结构化数据采用 CC0](https://www.wikidata.org/wiki/Wikidata:Licensing)。本地缓存仅保留最近 32 个成功结果。
资料服务拒绝重定向、压缩传输、异常类型和超限响应。不会跟随候选条目的 URL、调用模型或写入世界。

### 本机验证

在独立 Python 进程进行了只读真实网络检查。四张白名单缩略图均通过哈希校验。
“Eiffel Tower” 返回 Q243 及历史高度 300、324、330 米，另有同名候选。
“悉尼歌剧院” 返回 Q45178 的 67 米高度，未提供足以推断外形的全部尺寸。
“卢浮宫金字塔” 返回 Q13397 的 35.42 米长宽，未据此推测高度。
网络结果会变化，回归测试用明确标注的 HTTP 替身，不要求网络或付费服务。

运行 `python -m pytest -q tests/test_architect_landmarks.py`。测试涵盖固定尺寸、同族泛化、
未知尺寸、断开的楼层和改色、倾斜、下载限制和资料冲突。验收仅限离线几何和资料接口。

## 扩展案例的验收口径

仍按 48、64、96 格高及上述通用约束独立验收。对钟塔和陵墓的评估以地上地面为标高零点。

* 伊丽莎白塔须有四面发光表盘，中心高 55 米、直径 7 米，量化偏差各不超过 1.5 格。
  顶部必须显著收分，检查尖顶。
* 泰姬陵要求四角均有独立的尖塔，轴心对称，塔身按基台以上 41 米换算，误差不超过
  1.5 格。穹顶必须先扩后收，金色尖顶居中，四面拱门朝向正确。
* 斗兽场要求三层独立拱廊和带窗顶层。按倾角无关的椭圆长短轴投影验收，
  外轮廓与理想椭圆的面积 IoU 至少 0.97。中央开放，无人造屋顶遮挡。
* 巴黎圣母院以 2019 年火灾前的外观为目标。仅对左右两侧测镜像重合度。西立面双塔高
  69 米，玫瑰窗直径 9.7 米，允许 1.5 格误差。检查三处敞开的西立面入口及中轴尖顶。
* 悉尼歌剧院为非对称体量。两组主厅和一组较小的餐厅壳顶在基座上方应分成三个
  连通群。两个主厅的纵向天际线各至少出现三处峰顶，且必须有玻璃幕墙。这里不以
  镜像作为验收条件。最高点按海平面计，不能当作地面以上的建筑净高。

### 扩展案例的依据

| 对象 | 资料口径与实现 |
| --- | --- |
| 英国议会的[现行说明](https://www.parliament.uk/about/living-heritage/building/palace/big-ben/facts-figures/)与[历史资料](https://www.parliament.uk/globalassets/documents/commons-information-office/Big-Ben.pdf) | “大本钟”指塔内的大钟。以整座伊丽莎白塔为目标，复原 12 米方形塔体、四面钟盘和约 96 米高的尖顶。指针为静态示意。 |
| [印度考古资料](https://ignca.gov.in/Asi_data/82052.pdf#page=95)和[泰姬陵官网](https://www.tajmahal.gov.in/the-taj-exteriors.aspx) | 以边长 95.65 米的方台为范围。平台 6 米，主陵 57.3 米，金色顶饰 9.8 米，合计约 73.1 米。鼓座采用考古资料 12 米高度。将拱门、切角、葱形穹顶、四座小亭及角塔分别建模。未精确模拟角塔向外的微小倾斜。 |
| [罗马旅游局](https://www.turismoroma.it/en/node/1155)和[圣母大学馆藏](https://marble.nd.edu/item/142b49cb-48a3-4f1e-8de9-38d69e52ce13) | 两者分别记录 189 与 188 米长轴，取前者。短轴 156 米，高度按后者的 48.5 米。三层拱门按椭圆参数等分，顶层交替开窗。场心采用前者的 76×46 米。按历史完整形制，未还原现有缺口。 |
| 巴黎圣母院的[平面尺寸](https://www.notredamedeparis.fr/en/understand/architecture/plans/)和[尖顶说明](https://www.notredamedeparis.fr/en/understand/architecture/the-spire/) | 采用 127×48 米平面及 96 米历史尖顶。以中殿、横厅、双塔、飞扶壁和三道尖拱构成轮廓，省略逐尊雕像。 |
| [悉尼歌剧院工程资料](https://www.sydneyoperahouse.com/our-story/the-spherical-solution)、[海拔](https://www.sydneyoperahouse.com/sites/default/files/collaborodam_assets/tourism-sales-manual-december-2020.pdf#page=4)、[州政府报告](https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=MP07_0142%2120190821T023142.022+GMT#page=6)及[世界遗产说明](https://whc.unesco.org/en/list/166) | 采用 183×120 米平面，计入基座后按最高海拔 67 米缩放。双向弧线近似三组帆壳；原结构的精确共球构造及海岸地形未复原。 |

以下新增参考图均通过只读网络与 SHA-256 校验。仅展示原作缩略图。前五张使用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。

* [卡夫拉金字塔](https://commons.wikimedia.org/wiki/File:Pyramid_of_Khafre_%28Cheprhen%29%2C_Giza%2C_GG%2C_EGY_%2847902721891%29.jpg)，Warren LeMay。
* [伊丽莎白塔](https://commons.wikimedia.org/wiki/File:Elizabeth_Tower_%28Big_Ben%29_with_The_Shard%2C_Westminster_-_October_2023.jpg)，Mellongowonderer。
* [泰姬陵](https://commons.wikimedia.org/wiki/File:Taj_mahal_Agra.jpg)，Suresh rangi。
* [斗兽场遗迹](https://commons.wikimedia.org/wiki/File:Colosseum%2C_Rome.jpg)，Julian Lupyan。
* [悉尼歌剧院](https://commons.wikimedia.org/wiki/File:The_Sydney_Opera_House._Australia.jpg)，Bernard Spragg. NZ。
* [巴黎圣母院西立面](https://commons.wikimedia.org/wiki/File:West_facade_of_Notre-Dame_de_Paris%2C_1_August_2014.jpg)，Glmdvd，[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。

## 使用本地 GeoJSON 建筑轮廓

导入单个 [GeoJSON Polygon](https://www.rfc-editor.org/rfc/rfc7946.html#section-3.1.6)
时，请保留 `Feature` 的来源和授权属性。仅含该要素的 `FeatureCollection` 也可使用。
这是一个自制测试轮廓，可保存为 `sample.geojson`，以 24 格高度预览。

```json
{
  "type": "Feature",
  "properties": {
    "source": "synthetic footprint",
    "license": "user-owned",
    "height": 12,
    "building:levels": 3,
    "roof:shape": "gabled",
    "roof:height": 2,
    "building:material": "brick",
    "roof:material": "tiles",
    "rotation": 90
  },
  "geometry": {
    "type": "Polygon",
    "coordinates": [[[0,0],[0.0002,0],[0.0002,0.0001],[0,0.0001],[0,0]]]
  }
}
```

* 经纬度顺序为经度、纬度。局部采用 [WGS 84 椭球](https://epsg.io/7030-ellipsoid)
  在包围盒中心纬度的曲率半径换算米制。示例约为 22.26×11.06 米，每米两格，
  顺时针旋转 90° 后蓝图宽 22、高 24、深 45 格。初始 X 向东，Z 向南，
  `rotation` 支持 0、90、180、270。可选的第三维海拔不参与落地，
  必须由游戏现场勘测确定地面高度，坡地和未加载区域按选址检查处理。
* 属性参考 [Simple 3D Buildings](https://wiki.openstreetmap.org/wiki/S3DB) 的子集。
  优先使用含屋顶的总高 `height`，长度单位为米。如果仅给 `building:levels`，
  每层估算 3 米，层数限 1 至 128。平顶 `flat` 为默认选项。
  双坡 `gabled` 和四坡 `hipped` 可指定 `roof:height`，省略时按总高 20% 估计，
  仅给层数时估为 1.5 米。双坡的 `roof:orientation` 可选沿长边 `along` 或
  垂直长边 `across`。墙体和屋面可选 brick、stone、wood、concrete、
  tiles、slate、marble。门洞、玻璃窗、楼板和屋顶均由规则推演，只用于粗体量参考。
* `source` 须标明作者或来源，最长 240 字符。`license` 支持 user-owned、
  CC0-1.0、Public Domain、CC-BY-4.0、CC-BY-SA-4.0、ODbL-1.0。
  程序保留用户声明和文件 SHA-256，不联网核验权利。OpenStreetMap 数据需声明
  ODbL，导入时补入[贡献者署名链接](https://www.openstreetmap.org/copyright)。
  公开分享时仍须遵守原始许可和[署名要求](https://wiki.openstreetmap.org/wiki/Attribution)。
* 输入限制为 1 MiB，最多 16 个闭合环、512 个坐标点。可保留独立内庭，拒绝
  自交、重复顶点、嵌套内庭、离地建筑及极区。单体局部宽深均限 1 至 2000 米。
  目标高度 4 至 384 格，宽深至少 4 格，任意边不超过 512 格，包围盒上限 1200 万格，
  实际方块上限 25 万。扫描线按格心离散，若轮廓断开、内庭消失或占地面积偏差超过
  20% 即拒绝。自动化覆盖自制轮廓及模拟地形，未据此验证真实测绘或在线施工。

## 复现离线预览与性能检查

在项目根目录运行 `python -m scripts.benchmark_architect --output ./architect-benchmark`。
命令生成 `benchmark.json`、十张独立的 1536×1248 桌面渲染图和 5×2 的
`atlas.png`。省略输出目录时，仅把结果打印到标准输出。此命令离线运行，不读取存档、
玩家数据或模型配置，不涉及施工。

每例由名称和高度生成蓝图，记录包含参数化重建、几何验收和版本计算的单次用时。
首帧从新建 Scene 开始计时，第二帧复用同一视角的表面缓存。检查两帧像素一致后，
再独立重建，核对蓝图版本，并用 tracemalloc 记录第二轮 Python 分配峰值。
峰值不包含 Qt 原生内存。单次用时随硬件、初次加载与缓存状态变化，
无法直接推断交互时的持续帧率。

图集仍需人工对照参考图。当前悉尼歌剧院的各组帆壳轮廓偏圆，部分玻璃幕墙
在这个视角下被遮挡。几何检查只核实壳顶分组、峰数和玻璃存在。
后续应按侧立面校准壳顶弧线与玻璃退距，并复测对应版本。
