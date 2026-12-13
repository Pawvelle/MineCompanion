"""Mock HTTP only. These scenarios exercise transport plumbing, not real model quality."""

import json

import httpx
import pytest

from companion.architect import model
from companion.architect.design import compile_assembly
from companion.architect.model import DesignError, ModelConfig, generate


def initial_draft() -> dict:
    return {
        "parts": [
            {
                "id": "bay",
                "shape": "group",
                "at": [0, 0, 0],
                "size": [15, 22, 2],
                "offset": [17, 0, 0],
                "repeat": 3,
            },
            {
                "id": "window",
                "parent": "bay",
                "shape": "tracery",
                "material": "smooth_quartz",
                "at": [0, 6, 0],
                "size": [15, 15, 1],
                "spokes": 8,
            },
            {
                "id": "back",
                "parent": "bay",
                "relative_to": "window",
                "socket": "back",
                "at": [0, 0, 0],
                "size": [15, 15, 1],
                "shape": "box",
                "material": "glass",
            },
        ],
        "focus": "window",
        "view": "front",
        "max_size": [46, 23, 3],
    }


def mock_output(protocol: str, index: int, data: dict, *, call: bool) -> httpx.Response:
    content = json.dumps(data)
    token = f"step_{index}"
    if protocol == "responses":
        out = (
            dict(type="function_call", call_id=token, name="measure", arguments=content)
            if call
            else dict(type="message", content=[dict(type="output_text", text=content)])
        )
        return httpx.Response(
            200,
            json=dict(
                output=[out], status="completed", usage=dict(input_tokens=92, output_tokens=53)
            ),
        )
    message = (
        dict(
            role="assistant",
            content=None,
            tool_calls=[
                dict(id=token, type="function", function=dict(name="measure", arguments=content))
            ],
        )
        if call
        else dict(role="assistant", content=content)
    )
    return httpx.Response(
        200,
        json=dict(
            choices=[dict(message=message, finish_reason="tool_calls" if call else "stop")],
            usage=dict(prompt_tokens=92, completion_tokens=53),
        ),
    )


@pytest.fixture(autouse=True)
def mock_pacing(monkeypatch):
    async def no_wait():
        return None

    monkeypatch.setattr(model, "_pace", no_wait)


@pytest.mark.parametrize("protocol", ["responses", "chat"])
async def test_draft_feedback_revision_and_token_selection(protocol):
    steps = []

    def handle(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "deepseek-flash"}]})
        assert request.url.host == "api.deepseek.com"
        body = json.loads(request.content)
        tools = [t if protocol == "responses" else t["function"] for t in body["tools"]]
        fields = next(t for t in tools if t["name"] == "measure")["parameters"]["properties"]
        assert {"parts", "revision", "patch", "view", "focus"} <= fields.keys()
        assert "group" in fields["parts"]["items"]["properties"]["shape"]["enum"]
        step = len(steps)
        steps.append(step)
        if not step:
            return mock_output(protocol, step, initial_draft(), call=True)
        row = body["input"][-1] if protocol == "responses" else body["messages"][-1]
        result = json.loads(row["output"] if protocol == "responses" else row["content"])
        assert result["nodes"]["window"]["copies"] == 3
        assert result["projection"]["stride"] == 1
        assert len(result["projection"]["rows"]) == 15
        if step == 1:
            assert result["violations"] == ["max_size"]
            assert result["size"] == [49, 21, 2]
            assert "#" in "".join(result["projection"]["rows"])
            assert "G" not in "".join(result["projection"]["rows"])
            patch = dict(
                revision=result["revision"],
                patch=[dict(id="bay", offset=[15, 0, 0]), dict(id="window", spokes=12)],
                view="side",
                focus="window",
            )
            return mock_output(protocol, step, patch, call=True)
        assert result["violations"] == [] and result["changed"] == 396
        assert result["size"] == [45, 21, 2] and result["projection"]["view"] == "side"
        return mock_output(protocol, step, {"revision": result["revision"]}, call=False)

    spec, stats = await generate(
        ModelConfig(protocol=protocol, budget_usd=0.05),
        "mock-architect-token",
        "三个圆窗，调整窗花和跨度",
        transport=httpx.MockTransport(handle),
    )
    assert steps == [0, 1, 2]
    assert stats["calls"] == 3 and stats["tool_calls"] == 2
    assert stats["total_tokens"] == 435 and len(stats["measurements"]) == 2
    assert stats["measurements"][0]["revision"] != stats["measurements"][1]["revision"]
    assert all(
        k not in str(stats) for k in ("mock-architect-token", "window", "projection", "需求")
    )
    assert spec["parts"][1]["spokes"] == 12 and set(spec) == {"parts"}
    plan = compile_assembly("Mock 生成", spec)
    assert plan.blueprint.size == (45, 21, 2)
    assert plan.components["back"]["bounds"] == ((0, 6, 1), (44, 20, 1))


