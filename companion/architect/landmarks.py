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
    if ref.family == "pyramid":
        return geometry.pyramid(width, height, depth)
    if ref.family == "lattice":
        return geometry.lattice(
            width, height, tuple(round(y * height / ref.height_m) for y in ref.levels)
        )
    if ref.family == "hall":
        return geometry.hall(
            width, height, tuple(round(y * height / ref.height_m) for y in ref.levels)
        )
    if ref.family == "campanile":
        return geometry.campanile(width, height, ref.tilt_deg)
    return geometry.mass(width, height, depth, ref.family)
