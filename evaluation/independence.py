"""Split independence by car (R07, R28): no vehicle may appear in two partitions.

Works from the split files alone, so it runs without the raw recordings. The trip-fingerprint check that
needs the recordings stays in experiments/build_clean_dataset.py.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPLITS_DIR = ROOT / "datasets" / "splits"

# Held-out sets whose results the team has already seen. They may serve development checks only;
# approval needs a new sealed final test (docs/evaluation/protocol-expected-range-v1.md §8-§9).
EXPOSED = {
    "ved_test": "Results viewed 2026-10-23 (EVALUATION §G) and 2026-11-02 (§H5); the multi-car model "
                "was designed after the first result.",
    "toyota_test": "Results viewed repeatedly (EVALUATION §A, §H5); single car.",
}


def overlaps(partitions: dict[str, Iterable]) -> dict[tuple[str, str], set]:
    """Shared ids for every pair of partitions, in the order given; pairs without overlap are omitted."""
    sets = {name: set(ids) for name, ids in partitions.items()}
    return {(a, b): sets[a] & sets[b] for a, b in combinations(sets, 2) if sets[a] & sets[b]}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def audit_project_splits(splits_dir: Path | str = SPLITS_DIR) -> dict:
    """{'ok', 'problems', 'counts', 'exposed'} for the multi-car (VED) and Toyota splits."""
    splits_dir = Path(splits_dir)
    problems: list[str] = []
    counts: dict[str, dict[str, int]] = {}

    multicar = _load(splits_dir / "multicar_split.json")["cars"]
    ved = _load(splits_dir / "ved_cars_split.json")
    counts["multicar"] = {k: len(v) for k, v in multicar.items()}
    counts["ved"] = {k: len(ved[k]) for k in ("dev", "test")}
    for (a, b), shared in overlaps(multicar).items():
        problems.append(f"multicar: cars in both {a} and {b}: {sorted(shared)}")
    for (a, b), shared in overlaps({"dev": ved["dev"], "test": ved["test"]}).items():
        problems.append(f"ved: cars in both {a} and {b}: {sorted(shared)}")
    outside = (set(multicar["train"]) | set(multicar["calibration"])) - set(ved["dev"])
    if outside:
        problems.append(f"multicar: training/calibration cars outside VED dev: {sorted(outside)}")
    if set(multicar["test"]) != set(ved["test"]):
        diff = set(multicar["test"]) ^ set(ved["test"])
        problems.append(f"multicar test differs from VED test: {sorted(diff)}")

    toyota = _load(splits_dir / "toyota_carobd_split.json")
    trips = {k: toyota[k] for k in ("train", "calibration", "test")}
    counts["toyota_trips"] = {k: len(v) for k, v in trips.items()}
    for (a, b), shared in overlaps(trips).items():
        problems.append(f"toyota: trips in both {a} and {b}: {sorted(shared)}")

    return {"ok": not problems, "problems": problems, "counts": counts, "exposed": dict(EXPOSED)}
