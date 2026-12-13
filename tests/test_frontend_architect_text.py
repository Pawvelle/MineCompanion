"""Display-only translations from local data and deterministic events. No game or model."""

import re

import pytest

from companion.architect.atelier import Elevation, Layout
from companion.architect.blueprint import Blueprint
from companion.architect.comparison import compare
from companion.architect.game import World
from companion.architect.harness import _OPERATIONS
from companion.architect.inspection import REVIEW
from companion.architect.landmarks import CATALOGUE, identify
from companion.architect.site import Survey
from companion.architect.tasks import STAGES
from companion.architect.terrain import Search
from desktop.architect_text import canonical_landmark, error_summary, landmark, message
from desktop.i18n import is_english, set_language

HAN = re.compile(r"[\u3400-\u9fff]")


@pytest.fixture(autouse=True)
def language_scope():
    previous = "en" if is_english() else "zh"
    set_language("en")
    try:
        yield
    finally:
        set_language(previous)


def test_catalogue_round_trip_and_user_text():
    for reference in CATALOGUE:
        title = landmark(reference.name)
        assert not HAN.search(title)
        assert identify(canonical_landmark(title.upper())) == reference
        assert not HAN.search(message(reference.description))
    assert landmark("伊丽莎白塔") == "Elizabeth Tower"
    assert "Big Ben is the bell" in message(identify("Elizabeth Tower").description)
    request = "保留入口 · Eiffel Tower in the background"
    assert landmark(request) == canonical_landmark(request) == message(request) == request
    assert canonical_landmark("My pyramid 5×10") == "My pyramid 5×10"
    custom = identify(canonical_landmark("Giza pyramid 230.37×146.5×230.37"))
    assert (custom.width_m, custom.height_m, custom.depth_m) == (230.37, 146.5, 230.37)
    assert "Manual dimensions" in message(custom.description)
    set_language("zh")
    assert landmark("巴黎圣母院") == "巴黎圣母院"
    assert message("已生成蓝图，共 4,368 格") == "已生成蓝图，共 4,368 格"


def test_english_progress_does_not_imply_approval():
    for title in STAGES.values():
        assert not HAN.search(message(title))
    for title in _OPERATIONS.values():
        statuses = {message("正在" + title), message("已" + title), message(title + "未通过")}
        assert len(statuses) == 3
        assert all(not HAN.search(status) for status in statuses)
    assert (
        message("已核对 1 个候选场地，尚未授权") == "Checked 1 candidate site. Build not approved."
    )
    assert message("找到 3 个候选场地，尚未授权") == "Found 3 candidate sites. Build not approved."
    assert message("已编译草稿，共 4,368 格") == "Draft compiled · 4,368 blocks"
    assert message("尚未批准当前蓝图、世界和范围").endswith("still need approval.")
    assert message("已完成验收，请重新勘测并审批新计划") == (
        "Build already verified. Survey again and approve a new plan."
    )
    assert "stopped" in message("现场冲突 (-6, 64, 128)，已停止").lower()
    assert message("有 12 格与目标不同").endswith("12")
    assert "(-6, 64, 128)" in message("现场冲突 (-6, 64, 128)，已停止")


def test_review_and_diagnostics_preserve_measurements_and_uncertainty():
    for key, tip in REVIEW.items():
        assert not HAN.search(message(key) + message(tip))
    ref = identify("巴黎圣母院")
    for part in Layout.solve(ref, 144, Elevation.paris(ref)).tasks.values():
        assert not HAN.search(message(part["label"]))
    assert "Review needed" in message("参照探针 6/8 · 需复核 独立参考、尺寸比例")
    assert "Failed checks" in message("未通过：面连通、三组壳顶 需人工对照参考图。")
    assert "No independent source" in message("通过 8 项几何检查。 手工尺寸，缺少独立来源。")
    fixture = Blueprint("fixture", "Synthetic", {(0, 0, 0): "stone"})
    summary = compare(fixture, fixture, 3)["summary"]
    rendered = message(summary)
    assert "270°" in rendered and "Self-check only" in rendered and not HAN.search(rendered)
    assert re.findall(r"[\d.]+%", rendered) == re.findall(r"[\d.]+%", summary)
    assert message("已保存 /tmp/我的建筑.schem") == "Saved /tmp/我的建筑.schem"
    assert message("未分类错误 {reason}") == "未分类错误 {reason}"


def test_site_failures_retain_reasons_and_actions():
    world = World("synthetic", "save", "overworld", (0, 80, 0), -64, 319, True, frozenset())
    search = Search(Survey(world, {}, 128), frozenset())
    fixture = Blueprint("fixture", "Synthetic", {(0, 0, 0): "stone"}, (25, 24, 28))
    for fixed in (True, False):
        reason = message(search.explain(fixture, 4, fixed))
        assert "25 × 28" in reason and "unknown 66,049" in reason
        assert ("automatic orientation" in reason) == fixed
        assert "survey again" in reason
    for cause in ("entry", "relief", "slope", "ceiling", "hollow", "横跨无支撑区域过宽"):
        search.rejected.clear()
        search.rejected[cause] += 1
        reason = message(search.explain(fixture, 4, False) + "。已保留原高度预览。")
        assert "No suitable site" in reason
        assert "requested height" in reason and not HAN.search(reason)
    denied = "当前世界无施工权限，可先预览原建筑。请重新勘测，或关闭自动勘测后设计。"
    assert "No build permission" in message(denied) and "Survey again" in message(denied)


def test_account_and_budget_errors_never_lose_actionable_details():
    assert "0.177.4" in message("请使用 Codex CLI 0.177.x，本机验证版本为 0.177.4")
    assert "account/read" in message("Codex 超时（account/read）")
    assert "keychain" in message("无法使用系统钥匙串，请先检查默认钥匙串并解锁")
    assert "subscription-only" in message("无法确认仅使用订阅额度，请检查用量和额外付费设置")
    assert "at least 4" in message("编译、检查和交付至少需要 4 次工具，请调整上限")
    assert "HTTP 429" in message("建筑模型请求失败 (HTTP 429)")
    assert "Check your bill" in message("服务未确认本次模型用量，已暂停，请核对账单")


def test_player_errors_keep_implementation_details_in_diagnostics():
    failure = PermissionError(13, "Permission denied", "mock-private.nbt")
    assert "permissions" in message(error_summary(failure))
    assert "mock-private" not in error_summary(failure)
    assert "Target blocks changed" in message(
        error_summary(ValueError("Fabric 拒绝请求 (block_changed)"))
    )
    assert "JSON" not in message(error_summary(ValueError("服务返回了无效 JSON")))
    assert "account/read" not in message(error_summary(ValueError("Codex 超时（account/read）")))
