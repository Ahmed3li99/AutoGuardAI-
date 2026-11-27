"""Data catalog checks (datasets/catalog.json; plan §3; rules R06, R07, R28).

A source may be used only for the purposes its entry allows. The checks keep the entries honest:
fingerprints still match the files on disk, splits exist, a final test is never data the team has seen
or trains on, nothing without a clear license is bundled or trained on, and every bundled sample comes
from a source that allows bundling.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "datasets" / "catalog.json"
SAMPLES_PATH = ROOT / "data" / "sample" / "SAMPLES.json"
USES = ("train", "calibrate", "develop_check", "final_test", "bundle_sample", "import_test")
LICENSE_STATUSES = ("clear", "informal", "none", "unverified", "consent_required")
REQUIRED = ("id", "name", "license", "obtained", "fingerprints", "coverage", "splits", "allowed", "exposed")


def load_catalog(path: Path | str = CATALOG_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def _value_ok(value) -> bool:
    if value in ("yes", "no"):
        return True
    return isinstance(value, str) and value.startswith("conditional:") and bool(value[len("conditional:"):].strip())


def _check_source(s: dict, problems: list[str], warnings: list[str], verify_files: bool) -> int:
    sid = s.get("id", "?")
    missing = [k for k in REQUIRED if k not in s]
    if missing:
        problems.append(f"{sid}: missing fields {missing}")
        return 0
    allowed, lic = s["allowed"], s["license"].get("status")
    for use in USES:
        if use not in allowed:
            problems.append(f"{sid}: allowed.{use} is missing")
        elif not _value_ok(allowed[use]):
            problems.append(f"{sid}: allowed.{use} = {allowed[use]!r}; use yes, no or 'conditional: <condition>'")
    if lic not in LICENSE_STATUSES:
        problems.append(f"{sid}: license.status {lic!r} not in {LICENSE_STATUSES}")
    get = allowed.get
    if get("final_test") == "yes":
        if s["exposed"]:
            problems.append(f"{sid}: final_test = yes but the source is exposed (the team has seen its results)")
        if any(get(u) != "no" for u in ("train", "calibrate", "develop_check")):
            problems.append(f"{sid}: final_test = yes while the same source may train, calibrate or steer design")
        if lic != "clear":
            problems.append(f"{sid}: final_test = yes needs a clear license, got {lic!r}")
    if lic != "clear" and get("bundle_sample") == "yes":       # redistribution needs explicit terms
        problems.append(f"{sid}: bundle_sample = yes needs a clear license, got {lic!r}")
    if lic not in ("clear", "informal") and get("train") == "yes":   # informal = stated free use with citation
        problems.append(f"{sid}: train = yes needs a clear or informal license, got {lic!r}")
    for use in USES:
        if isinstance(get(use), str) and get(use).startswith("conditional:"):
            warnings.append(f"{sid}: {use} is conditional: {get(use)[len('conditional:'):].strip()}")
    for split in s["splits"]:
        if not _resolve(split).exists():
            problems.append(f"{sid}: split file {split} does not exist")

    checked = 0
    if s["obtained"]:
        if not s["fingerprints"]:
            problems.append(f"{sid}: obtained but no fingerprints file")
            return 0
        fp = _resolve(s["fingerprints"])
        if not fp.exists():
            problems.append(f"{sid}: fingerprints file {s['fingerprints']} does not exist")
            return 0
        inventory = json.loads(fp.read_text(encoding="utf-8")).get("inventory") or []
        if not inventory:
            problems.append(f"{sid}: fingerprints file lists no files")
        if verify_files:
            absent = 0
            for item in inventory:
                path = _resolve(item["file"])
                if not path.exists():
                    absent += 1
                    continue
                checked += 1
                if _sha256(path) != item["sha256"]:
                    problems.append(f"{sid}: {item['file']} sha256 differs from the recorded fingerprint")
            if absent:
                warnings.append(f"{sid}: {absent} fingerprinted file(s) not on this machine; not verified")
    return checked


def _check_samples(catalog: dict, samples: Path, problems: list[str], warnings: list[str]) -> None:
    by_id = {s.get("id"): s for s in catalog.get("sources", [])}
    for item in json.loads(samples.read_text(encoding="utf-8")).get("samples", []):
        name = item["file"]
        source = next((s for sid, s in by_id.items() if sid and name.startswith(sid + "_")), None)
        if source is None:
            problems.append(f"sample {name}: no catalog source matches its name prefix")
            continue
        use = source["allowed"].get("bundle_sample", "no")
        if use == "no":
            problems.append(f"sample {name}: source {source['id']} does not allow bundle_sample")
        elif use.startswith("conditional:"):
            warnings.append(f"sample {name}: bundled under a condition of {source['id']}: "
                            f"{use[len('conditional:'):].strip()}")
        path = samples.parent / name
        if not path.exists():
            problems.append(f"sample {name}: listed but missing")
        elif item.get("sha256") and _sha256(path) != item["sha256"]:
            problems.append(f"sample {name}: sha256 differs from SAMPLES.json")


def validate(catalog: dict, verify_files: bool = True, samples: Path | str | None = SAMPLES_PATH) -> dict:
    """{'ok', 'problems', 'warnings', 'checked_files'}. Problems fail the check; warnings need a person."""
    problems: list[str] = []
    warnings: list[str] = []
    ids = [s.get("id") for s in catalog.get("sources", [])]
    for sid in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"duplicate source id {sid!r}")
    checked = sum(_check_source(s, problems, warnings, verify_files) for s in catalog.get("sources", []))
    if samples is not None:
        _check_samples(catalog, Path(samples), problems, warnings)
    return {"ok": not problems, "problems": problems, "warnings": warnings, "checked_files": checked}
