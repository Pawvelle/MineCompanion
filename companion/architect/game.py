"""A private GameClient transport for the integrated Fabric server. No chat or commands."""

import json
import os
import re
import time
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from itertools import batched, islice
from stat import S_ISREG
from uuid import UUID

import httpx

from ..client import GameError, HTTPGameClient
from ..paths import user_paths
from ..schemas import Action, State
from ..world import Cell
from .blueprint import DATA_VERSION


@dataclass(frozen=True)
class Reading:
    state: str
    protected: bool
    entity: bool
    block_light: int
    sky_light: int


@dataclass(frozen=True)
class World:
    world: str
    save: str
    dimension: str
    player: Cell
    floor: int
    ceiling: int
    writable: bool
    materials: frozenset[str]
    resumed: frozenset[str] = frozenset()
    terrain: int = 1

    @property
    def identity(self) -> tuple[str, str, str]:
        return self.world, self.save, self.dimension


class FabricGame(HTTPGameClient):
    def __init__(self, http: httpx.AsyncClient, world: str):
        super().__init__(http)
        self.world = world
        self.dimension = ""
        self.inflight: set[str] = set()
        self.terrain_epoch = 0
        self.materials: frozenset[str] = frozenset()

    async def call(self, kind: str, **params) -> dict:
        payload = {"world": self.world, **params}
        if kind != "info":
            payload["dimension"] = self.dimension
        try:
            response = await self.http.post("/" + kind, json=payload)
            if response.status_code != 200:
                code = response.json().get("error", "")
                if not re.fullmatch("[a-z_]{1,60}", code):
                    code = "invalid_response"
                raise GameError(f"Fabric 拒绝请求 ({code})")
            return response.json()
        except (httpx.HTTPError, ValueError, AttributeError, TypeError):
            raise GameError("无法确认 Fabric 响应，请恢复连接后重新预检") from None

    async def info(self) -> World:
        data = await self.call("info")
        if (
            data["world"] != self.world
            or data["data_version"] != DATA_VERSION
            or self.dimension
            and self.dimension != data["dimension"]
        ):
            raise GameError("游戏身份、版本或维度发生变化")
        self.dimension = data["dimension"]
        self.materials = frozenset(data["materials"])
        return World(
            self.world,
            data["saveKey"],
            self.dimension,
            tuple(data["player"]),
            data["min_y"],
            data["max_y"],
            data["can_write"] is True,
            self.materials,
            frozenset(data.get("resumed_plans", [])),
            data.get("terrain", 1),
        )

    async def state(self) -> State:
        w = await self.info()
        return State(
            connected=True,
            username="local",
            dimension=w.dimension,
            position=dict(zip("xyz", w.player, strict=True)),
            game_session=w.world,
            version="26.1",
        )

    async def read(self, positions: Iterable[Cell]) -> dict[Cell, Reading]:
        result = {}
        for batch in batched(dict.fromkeys(positions), 1024):
            data = await self.call("read", positions=batch)
            cells = {}
            for x, y, z, block, guard, entity, light, sky in data["blocks"]:
                if (
                    type(guard) is not bool
                    or type(entity) is not bool
                    or not isinstance(block, str)
                    or any(type(n) is not int or not 0 <= n <= 15 for n in (light, sky))
                ):
                    raise GameError("不完整的现场状态")
                cells[x, y, z] = Reading(block, guard, entity, light, sky)
            if cells.keys() != set(batch) or len(data["blocks"]) != len(batch):
                raise GameError("区块未知、未加载或读数不完整")
            result.update(cells)
        return result

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        if name != "architect_batch":
            raise GameError("建筑会话禁止其他动作")
        self.terrain_epoch += 1
        self.inflight.add(action_id)
        try:
            result = await self.call("apply", **arguments)
            if result.get("changed") != len(arguments["changes"]):
                raise GameError("未确认完整批次")
            return Action(id=action_id, name=name, status="succeeded", data=result)
        finally:
            self.inflight.discard(action_id)

    async def cancel(self, action_id: str) -> Action:
        if action_id in self.inflight:
            raise GameError("等待当前批次确认")
        return Action(id=action_id, name="architect_batch", status="cancelled")


def discover() -> dict:
    candidates = []
    for path in islice(user_paths().shared.glob("architect-*.json"), 64):
        try:
            stat = path.lstat()
            if (
                not S_ISREG(stat.st_mode)
                or stat.st_size > 4096
                or abs(time.time() - stat.st_mtime) > 8
            ):
                continue
            if os.name == "posix" and (stat.st_uid != os.getuid() or stat.st_mode & 0o077):
                continue
            data = json.loads(path.read_bytes())
            if (
                path.name == f"architect-{data['pid']}.json"
                and data["host"] == "127.0.0.1"
                and data["minecraft"] == "26.1"
                and str(UUID(data["world"])) == data["world"]
                and type(data["pid"]) is int
                and data["pid"] > 0
                and type(data["port"]) is int
                and 1 <= data["port"] <= 65535
                and re.fullmatch("[a-f0-9]{64}", data["token"])
            ):
                candidates.append(data)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    if len(candidates) != 1:
        raise GameError("请只打开一个带 Architect Mod 的 26.1 单人世界，保持游戏运行")
    return candidates[0]


@asynccontextmanager
async def connect() -> AsyncIterator[FabricGame]:
    cred = discover()
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{cred['port']}",
        headers={"Authorization": "Bearer " + cred["token"]},
        trust_env=False,
        follow_redirects=False,
        timeout=8,
    ) as http:
        game = FabricGame(http, cred["world"])
        if (await game.info()).save != cred["saveKey"]:
            raise GameError("存档身份不一致")
        yield game
