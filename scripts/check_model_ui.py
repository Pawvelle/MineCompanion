"""Explicit live Qt acceptance. Download to a new isolated directory, never the user's library."""

import argparse
import os
import tempfile
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from companion.controller import ApplicationController
from companion.model_store import State
from desktop.app import Window
from desktop.profiles import load_profile


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", required=True, action="store_true")
    parser.add_argument("--full", action="store_true", help="Finish the full 3.03 GB download")
    args = parser.parse_args()
    home = Path(tempfile.mkdtemp(prefix="MineCompanion 模型 "))
    print(home, flush=True)
    os.environ["MINECOMPANION_HOME"] = str(home)
    os.environ["MINECOMPANION_NO_KEYRING"] = "1"
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)

    def wait(condition, timeout=90):
        end = time.monotonic() + timeout
        while not condition():
            app.processEvents()
            time.sleep(0.02)
            if time.monotonic() >= end or panel.store.snapshot.state == State.FAILED:
                raise TimeoutError(panel.store.snapshot)

    def show():
        view = Window(ApplicationController())
        view.show()
        view.navigation.button(2).click()
        return view, view.local_models

    def close():
        window.close()
        wait(lambda: window.closed and not window.worker.thread.is_alive())

    window, panel = show()
    try:
        wait(lambda: panel.job is None)
        assert panel.store.snapshot.state == State.MISSING
        panel.primary.click()
        wait(lambda: panel.store.snapshot.completed > 4_000_000 and panel.progress.value() > 0)
        print(panel.status.text(), flush=True)
        assert panel.store.snapshot.speed > 0
        panel.primary.click()
        wait(lambda: panel.job is None)
        assert panel.store.snapshot.state == State.PAUSED
        previous = panel.store.snapshot.completed
        close()
        window, panel = show()
        wait(lambda: panel.job is None)
        assert panel.store.snapshot.state == State.PAUSED
        assert panel.store.snapshot.completed == previous
        panel.primary.click()
        wait(lambda: panel.store.snapshot.completed > previous + 4_000_000)
        print("resumed", previous, panel.store.snapshot, flush=True)
        if args.full:
            wait(lambda: panel.job is None, 3600)
            assert panel.ready() and Path(load_profile().gguf_path) == panel.store.target
            window.test_model_button.click()
            wait(lambda: window.model_check_future is None, 180)
            print(window.test_result_label.text(), flush=True)
            assert "通过" in window.test_result_label.text()
        else:
            panel.secondary.click()
            wait(lambda: panel.job is None)
            assert panel.store.snapshot.state == State.MISSING
            assert not panel.store.partial.exists()
            print("partial download cancelled", flush=True)
    finally:
        if not window.closed:
            close()


if __name__ == "__main__":
    main()
