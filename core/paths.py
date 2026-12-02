"""Resource and user-data paths that work from source and from a PyInstaller bundle."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def resource_root() -> Path:
    """Read-only bundled resources (mappings, sample data, model weights)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def user_data_dir() -> Path:
    """Writable per-user directory for the database, logs and exports.

    Overridable with AUTOGUARD_HOME (used by tests)."""
    override = os.environ.get("AUTOGUARD_HOME")
    if override:
        p = Path(override)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        p = Path(base) / "AutoGuardAI"
    p.mkdir(parents=True, exist_ok=True)
    return p


def user_exports_dir() -> Path:
    """User-visible default directory for exported reports, JSON packs, inventories, and logs."""
    if os.environ.get("AUTOGUARD_HOME"):
        p = user_data_dir() / "exports"
        p.mkdir(parents=True, exist_ok=True)
        return p
    docs = Path.home() / "Documents" / "AutoGuardAI"
    try:
        docs.mkdir(parents=True, exist_ok=True)
        return docs
    except OSError:
        fallback = user_data_dir() / "exports"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _recent_dirs_path() -> Path:
    return user_data_dir() / "recent_dirs.json"


def _load_recent_dirs() -> dict[str, str]:
    path = _recent_dirs_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def remembered_dir(category: str) -> Path | None:
    """Return last used existing folder for a dialog category, if any."""
    raw = _load_recent_dirs().get(category)
    if not raw:
        return None
    p = Path(raw)
    return p if p.is_dir() else None


def remember_dir(category: str, chosen: str | Path | None) -> Path | None:
    """Persist parent directory of a user-chosen file/folder for smoother next-time browsing."""
    if not chosen:
        return None
    p = Path(chosen)
    folder = p if p.is_dir() else p.parent
    if not folder.exists():
        return None
    data = _load_recent_dirs()
    data[category] = str(folder)
    try:
        _recent_dirs_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return folder


def _first_existing_dir(candidates: list[Path | None]) -> Path:
    for cand in candidates:
        if cand is not None and cand.is_dir():
            return cand
    return user_exports_dir()


def smart_open_dir(category: str = "general", extra_dir: str | Path | None = None) -> Path:
    """Pick the most helpful starting directory for an Open File dialog instead of cwd/repo root."""
    last = remembered_dir(category)
    if last is not None:
        return last

    docs = Path.home() / "Documents"
    desktop = Path.home() / "Desktop"
    downloads = Path.home() / "Downloads"
    exports = user_exports_dir()
    extra = Path(extra_dir) if extra_dir else None

    if category in {"recording", "trip_data"}:
        candidates = [
            SAMPLE_DIR if SAMPLE_DIR.is_dir() else None,
            exports,
            docs,
            desktop,
        ]
    elif category in {"inventory", "export", "report"}:
        candidates = [exports, docs, desktop, user_data_dir()]
    elif category in {"coding_pack", "unlockecu"}:
        has_extra_json = extra is not None and extra.is_dir() and any(extra.glob("*.json"))
        has_export_json = any(exports.glob("*.json"))
        candidates = [
            extra if has_extra_json else None,
            exports if has_export_json else None,
            downloads,
            exports,
            extra,
        ]
    elif category == "abt":
        candidates = [docs / "FORScan", docs, desktop, exports]
    elif category == "companion_exe":
        pf86 = Path(os.environ["ProgramFiles(x86)"]) if os.environ.get("ProgramFiles(x86)") else None
        pf = Path(os.environ["ProgramFiles"]) if os.environ.get("ProgramFiles") else None
        local_prog = Path(os.environ["LOCALAPPDATA"]) / "Programs" if os.environ.get("LOCALAPPDATA") else None
        candidates = [pf86, pf, local_prog, downloads, desktop]
    else:
        candidates = [exports, docs, desktop, user_data_dir()]

    return _first_existing_dir(candidates)


def default_save_path(filename: str, category: str = "export") -> Path:
    """Return a clean full path inside the remembered or user exports folder for Save File dialogs."""
    folder = remembered_dir(category) or user_exports_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return folder / filename


def discover_quick_files(
    *,
    packs_dir: str | Path | None = None,
    backups_dir: str | Path | None = None,
) -> dict[str, list[Path]]:
    """Collect bundled samples and saved user files so users can pick files in one click."""
    exports = user_exports_dir()
    p_dir = Path(packs_dir) if packs_dir else user_data_dir() / "coding_packs"
    b_dir = Path(backups_dir) if backups_dir else user_data_dir() / "ecu_backups"

    samples: list[Path] = []
    if SAMPLE_DIR.is_dir():
        samples = sorted(
            [*SAMPLE_DIR.glob("*.csv"), *SAMPLE_DIR.glob("*.xlsx")],
            key=lambda p: p.name.casefold(),
        )

    user_files: list[Path] = []
    for folder, patterns in (
        (exports, ("*.json", "*.csv", "*.abt", "*.txt", "*.pdf")),
        (b_dir, ("*.json", "*.abt")),
    ):
        if folder.is_dir():
            for pat in patterns:
                user_files.extend(folder.glob(pat))
    user_files = sorted(
        {p.resolve(): p for p in user_files if p.is_file()}.values(),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:15]

    packs: list[Path] = []
    for folder in (p_dir, exports):
        if folder.is_dir():
            packs.extend(folder.glob("*.json"))
    packs = sorted(
        {p.resolve(): p for p in packs if p.is_file()}.values(),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:12]

    return {
        "samples": samples,
        "user_files": user_files,
        "packs": packs,
    }


MAPPINGS_DIR = resource_root() / "datasets" / "column_mappings"
SAMPLE_DIR = resource_root() / "data" / "sample"
MODELS_DIR = resource_root() / "models"
