"""Dimensioned references, identity matching and family selection. No model or network I/O."""

import math
import re
from dataclasses import dataclass
from urllib.parse import quote

from . import geometry
from .blueprint import check_size


@dataclass(frozen=True)
class Reference:
    name: str
    height_m: float
    width_m: float
    depth_m: float
    sources: tuple[str, ...]
    description: str
    family: str
    aliases: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()
    estimates: tuple[str, ...] = ()
    photo: str = ""
    credit: str = ""
    # Vertical stations above ground, in metres. Their meaning depends on the family.
    levels: tuple[float, ...] = ()
    tilt_deg: float = 0


def _photo(filename: str) -> str:
    return "https://commons.wikimedia.org/wiki/File:" + quote(filename)


CATALOGUE = (
    Reference(
        "埃菲尔铁塔",
        330,
        125,
        125,
        ("https://www.toureiffel.paris/fr/le-monument/chiffres-cle",),
        "巴黎，1889 年建成。采用含天线的现状外形，四座弧形桁架塔脚支撑三层平台。",
        "lattice",
        ("艾菲尔铁塔", "巴黎铁塔", "eiffel tower", "tour eiffel"),
        (
            "官网 · 高可信度 · 高 330 米，正方形基座边长 125 米，单脚宽 25 米。",
            "官网 · 高可信度 · 平台在 57、115、276 米，初建高度 312 米。",
        ),
        ("塔身收分、拱曲线、平台边长及交叉支撑间距为外观近似，未重建电梯和室内。",),
        _photo("Eiffel_Tower_from_the_Champ_de_Mars_under_a_clear_blue_sky,_Paris.jpg"),
        "NYC-Man2026 · CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/",
        (57, 115, 276),
    ),
    Reference(
        "胡夫金字塔",
        146.5,
        230.37,
        230.37,
        (
            "https://egymonuments.gov.eg/monuments/the-great-pyramid/",
            "https://gizamedia.rc.fas.harvard.edu/documents/stadelmann_treasures_112-137.pdf",
        ),
        "埃及吉萨，约公元前 26 世纪。按完工时期的石灰岩外壳复原，照片为现存遗迹。",
        "pyramid",
        (
            "吉萨大金字塔",
            "吉萨大金字塔遗址",
            "great pyramid of giza",
            "pyramid of khufu",
            "khufu",
            "cheops",
        ),
        (
            "埃及旅游和文物部 · 高可信度 · 原高 146.5 米，表层为图拉石灰岩。",
            "Stadelmann · 高可信度 · 方形边长 230.37 米，原高 146.59 米，与前者差 0.09 米。",
        ),
        ("仅表现表壳，内部留空。纹理和砌体缝隙为示意，不推测尖顶材质与墓室。",),
        _photo("Giza_Great_Pyramid_of_Khufu_(9793898043).jpg"),
        "Gary Todd · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
    ),
    Reference(
        "卡夫拉金字塔",
        143.5,
        215.5,
        215.5,
        (
            "https://egymonuments.gov.eg/monuments/pyramid-complex-of-khafre-khefren/",
            "https://baly.kenyon.edu/slides/5008",
        ),
        "埃及吉萨，胡夫之后的卡夫拉王陵。按历史原貌复原外壳。",
        "pyramid",
        ("哈夫拉金字塔", "pyramid of khafre", "khafre", "khefren"),
        (
            "埃及旅游和文物部与 Kenyon College 馆藏 · 一致 · 原高 143.5 米。",
            "Kenyon College 馆藏引 Fakhry · 中可信度 · 方形边长 215.5 米。",
        ),
        ("沿用同类石灰岩外壳配色，未还原内部。",),
        _photo("Pyramid_of_Khafre_(Cheprhen),_Giza,_GG,_EGY_(47902721891).jpg"),
        "Warren LeMay · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
    ),
    Reference(
        "天坛祈年殿",
        38.9,
        91,
        91,
        (
            "https://www.visitbeijing.com.cn/article/47QkVhmQwWT",
            "https://www.visitbeijing.com.cn/article/47QrN2jwry4",
        ),
        "北京天坛祈谷坛与祈年殿现状。含三层坛，综合估高 38.9 米，檐口及彩画简化。",
        "hall",
        ("祈年殿", "hall of prayer for good harvests", "qiniandian"),
        (
            "北京旅游网第 1 篇 · 中可信度 · 圆坛高 5.6 米，各层直径 91、80、68 米。",
            "第 1 篇 · 殿径 32.7 米，三重蓝瓦、金顶。两文均描述中心四柱及两圈各十二柱。",
            "两文殿高记载为 38 与 33.3 米，是否含台基未统一。",
        ),
        (
            "取 33.3 米殿高加 5.6 米坛高。柱圈半径、屋面曲率、檐口高度和门窗按比例近似。",
            "不布置推测性祭器、家具或壁画。",
        ),
        _photo("Temple_of_Heaven_-_Hall_of_Prayer_for_Good_Harvests.jpg"),
        "xiquinhosilva · CC BY 2.0 · https://creativecommons.org/licenses/by/2.0/",
        (5.6, 14, 20, 26),
    ),
    Reference(
        "比萨斜塔",
        56,
        15.5,
        15.5,
        (
            "https://www.visittuscany.com/en/attractions/the-leaning-tower-of-pisa/",
            "https://www.visittuscany.com/en/attractions/piazza-dei-miracoli/",
            "https://ocw-camins.upc.edu/materials_guia/250131/2023/problemes-enunciats-tema6.pdf",
        ),
        "意大利比萨，1173 年始建的八层钟塔。按地表塔径计宽，倾斜后总占地更宽。",
        "campanile",
        ("比萨钟塔", "leaning tower of pisa", "torre pendente di pisa"),
        (
            "托斯卡纳旅游官网 · 高可信度 · 地面以上约 56 米，八层，倾斜约 4°。",
            "加泰罗尼亚理工大学教学资料 · 中可信度 · 塔身截面外径 15.5 米。",
        ),
        ("逐层移动中心模拟倾斜，分层间距和钟室宽度近似。小比例时减少拱廊的柱数。",),
        _photo("Leaning_Tower_of_Pisa_vert.jpg"),
        "FunkUgly · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
        tilt_deg=4,
    ),
    Reference(
        "伊丽莎白塔",
        96,
        12,
        12,
        (
            "https://www.parliament.uk/about/living-heritage/building/palace/big-ben/facts-figures/",
            "https://www.parliament.uk/globalassets/documents/commons-information-office/Big-Ben.pdf",
        ),
        "伦敦议会大厦。大本钟指塔内的大钟，本方案复原塔体外观和四面钟盘。",
        "clock",
        ("大本钟", "big ben", "elizabeth tower"),
        (
            "英国议会 · 高可信度 · 约高 96 米，方形边长 12 米。",
            "英国议会 · 高可信度 · 四面钟盘直径 7 米，中心离地 55 米。",
        ),
        ("指针为固定示意。按石塔、钟室和金属屋顶分段近似，建议至少 96 格高。",),
        _photo("Elizabeth_Tower_(Big_Ben)_with_The_Shard,_Westminster_-_October_2023.jpg"),
        "Mellongowonderer · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
        (55,),
    ),
    Reference(
        "泰姬陵",
        73.1,
        95.65,
        95.65,
        (
            "https://ignca.gov.in/Asi_data/82052.pdf#page=95",
            "https://www.tajmahal.gov.in/the-taj-exteriors.aspx",
        ),
        "印度阿格拉。复原大理石主陵、方台与四座角塔，不含河岸、清真寺和花园。",
        "mausoleum",
        ("taj mahal", "tāj mahal"),
        (
            "印度考古资料 · 高可信度 · 方台边长 95.65 米、高约 6 米，主陵宽 57.3 米。",
            "印度考古资料 · 四角塔各高 41 米、底径约 5.8 米，主穹顶高 23 米，顶饰高 9.8 米。",
            "泰姬陵官网 · 主穹顶周围有四座小亭，四角塔略向外倾斜。",
        ),
        (
            "合高按基台 6 米、主陵 57.3 米和顶饰 9.8 米估算。角塔按竖直建模，省略嵌花。",
            "官网和考古资料对鼓座高度口径有差异，按考古资料采用 12 米。",
        ),
        _photo("Taj_mahal_Agra.jpg"),
        "Suresh rangi · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
        (6, 28.3, 40.3, 63.3),
    ),
    Reference(
        "古罗马斗兽场",
        48.5,
        189,
        156,
        (
            "https://www.turismoroma.it/en/node/1155",
            "https://marble.nd.edu/item/142b49cb-48a3-4f1e-8de9-38d69e52ce13",
        ),
        "意大利罗马。按四层完整外墙的历史形制复原，参考图为残存遗迹。",
        "arena",
        ("罗马斗兽场", "斗兽场", "罗马竞技场", "colosseum", "colosseo", "flavian amphitheatre"),
        (
            "罗马旅游局 · 长 189 米、宽 156 米、高逾 48 米，下三层各有 80 拱，顶层有窗。",
            "圣母大学建筑馆藏 · 记录高度 48.5 米，长 188 米，宽 156 米。",
        ),
        (
            "长轴差异取旅游局值。场心尺寸有 76×46 米与 86×54 米两说，取前者。",
            "等角近似开间。小比例时合并拱廊开间。看台为示意，未还原地下空间和雕像。",
        ),
        _photo("Colosseum,_Rome.jpg"),
        "Julian Lupyan · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
    ),
    Reference(
        "巴黎圣母院",
        96,
        48,
        127,
        (
            "https://www.notredamedeparis.fr/en/understand/architecture/plans/",
            "https://www.notredamedeparis.fr/en/understand/architecture/the-spire/",
        ),
        "巴黎哥特式教堂。按 2019 年火灾前的历史外观复原中央尖顶、西立面双塔及飞扶壁。",
        "cathedral",
        ("notre-dame de paris", "notre dame de paris", "notre dame cathedral"),
        (
            "教堂官网 · 高可信度 · 长 127 米、宽 48 米、塔高 69 米，西立面 43.5 米宽、45 米高。",
            "教堂官网 · 西玫瑰窗直径 9.7 米，横厅 48×14 米。尖顶总高 96 米。",
        ),
        ("屋脊、扶壁、窗格与后殿为简化体量，未逐项复原雕像和室内。",),
        _photo("West_facade_of_Notre-Dame_de_Paris,_1_August_2014.jpg"),
        "Glmdvd · CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/",
        (33, 43, 45, 69),
    ),
    Reference(
        "悉尼歌剧院",
        67,
        120,
        183,
        (
            "https://www.sydneyoperahouse.com/our-story/the-spherical-solution",
            "https://www.sydneyoperahouse.com/sites/default/files/collaborodam_assets/"
            "tourism-sales-manual-december-2020.pdf#page=4",
            "https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent"
            "?AttachRef=MP07_0142%2120190821T023142.022+GMT#page=6",
            "https://whc.unesco.org/en/list/166",
        ),
        "澳大利亚悉尼，1973 年启用。以海平面为底，近似重建三组帆状屋顶和基座。",
        "sails",
        ("sydney opera house",),
        (
            "官网 · 高可信度 · 屋顶采用球面几何，最高点海拔 67 米。",
            "新南威尔士州规划报告 · 长 183 米、最宽 120 米。",
            "联合国教科文组织 · 两座主厅和餐厅各有一组相互交叠的壳顶。",
        ),
        (
            "两向圆弧近似帆壳，非原设计共球切片。壳顶形状及相对位置、基座高度按印象估计。",
            "水平地形替代海平面，未复原海港与室内。",
        ),
        _photo("The_Sydney_Opera_House._Australia.jpg"),
        "Bernard Spragg. NZ · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
    ),
)

