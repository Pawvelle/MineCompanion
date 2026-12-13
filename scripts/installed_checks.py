"""Exercise installed widgets in a disposable profile, then recheck from a new process."""

import json
import os
import subprocess
import sys
from pathlib import Path

from companion.model_store import ModelSpec
from scripts.freeze import ROOT, sha256, validate_installed


def installed_stage(executable: Path, home: Path, env: dict[str, str], stage: str) -> dict:
    report = home / "cache/smoke.json"
    failure = home / "smoke-error.txt"
    report.unlink(missing_ok=True)
    failure.unlink(missing_ok=True)
    args = [str(executable), "--smoke-test", "--ui-" + stage]
    try:
        subprocess.run(args, cwd=home, env=env, check=True, timeout=2070)
    except subprocess.CalledProcessError:
        if failure.is_file():
            print(failure.read_text("utf-8"), flush=True)
        raise
    evidence = json.loads(report.read_bytes())
    validate_installed(evidence)
    if evidence.get("stage") != stage:
        raise RuntimeError(f"Installed stage failed: {stage}")
    print("Installed Qt", evidence, flush=True)
    return evidence


def exercise(executable: Path, home: Path, env: dict[str, str], download: bool) -> Path | None:
    home.mkdir(mode=0o700)
    env = dict(env, MINECOMPANION_HOME=str(home), MINECOMPANION_NO_KEYRING="1")
    installed_stage(executable, home, env, "mods")
    if not download:
        return None
    # Forward standard HTTP proxy settings only during the requested download.
    for name, value in os.environ.items():
        if name.upper() in {"HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "ALL_PROXY"}:
            env[name] = value
    begin = installed_stage(executable, home, env, "begin")
    resume = installed_stage(executable, home, env, "resume")
    spec = ModelSpec.read()
    model = home / "models" / spec.filename
    if not (
        begin["paused"] == resume["bytes"] == resume["range_start"] > 0
        and begin["cancelled"]
        and begin["credential"]
        and resume["immediate_inference"]
        and resume["total"] == model.stat().st_size == spec.size
        and sha256(model) == spec.sha256
    ):
        raise RuntimeError("Installed transfer or inference validation failed")
    print("Verified GGUF", spec.size, spec.sha256, flush=True)
    return model


def reuse(executable: Path, home: Path, env: dict[str, str], model: Path) -> None:
    env = dict(env, MINECOMPANION_HOME=str(home), MINECOMPANION_NO_KEYRING="1")
    result = installed_stage(executable, home, env, "reuse")
    if not result["reused"] or result["bytes"] != model.stat().st_size:
        raise RuntimeError("Model not reused")
    # A second profile references the verified model in place as an external GGUF.
    external = home.parent / "MC-验收-外部引用"
    external.mkdir(mode=0o700)
    env.update(MINECOMPANION_HOME=str(external), LLAMA_ARG_LOG_VERBOSITY="4")
    args = [str(executable), "--smoke-test", str(model)]
    if sys.platform == "darwin":
        # Restrict this process and its children only. No system-wide networking changes.
        profile = (
            "(version 1)(allow default)(deny network-outbound (remote ip))"
            '(allow network-outbound (remote tcp "localhost:*") (remote udp "localhost:*"))'
            f"(deny file-read* file-write* (subpath {json.dumps(str(ROOT), ensure_ascii=False)}))"
        )
        args = ["/usr/bin/sandbox-exec", "-p", profile, *args]
    subprocess.run(args, env=env, cwd=external, timeout=300, check=True)
    info = json.loads((external / "cache/smoke.json").read_bytes())
    validate_installed(info)
    if not info["inference"] or not info.get("imported"):
        raise RuntimeError("External GGUF acceptance failed")
    print("External reference and inference", info, flush=True)
    if sys.platform == "darwin":
        log = (external / "logs/llama.log").read_text("utf-8", errors="replace")
        print("Loopback only", [s for s in log.splitlines() if "offloaded " in s][:2], flush=True)
