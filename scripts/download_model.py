"""Verify a legacy source model in place or resume the pin in per-user storage."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.model_store import ModelStore, State
from companion.paths import resource_root


def main() -> None:
    store = ModelStore()
    legacy = resource_root() / "models" / store.spec.filename
    if legacy.is_file():
        try:
            path = store.import_model(legacy)
        except ValueError as exc:
            raise SystemExit(f"旧模型校验失败，请检查 {legacy} ({exc})") from None
    else:
        print(f"下载或续传至 {store.target}", flush=True)
        result = store.download()
        if result.state != State.INSTALLED:
            raise SystemExit(f"模型下载失败 ({result.error or result.state})")
        path = store.target
    print(f"已验证 {path} SHA-256 {store.spec.sha256}")


if __name__ == "__main__":
    main()
