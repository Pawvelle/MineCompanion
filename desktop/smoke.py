"""Check an installed client in a disposable app directory.

The default probe stays offline. Explicit Architect stages also query official Codex
status and may read a local test world. Neither stage starts inference or construction.
"""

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
from companion.paths import engine_path, frozen, resource_root, user_paths
from companion.processes import bridge, managed_process
from companion.providers import LOCAL_PROBE_TIMEOUT, check_model_connection
from companion.version import TAG, VERSION

from .app import Window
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
            from companion.mcdata import load_game_data

            if load_game_data("26.1").version != "26.1":
                raise RuntimeError("Missing game datasets")
            state = await client.state()
            if state.connected:
                raise RuntimeError("unexpected game connection")
    libs = resource_root() / "client-mod/build/libs"
    version = mod_version(next(libs.glob("minecompanion-client-*.jar")))
    if not next(libs.glob("fabric-api-*.jar")).is_file():
        raise RuntimeError("missing Fabric API")
    if model:
        cfg.model.model_path = str(Path(model).resolve(strict=True))
        result = await check_model_connection(cfg, timeout=LOCAL_PROBE_TIMEOUT)
        if not result.ok:
            raise RuntimeError(result.message)
    return dict(
        version=VERSION,
        tag=TAG,
        build=json.loads((resource_root() / "build-info.json").read_bytes()) if frozen() else None,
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
        # Preserve the actual startup path for the bilingual installed-app check.
        # Clicking a navigation button immediately would skip the opening.
        if args == ["--ui-language"]:
            from .acceptance import measure_opening

            opening = measure_opening(window)
        for index in (2, 3, 4, 0):
            window.navigation.button(index).click()
            app.processEvents()
        if args and args[0].startswith("--ui-"):
            from .acceptance import installed_ui

            result = asyncio.run(probe(None))
            result.update(installed_ui(window, args[0].removeprefix("--ui-")))
            if args == ["--ui-language"]:
                result["opening"] = opening
        else:
            imported = bool(args and user_paths().data.name == "MC-验收-外部引用")
            if imported:
                from .acceptance import _wait
                from .profiles import load_profile

                panel = window.local_models
                _wait(lambda: panel.job is None)
                model = Path(args[0]).resolve(strict=True)
                panel.start("import_model", model)
                _wait(lambda: panel.job is None)
                if not panel.note or Path(load_profile().gguf_path).resolve() != model:
                    raise RuntimeError("installed import failed")
            result = asyncio.run(probe(args[0] if args else None))
            result["imported"] = imported
            if not args:
                window._navigate(9)
                panel = window.workbench
                panel.auto.setChecked(False)
                panel.online.setChecked(False)
                panel.prompt.setCurrentText("胡夫金字塔")
                panel.height_box.setValue(32)
                panel.create.click()
                end = time.monotonic() + 30
                while time.monotonic() < end and (panel.future or not panel.view.frame):
                    app.processEvents()
                    time.sleep(0.01)
                if (
                    not panel.project
                    or not panel.project.meta["review"]["passed"]
                    or not panel.view.frame
                    or panel.build.isEnabled()
                    or panel.undo.isEnabled()
                ):
                    raise RuntimeError("Installed offline Architect preview failed")
                result["architect_preview"] = panel.project.blueprint.version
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
