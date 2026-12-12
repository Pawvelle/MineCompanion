import asyncio
import os
import shutil
import subprocess

import httpx
import pytest

from companion.client import GameError, HTTPGameClient
from companion.config import ROOT, GameSettings
from companion.processes import bridge
from main import wait_game


async def test_http_game_chat_sanitizes_commands_and_raises_on_error():
    from json import loads

    def handler(request):
        if request.url.path == "/chat":
            assert loads(request.content) == {"text": "助手 /say hi"}
            return httpx.Response(200, json={"sent": True})
        return httpx.Response(503)

    async with httpx.AsyncClient(
        base_url="http://mock", transport=httpx.MockTransport(handler)
    ) as http:
        game = HTTPGameClient(http)
        await game.chat("\n \t/say hi")
        with pytest.raises(GameError, match="503"):
            await game.state()


def test_node_dependency_supports_exact_26_1():
    if not shutil.which("node") or not (ROOT / "bridge/node_modules").is_dir():
        pytest.skip("Node or npm dependencies not installed")
    result = subprocess.check_output(
        [
            "node",
            "-e",
            'const m=require("mineflayer"); const d=require("minecraft-data")("26.1"); '
            'console.log(m.testedVersions.includes("26.1"),'
            "d.version.version, d.version.releaseType)",
        ],
        cwd=ROOT / "bridge",
        text=True,
    ).strip()
    assert result == "true 775 release"


@pytest.mark.skipif(not os.environ.get("MC_TEST_BRIDGE"), reason="requires installed Node 22")
async def test_real_bridge_disconnected_contract():
    async def drop_connection(reader, writer):
        writer.close()
        await writer.wait_closed()

    async with await asyncio.start_server(drop_connection, "127.0.0.1", 0) as server:
        minecraft_port = server.sockets[0].getsockname()[1]
        settings = GameSettings(port=minecraft_port, auth="offline")
        async with bridge(settings, "MINECOMPANION_API_KEY") as game:
            state = await game.state()
            assert not state.connected
            assert state.inventory == []
            capabilities = await game.request("GET", "/capabilities")
            expected_actions = {
                "follow": {"continuous": True, "cancel": True},
                "navigate_to": {"continuous": False, "cancel": True},
                "collect_block": {"continuous": False, "cancel": True},
                "craft_item": {"continuous": False, "cancel": True},
                "smelt_item": {"continuous": False, "cancel": True},
                "give_item": {"continuous": False, "cancel": True},
                "eat_food": {"continuous": False, "cancel": True},
                "explore_area": {"continuous": False, "cancel": True},
                "hunt_food": {"continuous": False, "cancel": True},
            }
            assert capabilities == expected_actions
            assert state.resources == state.entities == []
            coords = {"x": 2, "y": 64, "z": -1}
            navigation = await game.submit("5" * 32, "navigate_to", coords, 10)
            assert navigation.status == "failed" and navigation.name == "navigate_to"
            assert await game.submit("5" * 32, "navigate_to", coords, 10) == navigation
            with pytest.raises(GameError, match="400"):
                await game.submit("5" * 32, "navigate_to", {**coords, "x": True}, 10)
            for idx, (action_name, valid_args, bad_args) in enumerate(
                [
                    (
                        "collect_block",
                        {"block": "oak_log", "count": 2},
                        {"block": "oak_log", "count": 0},
                    ),
                    ("craft_item", {"item": "stick", "count": 4}, {"item": "stick", "count": 99}),
                    (
                        "smelt_item",
                        {"input": "raw_iron", "output": "iron_ingot", "count": 2},
                        {"input": "raw_iron", "count": 2},
                    ),
                    (
                        "give_item",
                        {"item": "stick", "player": "Steve", "count": 1},
                        {"item": "stick", "player": "Bad Player", "count": 1},
                    ),
                    ("eat_food", {}, {"food": "BAD"}),
                    ("explore_area", {"target": "stone", "distance": 16}, {"distance": 1}),
                ],
                start=6,
            ):
                res = await game.submit(f"{idx:02x}" * 16, action_name, valid_args, 10)
                assert res.status == "failed" and res.name == action_name
                with pytest.raises(GameError, match="400"):
                    await game.submit(f"b{idx:02x}" + "0" * 29, action_name, bad_args, 10)
            async with httpx.AsyncClient(base_url=game.http.base_url, trust_env=False) as anon:
                assert (await anon.get("/health")).status_code == 401
            action_id = "2" * 32
            started = await game.submit(action_id, "follow", {"player": "Steve"}, 10)
            assert started.status == "failed"
            assert await game.submit(action_id, "follow", {"player": "Steve"}, 10) == started
            assert await game.action(action_id) == started
            with pytest.raises(GameError, match="409"):
                await game.submit(action_id, "follow", {"player": "Alex"}, 10)
            cancelled_id = "3" * 32
            assert (await game.cancel(cancelled_id)).status == "cancelled"
            assert (
                await game.submit(
                    cancelled_id,
                    "follow",
                    {"player": "Steve"},
                    10,
                )
            ).status == "cancelled"
            with pytest.raises(GameError, match="409"):
                await game.chat("测试")
            with pytest.raises(ValueError, match="超时"):
                await wait_game(game, 0.35)
            async with asyncio.timeout(5):
                while sum(e.type == "connection" for e in await game.events(0)) < 2:
                    await asyncio.sleep(0.1)
            events = await game.events(0)
            assert len({e.session for e in events if e.type == "connection"}) >= 2
            assert [e.seq for e in events] == list(range(1, len(events) + 1))
            assert await game.events(events[-1].seq) == []


@pytest.mark.skipif(not os.environ.get("MC_TEST_BRIDGE"), reason="requires installed Node 22")
def test_node_perception_roundtrips_to_strict_state():
    from companion.schemas import State

    # Real JS perception, simulated Mineflayer world.
    snapshot = subprocess.check_output(
        [
            "node",
            "-e",
            """
        const { Vec3 } = require('vec3')
        const bot = {
          entity: {position: new Vec3(0,64,0)},
          entities: {1: {name: 'cow', position: new Vec3(2,64,0)}},
          registry: {blocksByName: {}}, findBlocks: () => []
        }
        console.log(JSON.stringify({connected:true,username:'Bot',
            ...require('./perception').observe(bot)}))
        """,
        ],
        cwd=ROOT / "bridge",
        timeout=5,
    )
    assert State.model_validate_json(snapshot).entities[0].edible_source
