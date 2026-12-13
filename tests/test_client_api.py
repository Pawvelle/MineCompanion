"""Real loopback HTTP/WS transport with explicit model and game test doubles."""

import asyncio

from aiohttp import ClientSession

from companion.agent import Agent, InputTurn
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
    initial = controller.client_snapshot()["task"]
    assert initial["goal"] == "跟着我" and initial["skill"] == "follow"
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
                    paused = (await reply.json())["task"]
                    assert paused["status"] == "paused"
                    assert paused["id"] == initial["id"]
                resume = {**stop, "id": "resume-000001", "type": "task.resume"}
                async with client.post("/v1/commands", json=resume) as reply:
                    assert reply.status == 202
                async with asyncio.timeout(3):
                    while scheduler.active is None:
                        await asyncio.sleep(0.01)
                assert scheduler.active[0] != old_id
                assert scheduler.active[1] == "follow"
                assert controller.client_snapshot()["task"]["id"] == initial["id"]
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


async def test_follow_failure_notice_is_a_new_api_message_without_vanilla_or_diagnostics():
    game = MockBridge()
    controller = ApplicationController(simulated=True)
    scheduler = TaskScheduler(game)
    model = MockModel([Decision(reply="", tool="follow", arguments={"player": "Steve"})])
    agent = Agent(
        game,
        model,
        controller.registry,
        scheduler,
        Memory(None),
        "Steve",
        events=controller.events,
        native_chat=False,
    )
    try:
        await agent.handle("Steve", "跟着我", 0, turn=InputTurn("test-turn", "client"))
        action_id = scheduler.active[0]
        game.actions[action_id].reason = "INTERNAL_MOVEMENT_ERROR"
        game.finish(action_id, "failed", {"code": "player_lost"})
        await asyncio.wait_for(scheduler.monitor, 2)
        replies = [e["data"] for e in controller.events.history if e["type"] == "chat.completed"]
        assert len(replies) == 2
        assert replies[0]["id"] == "test-turn" and replies[1]["id"] != "test-turn"
        assert "看不到你" in replies[1]["text"]
        assert "INTERNAL" not in replies[1]["text"]
        assert not game.replies
    finally:
        await scheduler.close()


async def test_waiting_snapshot_and_stop_gate_automatic_tool_handoff():
    game = MockBridge()
    controller = ApplicationController(simulated=True)
    scheduler = TaskScheduler(game)
    model = MockModel([Decision(reply="", tool="collect_block", arguments={"block": "iron_ore"})])
    agent = Agent(
        game,
        model,
        controller.registry,
        scheduler,
        Memory(None),
        "Steve",
        events=controller.events,
        native_chat=False,
    )
    controller.agent = agent
    controller.scheduler = scheduler
    try:
        await agent.handle("Steve", "帮我挖一块铁矿", 0, turn=InputTurn("mine-turn", "client"))
        snapshot = controller.client_snapshot()["task"]
        assert snapshot["status"] == "waiting_for_player" and snapshot["help"]["kind"] == "tool"
        tasks = [e for e in controller.events.events if e["type"].startswith("task.")]
        assert [e["type"] for e in tasks] == ["task.started", "task.help_requested", "task.paused"]
        assert all(event["data"]["id"] == snapshot["id"] for event in tasks)
        assert "石镐" in tasks[1]["data"]["text"]

        await agent.pause_task()
        game.snapshot.inventory = [{"name": "stone_pickaxe", "count": 1, "durability_remaining": 9}]
        game.snapshot.inventory_slots = [{"slot": 36, **game.snapshot.inventory[0]}]
        controller.update(game=await game.state())
        await agent._background_tick()
        current = controller.client_snapshot()
        assert current["task"]["status"] == "paused"
        assert current["inventory_slots"] == game.snapshot.inventory_slots
        assert current["task"]["id"] == snapshot["id"]
        assert not game.actions and not game.replies
    finally:
        await scheduler.close()


async def test_missing_cursor_snapshots_and_simultaneous_stop_retries_wait_for_confirmation():
    class DelayedCancel(MockBridge):
        def __init__(self):
            super().__init__()
            self.entered = asyncio.Event()
            self.release = asyncio.Event()

        async def cancel(self, action_id):
            self.entered.set()
            await asyncio.wait_for(self.release.wait(), 5)
            return await super().cancel(action_id)

    game = DelayedCancel()
    controller = ApplicationController(simulated=True)
    scheduler = TaskScheduler(game)
    controller.scheduler = scheduler
    agent = Agent(
        game,
        MockModel([Decision(reply="", tool="follow", arguments={"player": "Steve"})]),
        controller.registry,
        scheduler,
        Memory(None),
        "Steve",
        events=controller.events,
    )
    controller.agent = agent
    await agent.handle("Steve", "跟着我", 0)
    session = controller.events.session
    try:
        async with serve_client(controller, "test-client-only", 0) as port:
            headers = {"Authorization": "Bearer test-client-only"}
            async with ClientSession(f"http://127.0.0.1:{port}", headers=headers) as client:
                async with client.ws_connect("/v1/events", params={"session": session}) as ws:
                    event = await ws.receive_json(timeout=2)
                    assert event["type"] == "state.snapshot"
                    assert event["data"]["task"]["skill"] == "follow"

                async def stop():
                    body = {"id": "stop-race", "type": "task.stop", "session": session}
                    async with client.post("/v1/commands", json=body) as response:
                        assert response.status == 200
                        return await response.json()

                first = asyncio.create_task(stop())
                await asyncio.wait_for(game.entered.wait(), 1)
                duplicate = asyncio.create_task(stop())
                try:
                    done, _ = await asyncio.wait({first, duplicate}, timeout=0.1)
                    assert not done
                finally:
                    game.release.set()
                answer, replay = await asyncio.gather(first, duplicate)
                assert answer == {"id": "stop-race", "accepted": True, "confirmed": True}
                assert replay == {**answer, "duplicate": True}
                assert scheduler.stop_epoch == 1
                assert sum(e["type"] == "task.stopped" for e in controller.events.events) == 1
    finally:
        game.release.set()
        await scheduler.close()
