"""Windowed executable entry. No console, shell, dotenv, PATH or source checkout."""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if sys.argv[1:2] == ["--smoke-test"]:
        from desktop.smoke import smoke

        raise SystemExit(smoke(sys.argv[2:]))
    from desktop.app import main

    raise SystemExit(main())
