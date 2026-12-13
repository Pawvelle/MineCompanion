"""Read-only public facts and pinned photo thumbnails. Never follow content-supplied links."""

import hashlib
import json
import math
import re
import time
from functools import lru_cache
from urllib.parse import urlencode

import httpx

from .landmarks import CATALOGUE, Reference

_API = "https://www.wikidata.org/w/api.php?"
_MEDIA = "https://upload.wikimedia.org/wikipedia/commons/thumb/"
_AGENT = "MineCompanionArchitect/0.1 (https://github.com/Pawvelle/MineCompanion)"
# Pins cover the specific 500 px JPEGs. Upstream replacement requires a manual review.
_PINS = {
    "巴黎圣母院": ("c/c6/", "dfa0299d397bbe08c375bd2fdf3fac02d30d3f90edba5f4f5ce880f32ccbf6aa"),
    "悉尼歌剧院": ("a/a6/", "20a9b32ed68940c0e5751c3b48054a85018425e97f738b7d3dc59f20b215888d"),
    "卡夫拉金字塔": ("f/f6/", "f2f9f58642529074e40b9076eb0e9a9ad5aae61e9cab75af412a3a1ad4fa974c"),
    "伊丽莎白塔": ("6/63/", "3a58443ac5a839581edd33a4bb12541d64e6283bb4bc48ad8ed2a6953c2adfdc"),
    "古罗马斗兽场": ("b/b8/", "ad34aa1d9f938de0157ca2c3abdead7e1b8285f179f2fb1bbb3239949157863c"),
    "泰姬陵": ("e/eb/", "da20f1e98d6904014f0ce554b675b66973d91bbf49129ec3155e4e4a07b0ab50"),
    "埃菲尔铁塔": ("6/6a/", "3b258d90c0e17e684660582a7f1d9c53ac3ef69edc7206c3cddcb1a1f9b8e075"),
    "胡夫金字塔": ("f/fa/", "5ca3c32de872bdcd46f284a14ff3714ba99bd55b4c836a48a0f9c87d2d3f92c1"),
    "天坛祈年殿": ("c/c7/", "66e1382332d923e878d58320c62c8db59e91c980d2e3149999a6e0ac7a212cf4"),
    "比萨斜塔": ("7/71/", "47f6a38d90cb955efe6b7d08e4e4ae3205d7e34f04e7f02ec23e9a832a7698ad"),
}


def _read(url: str, media_type: str, limit: int) -> bytes:
    """Request only project-controlled origins. Refuse compression before decompression."""
    if not url.startswith((_API, _MEDIA)):
        raise ValueError("未授权的资料地址。")
    headers = {"User-Agent": _AGENT, "Accept-Encoding": "identity", "Accept": media_type}
    end = time.monotonic() + 8
    try:
        with httpx.stream(
            "GET", url, headers=headers, follow_redirects=False, trust_env=False, timeout=5
        ) as response:
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity").lower() != "identity"
                or response.headers.get("content-type", "").partition(";")[0].strip() != media_type
            ):
                raise ValueError("公开资料暂不可用或格式不受支持。")
            data = bytearray()
            for chunk in response.iter_raw():
                if time.monotonic() > end or len(data) + len(chunk) > limit:
                    raise ValueError("公开资料超出时间或大小限制。")
                data.extend(chunk)
            return bytes(data)
    except httpx.HTTPError:
        raise ValueError("无法连接公开资料服务。") from None


@lru_cache(maxsize=len(_PINS))
def _thumbnail(name: str) -> bytes:
    # File names and digests always come from our immutable catalogue, never an archive.
    path, digest = _PINS[name]
    title = next(r.photo for r in CATALOGUE if r.name == name).split("File:")[1]
    data = _read(f"{_MEDIA}{path}{title}/500px-{title}", "image/jpeg", 300_000)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("参考图片校验失败，已拒绝显示。")
    return data


def fetch_photo(ref: Reference) -> bytes:
    """Load a verified Commons thumbnail for display with ref.credit and ref.photo."""
    if ref.name not in _PINS or not any(
        (r.name, r.photo, r.credit) == (ref.name, ref.photo, ref.credit) for r in CATALOGUE
    ):
        raise ValueError("暂无经审核的参考图片。")
    return _thumbnail(ref.name)


def _data(**params: str) -> dict:
    raw = _read(_API + urlencode(params), "application/json", 2_000_000)
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("资料响应无效。") from None
    if not isinstance(doc, dict) or "error" in doc:
        raise ValueError("公开资料服务没有返回有效记录。")
    return doc


def _dimensions(claims: dict) -> dict[str, list[float]]:
    """Keep conflicts visible, including historic measurements. No silent unit conversion."""
    result = {}
    for code, field in (
        ("P2048", "height_m"),
        ("P2049", "width_m"),
        ("P2043", "length_m"),
        ("P2386", "diameter_m"),
    ):
        numbers: set[float] = set()
        for claim in claims.get(code, []):
            if claim.get("rank") == "deprecated":
                continue
            measurement = claim["mainsnak"]
            if measurement.get("snaktype") != "value":
                continue
            payload = measurement["datavalue"]
            if payload["type"] != "quantity":
                continue
            value = payload["value"]
            if value["unit"] not in (
                "http://www.wikidata.org/entity/Q11573",
                "https://www.wikidata.org/entity/Q11573",
            ):
                continue
            amount = value["amount"]
            if not isinstance(amount, str) or len(amount) > 32:
                continue
            number = float(amount)
            if math.isfinite(number) and 0 < number <= 10000:
                numbers.add(number)
        if numbers:
            result[field] = sorted(numbers)[:16]
    return result


@lru_cache(maxsize=32)
def _search(name: str) -> str:
    language = "zh" if re.search(r"[\u3400-\u9fff]", name) else "en"
    doc = _data(action="wbsearchentities", format="json", language=language, search=name, limit="3")
    candidates = {}
    for row in doc["search"][:3]:
        qid, label = row["id"], row.get("label", "")
        if re.fullmatch(r"Q[1-9][0-9]{0,10}", qid) and isinstance(label, str):
            candidates[qid] = {
                "id": qid,
                "label": "".join(c for c in label if c.isprintable() and c not in "<>")[:80],
                "source": "https://www.wikidata.org/wiki/" + qid,
            }
    if candidates:
        data = _data(
            action="wbgetentities", ids="|".join(candidates), props="claims", format="json"
        )
        for qid, entry in candidates.items():
            entry.update(_dimensions(data["entities"][qid].get("claims", {})))
    return json.dumps({"candidates": list(candidates.values()), "license": "Wikidata CC0 1.0"})


def lookup(name: str) -> dict:
    """Resolve a public name to up to three candidates, with unverified SI measurements."""
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[\w .·'’()-]{1,80}", name)
        or not name.strip()
    ):
        raise ValueError("请输入公开建筑名称，勿输入网址、完整对话或私人信息。")
    try:
        return json.loads(_search(name.strip()))
    except (AttributeError, KeyError, IndexError, TypeError, OverflowError, RecursionError):
        raise ValueError("资料字段无效。") from None