@pytest.mark.parametrize("protocol", ["chat", "responses"])
async def test_invalid_edit_is_recoverable_but_draft_is_scoped_to_one_request(protocol):
    revision = None
    count = 0

    def handle(request):
        nonlocal revision, count
        if request.method == "GET":
            return httpx.Response(200, json=dict(data=[dict(id="deepseek-flash")]))
        body = json.loads(request.content)
        count += 1
        if count == 1:
            return mock_output(protocol, 1, initial_draft(), call=True)
        if count == 4:
            return mock_output(protocol, 4, dict(revision=revision), call=False)
        row = body["input"][-1] if protocol == "responses" else body["messages"][-1]
        report = json.loads(row["output"] if protocol == "responses" else row["content"])
        if count == 2:
            revision = report["revision"]
            return mock_output(
                protocol,
                2,
                dict(revision=revision, patch=[dict(id="window", exec="mock-injected-data")]),
                call=True,
            )
        assert "error" in report and "mock-injected-data" not in str(report)
        assert report["revision"] == revision
        return mock_output(protocol, 3, dict(revision=revision), call=False)

    config = ModelConfig(protocol=protocol, budget_usd=0.05)
    transport = httpx.MockTransport(handle)
    recipe, usage = await generate(config, "mock-token", "窗花", transport=transport)
    assert recipe["parts"] == initial_draft()["parts"] and usage["tool_calls"] == 2
    with pytest.raises(DesignError) as rejected:
        await generate(config, "mock-token", "窗花", transport=transport)
    assert count == 4 and rejected.value.stats["measurements"] == []


@pytest.mark.parametrize("protocol", ["chat", "responses"])
async def test_verified_evidence_and_draft_resume_are_user_role_data(protocol):
    from copy import deepcopy
    from dataclasses import replace

    from companion.architect.landmarks import identify

    seen = []
    prior = {"parts": initial_draft()["parts"]}
    initial = deepcopy(prior)
    ref = replace(identify("巴黎圣母院"), description="private-edited-description")
    first_revision = ""

    def handle(request):
        nonlocal first_revision
        if request.method == "GET":
            return httpx.Response(200, json=dict(data=[dict(id="deepseek-flash")]))
        body = json.loads(request.content)
        history = body["input"] if protocol == "responses" else body["messages"]
        user = next(msg for msg in history if msg["role"] == "user")
        ctx = json.loads(user["content"][1]["text"])
        assert "private-edited-description" not in str(body)
        assert "mock-key" not in str(body)
        assert ctx["reference"]["size_m"] == [48, 96, 127]
        assert ctx["reference"]["records"]["P"]["西与南北玫瑰直径"] == [9.7, 13.1]
        assert ctx["reference"]["estimates_m"]["D"]["横厅中心距西端"] == 66.1
        assert "2019" in ctx["reference"]["scope"] and "41" in ctx["reference"]["conflicts_m"]
        assert ctx["reference"]["sources"]["P"] == ref.sources[0]
        instructions = body["instructions"] if protocol == "responses" else history[0]["content"]
        assert "CONTINUATION" in instructions and "复刻依据" in instructions
        assert "window" not in instructions and ref.sources[0] not in instructions
        tools = [t if protocol == "responses" else t["function"] for t in body["tools"]]
        measure = next(t for t in tools if t["name"] == "measure")
        assert measure["parameters"]["required"] == ["revision"]
        if protocol == "responses":
            assert body["text"]["format"]["schema"]["required"] == ["revision"]
        preview = ctx["prior"]
        assert "parts" not in preview and "spokes" not in str(preview)
        assert preview["ids"] == ["window", "bay", "back"] and preview["focus"] == "window"
        assert preview["projection"]["crop"] == [[0, 6, 0], [14, 20, 0]]
        assert preview["samples"]["window"]["copies"] == 3
        assert preview["whole_if_full"]["target_xyz"] == [10, 21, 28]
        step = len(seen)
        seen.append(step)
        if step == 0:
            first_revision = preview["revision"]
            return mock_output(
                protocol, step, dict(revision=first_revision, focus="window"), call=True
            )
        last = history[-1]
        result = json.loads(last["output"] if protocol == "responses" else last["content"])
        if step == 1:
            assert result["declaration"] == prior["parts"][1]
            assert result["whole_if_full"]["delta_xz"] == [39, -26]
            return mock_output(
                protocol,
                step,
                dict(revision=first_revision, patch=[dict(id="window", spokes=12)]),
                call=True,
            )
        assert result["changed"] > 0 and result["revision"] != first_revision
        return mock_output(protocol, step, dict(revision=result["revision"]), call=False)

    recipe, stats = await generate(
        ModelConfig(protocol=protocol, budget_usd=0.05),
        "mock-key",
        "只调整 window 的辐条",
        prior=prior,
        reference=ref,
        transport=httpx.MockTransport(handle),
    )
    assert prior == initial
    expected = deepcopy(initial)
    expected["parts"][1]["spokes"] = 12
    assert recipe == expected
    assert stats["prior_revision"] == first_revision and len(stats["reference_sha256"]) == 64
    assert stats["tool_calls"] == 2 and stats["calls"] == 3
    assert "window" not in str(stats) and ref.sources[0] not in str(stats)
    assert 0 < stats["context_bytes"] < 5000


