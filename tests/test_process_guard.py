"""Check macOS child cleanup using isolated, short-lived dummy processes."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS native lifecycle helper")
def test_child_terminated_when_parent_exits(tmp_path):
    executable = tmp_path / "guard"
    source = Path(__file__).resolve().parents[1] / "scripts/process_guard.c"
    subprocess.run(["clang", "-Wall", "-Werror", source, "-o", executable], check=True)
    # A helper parent launches the guard then exits after its child reports a PID.
    program = """
import os, sys, subprocess
guard = subprocess.Popen([sys.argv[1], str(os.getpid()), sys.executable, "-c",
    "import os,time; print(os.getpid(),flush=True); time.sleep(12)"],
    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
print(int(guard.stdout.readline()), flush=True)
"""
    pid = int(subprocess.check_output([sys.executable, "-c", program, executable], timeout=6))
    assert pid > 1
    end = time.monotonic() + 6
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail("orphaned child survived parent death")


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS native lifecycle helper")
def test_descendant_does_not_outlive_helper(tmp_path):
    executable = tmp_path / "guard"
    source = Path(__file__).resolve().parents[1] / "scripts/process_guard.c"
    subprocess.run(["clang", "-Wall", "-Werror", source, "-o", executable], check=True)
    program = """
import sys, subprocess
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(12)'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(child.pid, flush=True)
"""
    pid = int(
        subprocess.check_output(
            [executable, str(os.getpid()), sys.executable, "-c", program], timeout=5
        )
    )
    assert pid > 1
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    pytest.fail("orphaned grandchild survived helper exit")
