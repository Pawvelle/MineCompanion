"""Desktop fixture using the production controller lifecycle and in-memory game."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from .config import Settings, load_settings
from .controller import ApplicationController
from .mock import MockBridge, MockModel
from .schemas import Decision


class MockController(ApplicationController):
    def __init__(self):
        super().__init__(simulated=True)

    async def start(self, config: Settings | None = None, *, connect_timeout: float = 180) -> None:
        default = load_settings("lite", None, {"game": {"port": 25565, "owner_username": "Steve"}})
        await super().start(config or default, connect_timeout=connect_timeout)

    @asynccontextmanager
    async def _session(self, config: Settings, timeout: float) -> AsyncIterator[tuple]:
        game = MockBridge()
        game.snapshot.players = [config.game.owner_username]
        game.snapshot.inventory = [{"name": "oak_log", "count": 3}]
        game.emit("chat", player=config.game.owner_username, text="跟着我")
        model = MockModel(
            [Decision(reply="", tool="follow", arguments={"player": config.game.owner_username})]
        )
        self.update(model="ready")
        yield game, model
