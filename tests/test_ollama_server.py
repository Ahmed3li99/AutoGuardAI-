"""Starting the local Ollama server for the mechanic: only when it is down, hidden, and never pretending."""
import subprocess
from pathlib import Path

from ai.ollama_server import ensure_ollama, ollama_exe


def test_a_running_server_is_left_alone():
    started = []
    assert ensure_ollama(up=lambda: True, exe=lambda: "ollama.exe", popen=lambda *a, **k: started.append(a))
    assert started == []


def test_a_stopped_server_is_started_hidden_with_serve_and_waited_for():
    answers, started = iter([False, False, True]), []

    def popen(cmd, **kw):
        started.append((cmd, kw.get("creationflags"), kw.get("cwd")))
    assert ensure_ollama(wait=5, up=lambda: next(answers), exe=lambda: "C:/x/ollama.exe", popen=popen,
                         sleep=lambda s: None)
    # started from Ollama's own folder, so it never holds the program's folder as its working directory
    assert started == [(["C:/x/ollama.exe", "serve"], getattr(subprocess, "CREATE_NO_WINDOW", 0), str(Path("C:/x")))]


def test_not_installed_or_no_answer_reports_false_instead_of_hanging():
    assert not ensure_ollama(up=lambda: False, exe=lambda: None)
    assert not ensure_ollama(wait=0.05, up=lambda: False, exe=lambda: "ollama.exe", popen=lambda *a, **k: None,
                             sleep=lambda s: None)

    def broken(*a, **k):
        raise OSError("cannot start")
    assert not ensure_ollama(up=lambda: False, exe=lambda: "ollama.exe", popen=broken)


def test_the_installed_program_is_found_where_the_windows_installer_puts_it(tmp_path, monkeypatch):
    exe = tmp_path / "Programs" / "Ollama" / "ollama.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert ollama_exe() == exe
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "elsewhere"))
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert ollama_exe() is None
