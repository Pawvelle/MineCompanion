"""Authenticated loopback HTTP and WebSocket interface for companion clients."""

from __future__ import annotations

import asyncio
import hmac
import re
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from aiohttp import web

from .client import GameError

if TYPE_CHECKING:
    from .controller import ApplicationController

_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def response(data: dict[str, Any], status: int = 200) -> web.Response:
    return web.json_response(data, status=status, headers={"Cache-Control": "no-store"})


class ClientAPI:
    def __init__(self, controller: ApplicationController, token: str) -> None:
        self.controller = controller
        self.journal = controller.events
        self.authorization = f"Bearer {token}".encode("ascii")
        self.host = ""
        self.requests: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
        self.sockets: set[web.WebSocketResponse] = set()
        self.pending_stops: dict[str, asyncio.Event] = {}

    def app(self) -> web.Application:
        @web.middleware
        async def authenticate(request: web.Request, handler):
            if request.host != self.host or "Origin" in request.headers:
                return response({"error": "invalid_host_or_origin"}, 403)
            authorization = request.headers.get("Authorization", "").encode("utf-8")
            if not hmac.compare_digest(authorization, self.authorization):
                return response({"error": "unauthorized"}, 401)
            return await handler(request)

        app = web.Application(middlewares=[authenticate], client_max_size=8192)
        app.add_routes(
            [
                web.get("/v1/snapshot", self.snapshot),
                web.get("/v1/chat/history", self.history),
                web.get("/v1/config", self.config),
                web.get("/v1/events", self.stream),
                web.post("/v1/commands", self.command),
            ]
        )
        app.on_shutdown.append(self.close_sockets)
        return app

    def snapshot_data(self) -> dict[str, Any]:
        return {
            "session": self.journal.session,
            "seq": self.journal.sequence,
            **self.controller.client_snapshot(),
        }

    async def snapshot(self, request: web.Request) -> web.Response:
        return response(self.snapshot_data())

    async def history(self, request: web.Request) -> web.Response:
        return response(
            {
                "session": self.journal.session,
                "seq": self.journal.sequence,
                "messages": list(self.journal.history),
            }
        )

    async def config(self, request: web.Request) -> web.Response:
        return response(
            {"session": self.journal.session, "config": self.controller.client_config()}
        )

    async def command(self, request: web.Request) -> web.Response:
        if request.content_type != "application/json":
            return response({"error": "expected_json"}, 415)
        try:
            data = await request.json()
        except (ValueError, UnicodeError):
            return response({"error": "invalid_json"}, 400)
        if not isinstance(data, dict):
            return response({"error": "invalid_command"}, 400)
        command_id = data.get("id")
        kind = data.get("type")
        arguments = {"chat.send": "text", "config.update": "config"}
        if (
            not isinstance(command_id, str)
            or not _ID.fullmatch(command_id)
            or not isinstance(kind, str)
            or kind not in {"chat.send", "task.stop", "task.resume", "config.update"}
        ):
            return response({"error": "invalid_command"}, 400)
        keys = {"session", "id", "type"}
        if kind in arguments:
            keys.add(arguments[kind])
        if set(data) != keys:
            return response({"error": "invalid_command"}, 400)
        if data["session"] != self.journal.session:
            return response({"error": "session_changed", "session": self.journal.session}, 409)
        if previous := self.requests.get(command_id):
            payload, result = previous
            if data != payload:
                return response({"error": "id_conflict"}, 409)
            if pending := self.pending_stops.get(command_id):
                await asyncio.wait_for(pending.wait(), 8)
            return response({**result, "duplicate": True})
        agent = self.controller.agent
        if agent is None:
            return response({"error": "agent_unavailable"}, 503)

        reply: dict[str, Any] = {"id": command_id, "accepted": True}
        if kind == "chat.send":
            text = data["text"]
            if not isinstance(text, str) or not text.strip() or len(text) > 512:
                return response({"error": "invalid_text"}, 400)
            if not agent.enqueue(command_id, text.strip()):
                return response({"error": "queue_full"}, 429)
        elif kind == "task.resume":
            if agent.paused_task is None and agent.task_manager.peek_paused() is None:
                return response({"error": "nothing_to_resume"}, 409)
            if not agent.enqueue(command_id, None):
                return response({"error": "queue_full"}, 429)
        elif kind == "config.update":
            try:
                reply["config"] = self.controller.update_client_config(data["config"])
            except ValueError:
                return response({"error": "invalid_config"}, 400)

        # Reserve before the only awaited command so retries cannot advance generation twice.
        self.requests[command_id] = (data, reply)
        if kind == "task.stop":
            self.pending_stops[command_id] = asyncio.Event()
            reply["confirmed"] = False
            try:
                stopped = await asyncio.wait_for(agent.pause_task(), 7)
                reply["confirmed"] = stopped.data.get("cancel_confirmed") is True
            except (GameError, TimeoutError):
                pass
            finally:
                self.journal.publish(
                    "task.stopped", {"request_id": command_id, "confirmed": reply["confirmed"]}
                )
                self.pending_stops.pop(command_id).set()
        while len(self.requests) > 4096:
            oldest = next((key for key in self.requests if key not in self.pending_stops), None)
            if oldest is None:
                break
            self.requests.pop(oldest)
        return response(reply, 202 if kind in {"chat.send", "task.resume"} else 200)

    async def stream(self, request: web.Request) -> web.StreamResponse:
        try:
            after = int(request.query.get("after", "0"))
            if not 0 <= after < 2**63:
                raise ValueError
        except ValueError:
            return response({"error": "invalid_cursor"}, 400)
        if len(self.sockets) >= 8:
            return response({"error": "too_many_subscriptions"}, 429)
        ws = web.WebSocketResponse(timeout=2, heartbeat=15, max_msg_size=1024, compress=False)
        self.sockets.add(ws)
        sender: asyncio.Task | None = None
        try:
            await ws.prepare(request)
            session = request.query.get("session") if "after" in request.query else None
            sender = asyncio.create_task(self.send_events(ws, session, after))
            async for message in ws:
                if message.type in (web.WSMsgType.TEXT, web.WSMsgType.BINARY):
                    await ws.close(code=1008, message=b"send commands over HTTP")
                    break
        finally:
            self.sockets.discard(ws)
            if sender is not None:
                sender.cancel()
                await asyncio.gather(sender, return_exceptions=True)
        return ws

    async def send_events(self, ws: web.WebSocketResponse, session: str | None, after: int) -> None:
        try:
            while not ws.closed:
                changed = self.journal.changed
                pending = self.journal.since(session, after)
                async with asyncio.timeout(5):
                    if pending is None:
                        data = self.snapshot_data()
                        session, after = data["session"], data["seq"]
                        await ws.send_json(
                            {
                                "session": session,
                                "seq": after,
                                "type": "state.snapshot",
                                "data": data,
                            }
                        )
                    elif pending:
                        for event in pending:
                            await ws.send_json(event)
                        after = pending[-1]["seq"]
                try:
                    await asyncio.wait_for(changed.wait(), 15)
                except TimeoutError:
                    continue
        except (TimeoutError, ConnectionError):
            await ws.close(code=1011, message=b"reconnect with your last event sequence")

    async def close_sockets(self, app: web.Application) -> None:
        await asyncio.gather(*(ws.close(code=1001) for ws in tuple(self.sockets)))


@asynccontextmanager
async def serve_client(
    controller: ApplicationController, token: str, port: int
) -> AsyncIterator[int]:
    api = ClientAPI(controller, token)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", port))
        bound_port = listener.getsockname()[1]
        api.host = f"127.0.0.1:{bound_port}"
        runner = web.AppRunner(api.app(), access_log=None, shutdown_timeout=2)
        await runner.setup()
        try:
            await web.SockSite(runner, listener).start()
            yield bound_port
        finally:
            await runner.cleanup()
