"""Copy the mechanic's local models to %LOCALAPPDATA%/AutoGuardAI/models so the packaged EXE can use them.

Copies only the parts ai/model_paths.py needs (for BGE-M3, its ONNX copy, not the PyTorch weights), skips files
already identical, and writes INSTALLED.json with each file's size and SHA-256. Files an earlier install left
there are not deleted. The chat model is separate: Ollama keeps qwen3:8b in its own folder.

    .venv/Scripts/python.exe experiments/install_models_for_app.py                          # this user's folder
    .venv/Scripts/python.exe experiments/install_models_for_app.py dist/AutoGuardAI/models  # next to the EXE

The second form makes a portable copy: the dist/AutoGuardAI folder with its models folder can be copied to another
computer (a USB stick, the car laptop) and the mechanic finds them there (ai.model_paths.exe_models_dir).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.model_paths import INSTALL, PARTS, user_models_dir


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def install(source_root: Path, target_root: Path) -> dict:
    """Copy every file of each part from source_root to target_root; returns the manifest written."""
    files = {}
    for key, rel in PARTS.items():
        src_dir = source_root / rel
        if not src_dir.exists():
            raise SystemExit(f"missing in the project: {src_dir}")
        keep = INSTALL.get(key)
        for src in sorted(p for p in src_dir.rglob("*") if p.is_file() and ".cache" not in p.parts
                          and (keep is None or p.relative_to(src_dir).parts[0] in keep)):
            dst = target_root / rel / src.relative_to(src_dir)
            digest = sha256(src)
            if not (dst.exists() and dst.stat().st_size == src.stat().st_size and sha256(dst) == digest):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            files[str(dst.relative_to(target_root)).replace("\\", "/")] = {"bytes": src.stat().st_size,
                                                                          "sha256": digest}
    manifest = {"installed": datetime.now(UTC).isoformat(timespec="seconds"), "from": str(source_root),
                "files": files}
    (target_root / "INSTALLED.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else user_models_dir()
    m = install(ROOT / "models", target)
    print(len(m["files"]), "files,", sum(f["bytes"] for f in m["files"].values()) // 1_000_000, "MB ->", target)