_FAMILIES = {"金字塔": "pyramid", "方塔": "tower", "圆塔": "cylinder", "穹顶": "dome"}
_NUMBER = r"([0-9]{1,4}(?:[.][0-9]{1,4})?)"
_DIMENSIONS = re.compile(
    r"(.{1,80}?)\s+(金字塔|方塔|圆塔|穹顶)\s+" + r"\s*[x×*]\s*".join([_NUMBER] * 3)
)


def identify(text: str) -> Reference:
    """Return a local record or parse the explicit 'name family width×height×depth' form."""
    if not isinstance(text, str) or not 1 <= len(text) <= 512:
        raise ValueError("请输入 1–512 个字符的建筑名称。")
    query = text.strip().casefold()
    if match := _DIMENSIONS.fullmatch(query):
        label, kind, width, height, depth = match.groups()
        if min(float(width), float(height), float(depth)) <= 0:
            raise ValueError("尺寸必须大于零。")
        return Reference(
            label.strip(),
            float(height),
            float(width),
            float(depth),
            (),
            "手工尺寸 · " + kind + "体量推演，尚无独立来源核实。",
            _FAMILIES[kind],
            estimates=("尺寸和构件族均由用户指定，未核实历史细节。",),
        )
    matches = [
        ref for ref in CATALOGUE if any(alias in query for alias in (ref.name, *ref.aliases))
    ]
    if len(matches) > 1:
        raise ValueError("匹配多个对象，请只指定一个建筑。")
    if not matches:
        raise ValueError(
            "未确定建筑。请补充资料或输入「名称 金字塔 230.37×146.5×230.37」等宽高深。"
        )
    return matches[0]


