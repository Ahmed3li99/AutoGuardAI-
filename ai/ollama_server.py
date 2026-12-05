"""Start the local Ollama server when the mechanic needs it and it is not running.

The owner uses the app in the car, where opening a terminal to type `ollama serve` is not practical. Only
Ollama's own installed program is started, hidden, with "serve"; nothing is downloaded and no model is pulled.
The server is shared by other programs, so the app does not stop it when it closes.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from ai.complaint import OLLAMA_URL

START_WAIT = 30.0          # seconds to wait for a freshly started server to answer


def server_up(timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/version", timeout=timeout):
            return True
    except OSError:
        return False


def ollama_exe() -> Path | None:
    """Ollama's installed program: where its Windows installer puts it first, then on PATH."""
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    if os.environ.get("LOCALAPPDATA") and local.is_file():
        return local
    found = shutil.which("ollama")
    return Path(found) if found else None


def ensure_ollama(wait: float = START_WAIT, up=server_up, exe=ollama_exe, popen=subprocess.Popen,
                  sleep=time.sleep) -> bool:
    """True when the server answers, after starting it hidden if it did not; False when it cannot be started
    (not installed, or no answer within ``wait`` seconds). The caller then reports the chat model as unavailable."""
    if up():
        return True
    program = exe()
    if program is None:
        return False
    try:
        # Run from Ollama's own folder: a server started from the program's folder keeps it as its working
        # directory, and Windows then refuses to replace that folder on the next build or update (2026-12-03).
        popen([str(program), "serve"], cwd=str(Path(program).parent), stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return False
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        sleep(0.5)
        if up():
            return True
    return False
