"""Game interface and its authenticated loopback HTTP implementation."""

from typing import Any, Protocol

import httpx

from .schemas import Action, Event, State


class GameError(RuntimeError):
    pass


class GameClient(Protocol):
    async def state(self) -> State: ...
    async def events(self, after: int) -> list[Event]: ...
    async def chat(self, text: str) -> None: ...
    async def submit(
        self,
        action_id: str,
        name: str,
        arguments: dict,
        timeout: float,
    ) -> Action: ...
    async def action(self, action_id: str) -> Action: ...
    async def cancel(self, action_id: str) -> Action: ...


class HTTPGameClient:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self.http.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            raise GameError(f"游戏接口返回 HTTP {exc.response.status_code}") from exc
        except (httpx.RequestError, ValueError) as exc:
            raise GameError("游戏 Bridge 暂时不可用") from exc

    async def state(self) -> State:
        return State.model_validate(await self.request("GET", "/state"))

    async def events(self, after: int) -> list[Event]:
        data = await self.request("GET", "/events", params={"after": after})
        return [Event.model_validate(event) for event in data["events"]]

    async def chat(self, text: str) -> None:
        # Separate reply lines before sending. Never relay a model-generated slash command.
        sanitized = " ".join(text.split()).strip()
        if sanitized:
            if sanitized.startswith("/"):
                sanitized = "助手 " + sanitized
            await self.request("POST", "/chat", json={"text": sanitized[:240]})

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        return Action.model_validate(
            await self.request(
                "POST",
                "/actions",
                json={
                    "id": action_id,
                    "name": name,
                    "arguments": arguments,
                    "timeout": timeout,
                },
            )
        )

    async def action(self, action_id: str) -> Action:
        return Action.model_validate(await self.request("GET", f"/actions/{action_id}"))

    async def cancel(self, action_id: str) -> Action:
        return Action.model_validate(await self.request("POST", f"/actions/{action_id}/cancel"))