def reconstruct(ref: Reference, height: int) -> geometry.Blocks:
    """Generate local XYZ in blocks using a uniform metric scale, including Y."""
    if type(height) is not int or not 12 <= height <= 384:
        raise ValueError("蓝图高度应为 12–384 格的整数。")
    if not all(
        type(n) in (int, float) and 0 < n <= 10000 and math.isfinite(n)
        for n in (ref.height_m, ref.width_m, ref.depth_m)
    ):
        raise ValueError("真实尺寸无效。")
    scale = height / ref.height_m
    if not math.isfinite(scale) or max(ref.width_m, ref.depth_m) * scale > 512:
        raise ValueError("建筑占地超过 512 格，请降低复刻高度。")
    width, depth = round(scale * ref.width_m), round(scale * ref.depth_m)
    if min(width, depth) < 3:
        raise ValueError("比例过小，宽度和深度各需至少三格。")
    check_size((width, height, depth))
    if (
        len(ref.levels) > 4
        or any(type(y) not in (float, int) or not 0 < y < ref.height_m for y in ref.levels)
        or type(ref.tilt_deg) not in (float, int)
        or not 0 <= ref.tilt_deg <= 10
    ):
        raise ValueError("档案的标高或倾角无效。")
    levels = tuple(round(y * height / ref.height_m) for y in ref.levels)
    if ref.family == "cathedral":
        return geometry.cathedral(width, height, depth, levels)
    if ref.family == "sails":
        return geometry.sails(width, height, depth)
    if ref.family == "clock":
        if len(levels) != 1:
            raise ValueError("钟塔需要表盘中心高度。")
        return geometry.clock_tower(width, height, levels[0])
    if ref.family == "mausoleum":
        return geometry.mausoleum(width, height, levels)
    if ref.family == "arena":
        return geometry.arena(width, height, depth)
    if ref.family == "pyramid":
        return geometry.pyramid(width, height, depth)
    if ref.family == "lattice":
        return geometry.lattice(width, height, levels)
    if ref.family == "hall":
        return geometry.hall(width, height, levels)
    if ref.family == "campanile":
        return geometry.campanile(width, height, ref.tilt_deg)
    return geometry.mass(width, height, depth, ref.family)
