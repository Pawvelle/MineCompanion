"""Bounded user-role context for catalogue references and explicitly selected recipes."""

import json
import math
import re

from .assembly import Draft
from .atelier import Elevation
from .design import Recipe, projection
from .landmarks import CATALOGUE, Reference


def compact(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def evidence(reference: Reference) -> dict:
    """Send only curated records. Reopened project metadata may have been edited."""
    if not isinstance(reference, Reference):
        raise ValueError("建筑参考资料无效")
    size = [reference.width_m, reference.height_m, reference.depth_m]
    if any(type(v) not in (int, float) or not 0 < v <= 10000 or not math.isfinite(v) for v in size):
        raise ValueError("建筑尺寸无效")
    if not reference.sources:
        return {"size_m": size, "status": "用户指定尺寸，未核验，无公开来源"}
    ref = next(
        (
            item
            for item in CATALOGUE
            if item.name == reference.name
            and item.family == reference.family
            and [item.width_m, item.height_m, item.depth_m] == size
            and tuple(reference.sources) == item.sources
        ),
        None,
    )
    if ref is None:
        raise ValueError("参考资料与本地目录不匹配")
    if ref.name != "巴黎圣母院":
        return dict(
            name=ref.name,
            size_m=size,
            sources=ref.sources,
            scope=ref.description,
            facts=ref.facts,
            estimates=ref.estimates,
        )

    # ND-West-1 in docs/architect/high-fidelity/REFERENCE.md. All distances in metres.
    survey = Elevation.paris(ref)
    site = "https://www.notredamedeparis.fr/"
    return dict(
        name=ref.name,
        scope="2019 年 4 月火灾前主堂，十九世纪改建后。西面 −Z。尺寸单位米",
        size_m=size,
        sources={
            "P": ref.sources[0],
            "W": site + "en/understand/architecture/the-western-facade/",
            "E": site + "comprendre/architecture/facades-architecture-exterieure/",
            "I": [
                site + "comprendre/architecture/larchitecture-interieure/",
                site + "en/understand/architecture/the-stained-glass-windows/",
            ],
            "S": site + "comprendre/architecture/la-fleche/",
            "D": "https://commons.wikimedia.org/wiki/File:140_of_%27The_Historical_Monuments_"
            "of_France%27_(11090136633).jpg",
            "F": ref.photo,
        },
        records={
            "P": {
                "西面宽": survey.front_width,
                "不含塔高": survey.parapet,
                "双塔高": survey.tower,
                "中殿长与中央净宽": [survey.nave_length, survey.nave_width],
                "单侧两廊各宽": survey.aisle_width,
                "横厅": [ref.width_m, survey.cross_width],
                "唱诗席": [38, 12],
                "拱顶内高": survey.vault,
                "屋顶下高，非脊高": survey.ridge,
                "西与南北玫瑰直径": [survey.rose, survey.side_rose],
            },
            "W": "三门中央较大，四竖墩，约 20 高有 28 王像，上方镂空栏杆、玫瑰窗和方塔",
            "E": "唱诗席周围 14 道单跨飞扶壁，跨度约 15，后殿范围 6 道",
            "I": f"中殿 {survey.bays} 跨含塔下前两跨，双回廊，大拱廊、楼廊、高窗，"
            "六分肋拱。西玫瑰三圈 24 辐",
            "S": f"交叉四墩支撑八角底座，铅面尖塔顶高 {ref.height_m}",
        },
        estimates_m={
            "D": {"横厅中心距西端": 66.1, "直墙末端距西端": 100.7},
            "F": {"西玫瑰中心高": survey.rose_height, "上廊高段": [35, 44], "塔窗高段": [46, 62]},
        },
        conflicts_m="采用 P。W 西面宽 41、西玫瑰 9.60，I 北玫瑰 12.90。各段起点不同勿累加",
    )


def proportions(size: tuple[int, int, int], metric: list[float]) -> dict:
    """Compare declared whole-building axes at uniform scale, never grade a fragment."""
    w, h, d = size
    scale = h / metric[1]
    target = [round(metric[0] * scale), h, round(metric[2] * scale)]
    return dict(
        blocks_per_m=round(scale, 4),
        target_xyz=target,
        delta_xz=[w - target[0], d - target[2]],
    )


def resume(draft: Draft, prior: dict, prompt: str) -> dict:
    """Install a valid local recipe, including legacy anonymous parts, without shipping it."""
    parts = Recipe.model_validate(prior).model_dump(exclude_unset=True)["parts"]
    # Reserving unresolved names as well ensures a bad parent or attachment stays invalid.
    used = {p.get(k) for p in parts for k in ("id", "parent", "relative_to")}
    generated = 0
    number = 0
    for part in parts:
        if not part.get("id"):
            number += 1
            while f"part_{number}" in used:
                number += 1
            part["id"] = f"part_{number}"
            generated += 1
    report = draft.measure({"parts": parts})
    by_id = {p["id"]: p for p in parts}
    mentions = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]*", prompt)
    ids = list(dict.fromkeys([k for k in mentions if k in by_id] + list(by_id)))
    focus = next((k for k in mentions if k in draft.plan.components), "")
    summary = {
        k: report[k]
        for k in ("revision", "size", "blocks", "work", "components", "disconnected_cells")
    }
    summary.update(
        ids=ids,
        assigned_ids=generated,
        focus=focus,
        projection=projection(draft.plan, "front", focus) if focus else report["projection"],
        samples={},
    )
    for key in ids[:8]:
        node = draft.plan.components.get(key)
        if not node:
            continue
        p = by_id[key]
        summary["samples"][key] = {
            **{k: node[k] for k in ("shape", "parent", "copies", "first")},
            **{k: p[k] for k in ("material", "op", "relative_to") if k in p},
        }
        if len(compact(summary).encode()) > 12 * 1024:
            del summary["samples"][key]
            break
    return summary
