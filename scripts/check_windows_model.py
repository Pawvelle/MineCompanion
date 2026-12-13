"""Opt-in test of the real pinned GGUF in a newly installed Windows client."""

import argparse

from scripts.freeze import DIST, sha256
from scripts.windows_setup import smoke


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", required=True, action="store_true")
    parser.parse_args()
    (setup,) = (DIST / "release").glob("MineCompanion-*-Windows-*-Setup.exe")
    expected = setup.with_suffix(".exe.sha256").read_text(encoding="utf-8")
    if expected != f"{sha256(setup)}  {setup.name}\n":
        raise ValueError("Installer checksum mismatch")
    smoke(setup, exercise_ui=True, download=True)


if __name__ == "__main__":
    main()
