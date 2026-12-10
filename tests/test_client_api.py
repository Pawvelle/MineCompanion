"""Real loopback HTTP/WS transport with explicit model and game test doubles."""

import asyncio

from aiohttp import ClientSession

from companion.agent import Agent
from companion.client_api import serve_client
from companion.controller import ApplicationController
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.scheduler import TaskScheduler
from companion.schemas import Decision


async def test_auth_reply_replay_and_dedup() -> None:
    game = MockBridge()
    controller = ApplicationController(simulated=True)
    controller.agent = Agent(
        game,
        MockModel([Decision(reply="你好！", tool=None, arguments={})]),
        controller.registry,
        TaskScheduler(game),
        Memory(None),
        "Steve",
        events=controller.events,
        native_chat=False,
    )
    task = asyncio.create_task(controller.agent.run())
    try:
        async with serve_client(controller, "test-client-only", 0) as port:
            async with ClientSession(f"http://127.0.0.1:{port}") as client:
                async with client.get("/v1/snapshot") as rejected:
                    assert rejected.status == 401
                headers = {"Authorization": "Bearer test-client-only"}
                async with client.get(
                    "/v1/snapshot", headers={**headers, "Origin": "https://other.invalid"}
                ) as rejected:
                    assert rejected.status == 403
                async with client.ws_connect("/v1/events", headers=headers) as stream:
                    state = await stream.receive_json(timeout=2)
                    assert state["type"] == "state.snapshot"
                    payload = {
                        "session": state["session"],
                        "id": "greeting-0001",
                        "type": "chat.send",
                        "text": "你好",
                    }
                    async with client.post("/v1/commands", headers=headers, json=payload) as result:
                        assert result.status == 202
                    async with client.post("/v1/commands", headers=headers, json=payload) as retry:
                        assert retry.status == 200 and (await retry.json())["duplicate"]
                    async with client.post(
                        "/v1/commands", headers=headers, json={**payload, "text": "换一条"}
                    ) as conflict:
                        assert conflict.status == 409
                    events = [await stream.receive_json(timeout=3) for _ in range(3)]
                    assert [event["type"] for event in events] == [
                        "chat.received",
                        "chat.delta",
                        "chat.completed",
                    ]
                    assert events[-1]["data"]["text"] == "你好！"
                    assert not game.replies
                async with client.ws_connect(
                    "/v1/events",
                    headers=headers,
                    params={"session": state["session"], "after": events[0]["seq"]},
                ) as replay:
                    assert await replay.receive_json(timeout=2) == events[1]
                    assert await replay.receive_json(timeout=2) == events[2]
                async with client.get("/v1/chat/history", headers=headers) as history:
                    assert (await history.json())["messages"] == [events[0], events[2]]
                config = {**payload, "id": "setting-0001", "type": "config.update"}
                del config["text"]
                async with client.post(
                    "/v1/commands", headers=headers, json={**config, "config": {"api_key": "x"}}
                ) as blocked:
                    assert blocked.status == 400
                async with client.post(
                    "/v1/commands", headers=headers, json={**config, "config": {"max_steps": 20}}
                ) as accepted:
                    assert accepted.status == 200 and controller.agent.max_steps == 20
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_task_stop_retry_and_resume_keep_single_action_owner() -> None:
    game = MockBridge()
    controller = ApplicationController(simulated=True)
    scheduler = TaskScheduler(game)
    controller.agent = Agent(
        game,
        MockModel([Decision(reply="", tool="follow", arguments={"player": "Steve"})]),
        controller.registry,
        scheduler,
        Memory(None),
        "Steve",
        events=controller.events,
    )
    controller.scheduler = scheduler
    await controller.agent.handle("Steve", "跟着我", 0)
    assert scheduler.active is not None
    old_id = scheduler.active[0]
    worker = asyncio.create_task(controller.agent.run())
    try:
        async with serve_client(controller, "test-client-only", 0) as port:
            headers = {"Authorization": "Bearer test-client-only"}
            async with ClientSession(f"http://127.0.0.1:{port}", headers=headers) as client:
                stop = {
                    "session": controller.events.session,
                    "id": "stop-00000001",
                    "type": "task.stop",
                }
                async with client.post("/v1/commands", json=stop) as reply:
                    assert reply.status == 200 and (await reply.json())["confirmed"]
                assert scheduler.active is None and scheduler.stop_epoch == 1
                async with client.post("/v1/commands", json=stop) as duplicate:
                    assert (await duplicate.json())["duplicate"]
                assert scheduler.stop_epoch == 1
                async with client.get("/v1/snapshot") as reply:
                    assert (await reply.json())["task"]["status"] == "paused"
                resume = {**stop, "id": "resume-000001", "type": "task.resume"}
                async with client.post("/v1/commands", json=resume) as reply:
                    assert reply.status == 202
                async with asyncio.timeout(3):
                    while scheduler.active is None:
                        await asyncio.sleep(0.01)
                assert scheduler.active[0] != old_id
                assert scheduler.active[1] == "follow"
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
