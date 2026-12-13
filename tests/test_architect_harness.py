"""Domain orchestration, offline designs and an explicit mock of the Codex transport."""

import asyncio
import json
from dataclasses import replace

import pytest

from companion.architect import backends
from companion.architect.agent import Architect
from companion.architect.archive import Archive
from companion.architect.backends import CodexBackend, DeterministicBackend, Request
from companion.architect.codex import CodexError
from companion.architect.harness import Harness
from companion.architect.sdk import SDK_NOTES
from companion.architect.tasks import Task
from companion.client import GameError
from companion.mock_controller import MockController


def test_checkpoint_invalidation_and_limits(tmp_path):
    task = Task("廊架", "offline", "design", 24)
    task.begin()
    with pytest.raises(ValueError):
        task.advance("authorization")
    for name in ("planning", "modeling", "preview", "review", "archive"):
        task.done()
        task.advance(name)
    task.done()
    task.advance("modeling")
    assert task.completed == ["requirement", "planning"]
    task.begin("第二轮")
    with pytest.raises(asyncio.CancelledError):
        task.guard(1)
    for _ in range(1000):
        task.log("tool", "x" * 2000)
    task.save(tmp_path)
    restored = Task.read(tmp_path, task.id)
    assert len(restored.events) == 128 and restored.status == "interrupted"
    assert restored.feedback == ["第二轮"]
    with pytest.raises(ValueError):
        Task.read(tmp_path, "../secret")
    with pytest.raises(ValueError):
        replace(task, id="../tmp").save(tmp_path)


@pytest.fixture
def runner(tmp_path):
    return Harness(Architect(MockController(), Archive(tmp_path)))


async def test_free_design_and_offline_generation(runner):
    req = Request("design", "现代博物馆", 64, survey=False)
    result = await runner.design(DeterministicBackend(), req)
    assert not result.allowed and result.meta["recipe"]
    assert result.meta["backend"] == "offline"
    task = Task.recent(runner.root)[0]
    assert "survey" not in task.completed
    assert task.status == "preview" and not task.thread and "approval" not in task.context
    other = Harness(Architect(MockController(), Archive(runner.root)))
    assert (await other.recover(task.id)).blueprint.version == result.blueprint.version
    with pytest.raises(ValueError):
        await runner.design(DeterministicBackend(), replace(req, resume=task.id))
    with pytest.raises(ValueError):
        await runner.design(CodexBackend({}), Request("import", "/local.nbt", 24))


async def test_cancel_and_old_callback_cannot_publish(runner):
    entered = asyncio.Event()
    callbacks = []

    class Hanging:
        name = "test"

        async def design(self, design):
            callbacks.append(design.emit)
            entered.set()
            await asyncio.Event().wait()

    req = Request("design", "廊架", 16, False)
    job = asyncio.create_task(runner.design(Hanging(), req))
    await entered.wait()
    with pytest.raises(GameError):
        await runner.design(DeterministicBackend(), req)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    callbacks[0](dict(type="thread/ready", thread_id="stale"))
    task = Task.recent(runner.root)[0]
    assert not task.thread and not task.version and task.status == "cancelled"


async def test_mock_native_round_recovery_and_submission(runner, monkeypatch):
    class MockClient:
        def __init__(self, executable, workspace, *, on_event):
            self.event = on_event

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def run(self, prompt, **params):
            self.event(dict(type="thread/ready", thread_id="example"))
            self.event(dict(type="item/reasoning/summaryTextDelta", text="ignored_private"))
            call = params["call_tool"]
            state = (await call("get_task_status", {}))["result"]
            if not params["thread_id"]:
                assert (
                    await call("compile_program", dict(name="拱廊", program=SDK_NOTES["example"]))
                )["ok"]
                raise CodexError("budget", "Mock budget")
            assert params["thread_id"] == "example" and "改用玻璃" in prompt
            patch = await call(
                "patch_program", dict(old="gold_block", new="glass", revision=state["revision"])
            )
            assert patch["ok"]
            revision = patch["result"]["revision"]
            assert (await call("render_blueprint", dict(revision=revision)))["ok"]
            assert (await call("submit_blueprint", dict(revision=revision, summary="已修正")))["ok"]
            return {"thread_id": "example", "usage": {"totalTokens": 7}}

    monkeypatch.setattr(backends, "CodexClient", MockClient)
    monkeypatch.setattr(backends, "find_codex", lambda _: "mock")
    backend = CodexBackend(dict(model="Mock", effort="low", timeout=5, max_tools=10))
    req = Request("design", "设计拱廊", 15, survey=False)
    with pytest.raises(CodexError):
        await runner.design(backend, req)
    task = Task.recent(runner.root)[0]
    assert task.status == "failed" and task.error == "budget" and not task.version
    draft = await runner.recover(task.id)
    assert draft.meta["draft"] and not draft.allowed
    result = await runner.design(
        backend, replace(req, prior=draft, resume=task.id, text="改用玻璃")
    )
    assert result.blueprint.materials["glass"] == 1
    assert result.meta["generation"] == 2 and result.previous.version == draft.blueprint.version
    assert not result.allowed and "draft" not in result.meta
    saved = (task.directory(runner.root) / "state.json").read_text()
    assert (
        "ignored_private" not in saved and json.loads(saved)["version"] == result.blueprint.version
    )
    with pytest.raises(ValueError):
        await runner.design(backend, replace(req, prior=draft, resume=task.id, text="过期"))
