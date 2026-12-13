"""Exercise installed widgets in a disposable profile, then recheck from a new process."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from companion.model_store import ModelSpec
from scripts.freeze import ROOT, sha256, validate_installed


def engine_metrics(home: Path) -> dict:
    """Only expose known event names and counters, never raw engine output."""
    log = home / "logs/llama.log"
    if not log.is_file():
        return {"log": False}
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - 128 * 1024))
        data = stream.read().decode("utf-8", "replace")
    return {
        "log": True,
        "offloaded": re.findall(r"offloaded (\d+/\d+) layers", data)[-1:],
        "events": [
            name
            for name in (
                "load_tensors",
                "model loaded",
                "server is listening",
                "prompt eval time",
                "out of memory",
                "failed to allocate",
                "error loading model",
            )
            if name in data.lower()
        ],
    }


def installed_stage(executable: Path, home: Path, env: dict[str, str], stage: str) -> dict:
    report = home / "cache/smoke.json"
    failure = home / "smoke-error.txt"
    report.unlink(missing_ok=True)
    failure.unlink(missing_ok=True)
    args = [str(executable), "--smoke-test", "--ui-" + stage]
    try:
        subprocess.run(args, cwd=home, env=env, check=True, timeout=2070)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        print("Failed installed stage", stage, engine_metrics(home), flush=True)
        status = home / "probe-status.json"
        if status.is_file():
            print("Probe category", json.loads(status.read_bytes()), flush=True)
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
    env["LLAMA_ARG_LOG_VERBOSITY"] = "4"
    resume = installed_stage(executable, home, env, "resume")
    print("Immediate probe", engine_metrics(home), flush=True)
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
    # Simulate an existing, offline Bridge installation while importing a model.
    shutil.copytree(home / "bridge", external / "bridge")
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
    # Keep inherited descriptors outside the denied checkout, even if the build
    # command was redirected into a workspace log.
    try:
        subprocess.run(
            args,
            env=env,
            cwd=external,
            timeout=330,
            check=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        print("External probe failed", engine_metrics(external), flush=True)
        raise
    info = json.loads((external / "cache/smoke.json").read_bytes())
    validate_installed(info)
    if not info["inference"] or not info.get("imported"):
        raise RuntimeError("External GGUF acceptance failed")
    print("External reference and inference", info, flush=True)
    if sys.platform == "darwin":
        print("Loopback only", engine_metrics(external), flush=True)
