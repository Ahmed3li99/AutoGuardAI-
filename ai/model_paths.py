"""Where the mechanic's local models are found, from source and from the packaged EXE.

The EXE runs from dist/ and cannot see the project's models/ folder, and the multi-GB weights are not bundled.
So the app looks first in the user's folder, %LOCALAPPDATA%/AutoGuardAI/models (filled by
experiments/install_models_for_app.py), then in a models folder next to the packaged program (a portable copy for
another computer), then in models/ next to the code (development).
"""
from __future__ import annotations

import sys
from pathlib import Path

from ai.onnx_encoder import ONNX_FILES
from core.paths import resource_root, user_data_dir

PARTS = {
    "m3": "complaint_system_m3",          # BGE-M3 classifier and the similar-cases index
    "encoder": "embeddings/bge-m3",       # the BGE-M3 weights (MIT), ~2.3 GB
    "tfidf": "complaint_system",          # the TF-IDF classifier
}
# The app runs BGE-M3 on its ONNX copy (ai/onnx_encoder.py): the packaged EXE has no PyTorch, and the source run
# takes the same route so what runs is what the EXE runs. The PyTorch weights stay for the experiments.
REQUIRED = {
    "m3": ("classifier.joblib", "case_vectors.npy", "cases.jsonl"),
    "encoder": tuple(f"onnx/{name}" for name in ONNX_FILES),
    "tfidf": ("model.joblib",),
}
# What the copy script takes of a part, by top-level name inside its folder; a part not listed is copied whole.
INSTALL = {"encoder": ("onnx", "MANIFEST.json")}


def user_models_dir() -> Path:
    return user_data_dir() / "models"


def exe_models_dir() -> Path | None:
    """A models folder next to the packaged program: a portable copy, the program and its models on one USB stick
    or laptop with nothing to install. None when running from source."""
    return Path(sys.executable).parent / "models" if getattr(sys, "frozen", False) else None


def search_places() -> list[Path]:
    """Where the models may be, in this order: the user's copy; a models folder next to the packaged program; the
    project's own models/ when the program runs from <project>/dist/AutoGuardAI (the owner's desktop shortcut, which
    reported the models missing while the user's copy was complete, 2026-12-03); models/ next to the code."""
    places = [user_models_dir()]
    exe = exe_models_dir()
    if exe is not None:
        places += [exe, exe.parent.parent.parent / "models"]       # <project>/dist/AutoGuardAI/models -> <project>/models
    places.append(resource_root() / "models")
    return places


def model_dirs() -> dict[str, Path]:
    """Each part's folder: the first place in search_places() that holds all of that part's files. When none does,
    the user's folder (where experiments/install_models_for_app.py puts them), so the missing files are named there."""
    places = search_places()
    return {key: next((p / rel for p in places if all((p / rel / name).exists() for name in REQUIRED[key])),
                      places[0] / rel)
            for key, rel in PARTS.items()}


def diagnose() -> dict:
    """What the search saw, for a report that cannot be reproduced elsewhere: each place and which required files it
    holds, the folders chosen, the missing files, and the process context."""
    import os
    from datetime import datetime
    places = search_places()
    return {"time": datetime.now().isoformat(timespec="seconds"), "pid": os.getpid(),
            "frozen": bool(getattr(sys, "frozen", False)), "executable": sys.executable, "cwd": os.getcwd(),
            "LOCALAPPDATA": os.environ.get("LOCALAPPDATA"), "AUTOGUARD_HOME": os.environ.get("AUTOGUARD_HOME"),
            "places": {str(p): {key: [n for n in REQUIRED[key] if (p / rel / n).exists()] for key, rel in PARTS.items()}
                       for p in places},
            "chosen": {k: str(v) for k, v in model_dirs().items()}, "missing": missing_files()}


def write_diagnosis() -> list[str]:
    """Write diagnose() to the log folder and, for the packaged program, next to it too; never raises."""
    import json
    report = json.dumps(diagnose(), ensure_ascii=False, indent=1)
    targets = [user_data_dir() / "logs" / "mechanic_missing.json"]
    exe = exe_models_dir()
    if exe is not None:
        targets.append(exe.parent / "mechanic_missing.json")
    written = []
    for target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(report, encoding="utf-8")
            written.append(str(target))
        except OSError:
            continue
    return written


def missing_files(dirs: dict[str, Path] | None = None) -> list[str]:
    """Required files that are not where the app will look; empty when the mechanic can run."""
    dirs = dirs or model_dirs()
    return [str(dirs[k] / name) for k, names in REQUIRED.items() for name in names if not (dirs[k] / name).exists()]
