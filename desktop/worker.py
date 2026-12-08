"""Qt-independent worker. Widget code never owns a backend event loop."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from threading import Thread
from typing import Any

from companion.controller import ApplicationController


class ControllerWorker:
    def __init__(self, controller: ApplicationController):
        self.controller = controller
        self.loop = asyncio.new_event_loop()
        self.thread = Thread(target=self._run, name="MineCompanion controller", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_forever()
        finally:
            self.loop.close()

    def submit(self, fn: Callable, *args: Any) -> Future:
        async def invoke():
            result = fn(*args)
            return await result if asyncio.iscoroutine(result) else result

        return asyncio.run_coroutine_threadsafe(invoke(), self.loop)

    def close(self) -> None:
        """Call after the stop future completes and the last snapshot was consumed."""
        self.loop.call_soon_threadsafe(self.loop.stop)
