"""Opt-in test of the real pinned GGUF in a newly installed Windows client."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from companion.model_store import ModelStore, State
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
    with TemporaryDirectory(prefix="MineCompanion 模型 ") as tmp:
        store = ModelStore(Path(tmp))
        print("Downloading pinned GGUF", store.spec.filename, store.spec.revision, flush=True)
        result = store.download()
        if result.state != State.INSTALLED or not store.is_verified():
            raise RuntimeError(f"Default model did not verify: {result}")
        print("Verified GGUF", store.target.stat().st_size, store.spec.sha256, flush=True)
        smoke(setup, store.target)


if __name__ == "__main__":
    main()
