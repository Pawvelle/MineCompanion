"""Windowed executable entry. No console, shell, dotenv, PATH or source checkout."""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if sys.platform == "win32":
        from companion.windows import set_app_identity

        set_app_identity()
    if sys.argv[1:2] == ["--smoke-test"]:
        try:
            from desktop.smoke import smoke

            raise SystemExit(smoke(sys.argv[2:]))
        except Exception as error:
            # Avoid a blocking PyInstaller error dialog on unattended Windows runners.
            import os
            import traceback
            from pathlib import Path

            if home := os.environ.get("MINECOMPANION_HOME"):
                frames = traceback.extract_tb(error.__traceback__)
                lines = [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in frames]
                (Path(home) / "smoke-error.txt").write_text(
                    "\n".join([type(error).__name__, *lines]), "utf-8"
                )
            raise SystemExit(1) from None
    from desktop.app import main

    raise SystemExit(main())
