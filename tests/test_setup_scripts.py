"""REV-007: setup-research.ps1 stops at the first failing step and returns a non-zero exit code.

A fake interpreter (a .cmd file) counts its calls and fails at a chosen one; nothing is installed.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "setup-research.ps1"
STEPS = 5          # torch, requirements, momentfm, weights download, research tests

pytestmark = pytest.mark.skipif(sys.platform != "win32" or shutil.which("powershell") is None,
                                reason="Windows PowerShell script")

FAKE = r"""@echo off
setlocal enabledelayedexpansion
set n=0
if exist "%FAKE_COUNTER%" set /p n=<"%FAKE_COUNTER%"
set /a n+=1
>"%FAKE_COUNTER%" echo !n!
>>"%FAKE_LOG%" echo %*
if "!n!"=="%FAKE_FAIL_AT%" exit /b 7
exit /b 0
"""


def _run(tmp_path, fail_at: int):
    fake = tmp_path / "fakepy.cmd"
    fake.write_text(FAKE, encoding="ascii")
    env = {**os.environ, "FAKE_COUNTER": str(tmp_path / "n.txt"), "FAKE_LOG": str(tmp_path / "calls.txt"),
           "FAKE_FAIL_AT": str(fail_at)}
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                          "-Cpu", "-Python", str(fake)], cwd=ROOT, env=env, capture_output=True, text=True,
                         timeout=120)
    log = tmp_path / "calls.txt"
    calls = log.read_text(encoding="ascii", errors="replace").splitlines() if log.exists() else []
    return out, calls


def test_all_steps_succeed_and_exit_zero(tmp_path):
    out, calls = _run(tmp_path, fail_at=0)
    assert out.returncode == 0, out.stdout + out.stderr
    assert len(calls) == STEPS


@pytest.mark.parametrize("fail_at", range(1, STEPS + 1))
def test_a_failing_step_stops_the_script_with_its_exit_code(tmp_path, fail_at):
    out, calls = _run(tmp_path, fail_at)
    assert out.returncode == 7, out.stdout + out.stderr
    assert len(calls) == fail_at                     # no later step started
    assert "failed" in (out.stdout + out.stderr).lower()
