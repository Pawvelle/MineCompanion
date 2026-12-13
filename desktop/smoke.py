"""Exercise a real installed client in a disposable home without account or LAN access."""

import asyncio
import json
import os
import platform
import socket
import sys
import time
from pathlib import Path

from PySide6.QtCore import qVersion
from PySide6.QtWidgets import QApplication

from companion.config import GameSettings, load_settings
from companion.controller import ApplicationController
from companion.paths import engine_path, resource_root, user_paths
from companion.processes import bridge, managed_process
from companion.providers import check_model_connection

from .app import Window
from .brand import APP_VERSION
from .discovery import check_bridge
from .prism import mod_version


async def probe(model: str | None) -> dict:
    if check_bridge():
        raise RuntimeError(check_bridge())
    cfg = load_settings("desktop", None, {})
    async with managed_process(
        str(engine_path()),
        "--version",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    ) as proc:
        output, _ = await asyncio.wait_for(proc.communicate(), 30)
        if proc.returncode or not output:
            raise RuntimeError("engine probe failed")
    # Reserve a port without listening so the test cannot connect to a real world.
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", 0))
        game = GameSettings(port=guard.getsockname()[1], auth="offline")
        async with bridge(game, cfg.model.api_key_env) as client:
            state = await client.state()
            if state.connected:
                raise RuntimeError("unexpected game connection")
    libs = resource_root() / "client-mod/build/libs"
    version = mod_version(next(libs.glob("minecompanion-client-*.jar")))
    if not next(libs.glob("fabric-api-*.jar")).is_file():
        raise RuntimeError("missing Fabric API")
    if model:
        cfg.model.model_path = str(Path(model).resolve(strict=True))
        result = await check_model_connection(cfg, timeout=180)
        if not result.ok:
            raise RuntimeError(result.message)
    return dict(
        version=APP_VERSION,
        arch=platform.machine(),
        qt=qVersion(),
        mod=version,
        bridge="disconnected",
        engine=True,
        inference=bool(model),
    )


def smoke(args: list[str]) -> int:
    if not os.getenv("MINECOMPANION_HOME") or len(args) > 1:
        return 2
    app = QApplication(sys.argv[:1])
    window = Window(ApplicationController())
    window.show()
    try:
        for index in (2, 3, 4, 0):
            window.navigation.button(index).click()
            app.processEvents()
        result = asyncio.run(probe(args[0] if args else None))
    finally:
        window.close()
        end = time.monotonic() + 12
        while time.monotonic() < end and not window.closed:
            app.processEvents()
            time.sleep(0.02)
        window.worker.thread.join(2)
        if not window.closed or window.worker.thread.is_alive():
            raise RuntimeError("desktop shutdown failed")
    output = user_paths().cache / "smoke.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result), encoding="utf-8")
    return 0