@pytest.mark.parametrize("protocol", ["chat", "responses"])
async def test_continuation_refuses_unversioned_replacement(protocol):
    prior = {"parts": initial_draft()["parts"]}
    count = 0

    def handle(request):
        nonlocal count
        if request.method == "GET":
            return httpx.Response(200, json=dict(data=[dict(id="deepseek-flash")]))
        count += 1
        if count == 1:
            return mock_output(protocol, 1, prior, call=True)
        body = json.loads(request.content)
        history = body["input"] if protocol == "responses" else body["messages"]
        result = json.loads(
            history[-1]["output"] if protocol == "responses" else history[-1]["content"]
        )
        assert "error" in result and result["revision"]
        return mock_output(protocol, 2, prior, call=False)

    with pytest.raises(DesignError, match="草稿版本") as exc:
        await generate(
            ModelConfig(protocol=protocol, budget_usd=0.05),
            "mock-key",
            "微调",
            prior=prior,
            transport=httpx.MockTransport(handle),
        )
    assert count == 2 and len(exc.value.stats["measurements"]) == 1


async def test_invalid_context_rejected_before_catalog_or_inference():
    from dataclasses import replace

    from companion.architect.landmarks import identify

    ref = identify("巴黎圣母院")
    prior = {"parts": initial_draft()["parts"]}

    def handle(request):
        pytest.fail("invalid context must never leave this process")

    for kwargs in (
        {"reference": replace(ref, width_m=float("nan"))},
        {"reference": replace(ref, sources=("file:///private.txt",))},
        {"prior": {"parts": []}},
        {"prior": {"parts": [dict(prior["parts"][0], exec="invalid")]}},
        {"prior": prior | {"max_size": [512] * 3}},
        {"prior": {"parts": [dict(prior["parts"][2], id="", parent="", relative_to="part_1")]}},
    ):
        with pytest.raises(DesignError, match="未发送") as exc:
            await generate(
                ModelConfig(budget_usd=0.05),
                "mock-key",
                "微调",
                transport=httpx.MockTransport(handle),
                **kwargs,
            )
        assert exc.value.stats["calls"] == 0 and exc.value.stats["tool_calls"] == 0


async def test_reference_and_prior_count_towards_authorized_budget():
    from companion.architect.design import brief
    from companion.architect.landmarks import identify

    seen = []

    def handle(request):
        seen.append(request.method)
        assert request.method == "GET"
        return httpx.Response(200, json=dict(data=[dict(id="deepseek-flash")]))

    with pytest.raises(DesignError, match="预算") as exc:
        await generate(
            ModelConfig(budget_usd=0.0001),
            "mock-key",
            "局部",
            prior=brief("哥特教堂"),
            reference=identify("巴黎圣母院"),
            transport=httpx.MockTransport(handle),
        )
    assert seen == ["GET"] and exc.value.stats["calls"] == 0
    assert exc.value.stats["context_bytes"] > 0


async def test_reference_only_allows_fresh_design_without_changing_next_request():
    from companion.architect.landmarks import identify

    seen = []

    def handle(request):
        if request.method == "GET":
            return httpx.Response(200, json=dict(data=[dict(id="deepseek-flash")]))
        body = json.loads(request.content)
        items = body["input"][0]["content"]
        if not seen:
            assert json.loads(items[1]["text"])["reference"]["name"] == "伊丽莎白塔"
        else:
            assert len(items) == 1 and "伊丽莎白塔" not in str(body)
        assert "parts" in body["text"]["format"]["schema"]["properties"]
        assert all("required" not in t["parameters"] for t in body["tools"])
        seen.append(1)
        return mock_output("responses", 1, {"parts": initial_draft()["parts"]}, call=False)

    for ref in (identify("伊丽莎白塔"), None):
        recipe, usage = await generate(
            ModelConfig(budget_usd=0.05),
            "mock-key",
            "测试",
            reference=ref,
            transport=httpx.MockTransport(handle),
        )
        assert recipe["parts"] == initial_draft()["parts"]
        assert ("reference_sha256" in usage) == (ref is not None)
        assert "prior_revision" not in usage
    assert len(seen) == 2
