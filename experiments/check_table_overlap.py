"""Leakage check for knowledge tables: how close any table text comes to the diagnosis scenario complaints.

A table that repeats a scenario's wording would hand the mechanic an evaluation answer. For each table this prints
how many texts it holds, the highest BGE-M3 cosine between any of them and any of the 60 scenario complaints, how
many texts reach the threshold (0.85, as used for patterns v2 and red flags v2), and how many contain a scenario
complaint word for word, or are contained in one. It prints counts and record ids only, never a complaint.

REV-065: every string inside a record is checked, nested lists and dicts included (a pattern's causes are a list
of dicts). The output names each field path that was checked with its count, and lists any field the app uses
from that kind of table (APP_FIELDS) that no text was checked for.

Sealed held-out sets (urgency_holdout_v2.json and later) are not read here: the developer may not see them before
their one run, so their auditor checks overlap with them.

    .venv/Scripts/python.exe experiments/check_table_overlap.py [table.json ...]
    (default: the four tables Gemini delivered for MSG-033)
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCENARIOS = ROOT / "data/eval/diagnosis_scenarios_v1.json"
DEFAULT_TABLES = (
    ROOT / "data/raw/symptom_patterns/patterns_v3.json",
    ROOT / "data/raw/sportage_2021/warning_lights_v2.json",
    ROOT / "data/raw/owner_checks/owner_checks_v2.json",
    ROOT / "data/raw/safety/red_flags_ar_v3.json",
)
THRESHOLD = 0.85
MIN_CHARS = 4
# Keys whose values are identifiers, links, licences, hashes, page numbers or fixed categories, not wording.
SKIP_KEYS = ("id", "url", "license", "sha", "page", "system", "urgency", "status", "tier", "color")
# The text the app sends to the mechanic, or matches the complaint against, for each kind of table.
APP_FIELDS = {
    "patterns": ("pattern_en", "pattern_ar", "causes[].cause", "ruled_out[].cause", "first_check",
                 "vehicle_scope", "equipment_scope"),
    "warning_lights": ("name_ar", "name_en", "meaning_ar", "manual_action_ar"),
    "owner_checks": ("check_ar", "conditions", "stop_if"),
    "red_flags": ("phrase_ar",),
}


def table_kind(path: Path) -> str | None:
    return next((kind for kind in APP_FIELDS if path.name.startswith(kind)), None)


def table_texts(table: dict | list) -> tuple[list[tuple[str, str, str]], Counter]:
    """(record id, field path, text) for every wording string anywhere inside each record, and how many texts
    each field path gave. Paths read like ``causes[].cause``."""
    lists = [table] if isinstance(table, list) else [v for v in table.values() if isinstance(v, list)]
    out: list[tuple[str, str, str]] = []
    coverage: Counter = Counter()

    def walk(node, path: str, rid: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if not any(s in str(key).lower() for s in SKIP_KEYS):
                    walk(value, f"{path}.{key}" if path else str(key), rid)
        elif isinstance(node, list):
            for item in node:
                walk(item, f"{path}[]", rid)
        elif isinstance(node, str) and len(node.strip()) >= MIN_CHARS:
            out.append((rid, path, node.strip()))
            coverage[path] += 1

    for records in lists:
        for i, rec in enumerate(records):
            rid = str(rec.get("id") or i) if isinstance(rec, dict) else str(i)
            walk(rec, "" if isinstance(rec, dict) else "[]", rid)
    return out, coverage


def check(path: Path, complaints: list[str], encode) -> dict:
    texts, coverage = table_texts(json.loads(path.read_text(encoding="utf-8")))
    name = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path).replace("\\", "/")
    unchecked = [f for f in APP_FIELDS.get(table_kind(path), ()) if f not in coverage]
    result = {"table": name, "texts": len(texts), "fields": dict(sorted(coverage.items())),
              "app_fields_unchecked": unchecked}
    if not texts:
        return result
    sims = np.asarray(encode([t for _, _, t in texts])) @ np.asarray(encode(complaints)).T
    best = sims.max(axis=1)
    result["max_cosine"] = round(float(best.max()), 3)
    result[f"at_or_above_{THRESHOLD}"] = sorted({f"{texts[i][0]}:{texts[i][1]}" for i in np.flatnonzero(best >= THRESHOLD)})
    result["literal"] = sorted({f"{rid}:{field}" for rid, field, t in texts for c in complaints if c in t or t in c})
    return result


def main(argv: list[str]) -> int:
    from ai.model_paths import model_dirs
    from ai.onnx_encoder import load_encoder

    tables = [Path(a) if Path(a).is_absolute() else ROOT / a for a in argv] or list(DEFAULT_TABLES)
    scenarios = json.loads(SCENARIOS.read_text(encoding="utf-8"))["scenarios"]
    complaints = [s["complaint_ar"].strip() for s in scenarios]
    encoder, backend = load_encoder(model_dirs()["encoder"])

    def encode(texts: list[str]) -> np.ndarray:
        return np.asarray(encoder.encode(texts, normalize_embeddings=True))

    print(f"{len(complaints)} scenario complaints · encoder {backend}")
    worst = 0
    for path in tables:
        if not path.exists():
            print(json.dumps({"table": str(path), "missing": True}, ensure_ascii=False))
            continue
        result = check(path, complaints, encode)
        worst += len(result.get(f"at_or_above_{THRESHOLD}", [])) + len(result.get("literal", []))
        worst += len(result["app_fields_unchecked"])
        print(json.dumps(result, ensure_ascii=False))
    return 1 if worst else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
