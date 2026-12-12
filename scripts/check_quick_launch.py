"""macOS smoke test with real local inference and Bridge but synthetic game and beacon."""

import json
import os
import socket
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication

from companion.controller import ApplicationController
from desktop.app import Window
from desktop.profiles import load_profile


def children() -> dict[int, str]:
    output = subprocess.check_output(["ps", "-axo", "ppid,pid,comm"], text=True, timeout=3)
    found = {}
    for row in output.splitlines()[1:]:
        fields = row.split(None, 2)
        if len(fields) == 3 and int(fields[0]) == os.getpid():
            name = Path(fields[2]).name
            if name in ("llama-server", "node"):
                found[int(fields[1])] = name
    return found


def exercise(app: QApplication, directory: Path, listener: socket.socket) -> None:
    pid = os.getpid()
    file = directory / f"world-{pid}.json"
    pointer = directory / "active-client.json"
    binding = directory / "skin-session.json"
    sessions = set()
    state = dict(
        pid=pid,
        player="Player",
        minecraft="26.1",
        world="A",
        port=listener.getsockname()[1],
        published=True,
        integrated=True,
        mod="0.1.1",
    )

    def wait(predicate: Callable[[], bool], timeout: int = 25) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            temp = file.with_suffix(".tmp")
            temp.write_text(json.dumps(state))
            temp.chmod(0o600)
            temp.replace(file)
            app.processEvents()
            time.sleep(0.04)
            if predicate():
                return
        raise TimeoutError((window.status.text(), window.details.text(), children()))

    for mode in ("stop", "switch", "close"):
        window = Window(ApplicationController())
        window.show()
        sockets = []

        def connected() -> bool:
            try:
                sockets.append(listener.accept()[0])
                return True
            except BlockingIOError:
                return False

        try:
            wait(lambda: window.connect_button.isEnabled())
            window.connect_button.click()
            window.connect_button.click()
            wait(lambda: pointer.exists() or bool(window.issue))
            assert not window.issue, window.issue
            session = json.loads(pointer.read_text())["session"]
            assert session not in sessions
            sessions.add(session)
            wait(connected, 65)
            assert json.loads(binding.read_bytes()) == {
                "session": session,
                "world": f"{pid}/{state['world']}",
                "port": state["port"],
            }
            assert sorted(children().values()) == ["llama-server", "node"]
            assert load_profile().llama_server_path and not load_profile().owner_username
            if mode == "stop":
                window.disconnect_button.click()
            elif mode == "switch":
                state["world"] = "B"
            else:
                window.close()
            wait(lambda: not pointer.exists() and not binding.exists() and not children())
        finally:
            for connection in sockets:
                connection.close()
            window.close()
            wait(lambda: window.closed and not window.worker.thread.is_alive(), 40)
        print(f"{mode} passed (synthetic game)", flush=True)


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["MINECOMPANION_NO_KEYRING"] = "1"
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as home, socket.socket() as listener:
        os.environ["MINECOMPANION_HOME"] = home
        listener.bind(("127.0.0.1", 0))
        listener.listen(4)
        listener.setblocking(False)
        exercise(app, Path(home), listener)
