"""Development check on the FAU Florida OBD logs (catalog id fau_obd: develop_check only, exposed).

The T5 handoff (docs/DATA_CATALOG_AR.md, 29 Nov 2026) asks three things of the OBD lines alone:
  1. the stationary context when the pedal moves,
  2. how far apart in time the speed and RPM readings of one 1 Hz second are,
  3. how much of the trip the fuel level covers,
and to count the periods that are really usable before any model gain is claimed.

Each *_obd.jsonl file is checked on its own with the app's resample_1hz and context_per_second
(evaluation/async_obd.py). GPS and accelerometer files are never opened. Nothing here trains,
calibrates or selects a setting; the source carries no fault labels and no vehicle identity.

Usage:  python experiments/check_fau_context.py
Output: data/processed/fau_context_check.json (aggregates and a per-file summary, no readings)
"""
from __future__ import annotations

import json
import zipfile
from collections import Counter
from itertools import pairwise
from multiprocessing import Pool

import numpy as np
from common import PROCESSED, ROOT

from evaluation.async_obd import MIN_VALID_S, PEDAL_PRESSED_PTS, check_file

ZIP = ROOT / "data" / "raw" / "fau_obd" / "NSF_OAC1948066.zip"
OUT = PROCESSED / "fau_context_check.json"


def _one(name: str) -> tuple[str, dict]:
    with zipfile.ZipFile(ZIP) as z:
        return name, check_file(z.read(name).splitlines())


def _pct(values, q):
    return float(np.percentile(values, q)) if len(values) else None


def summarise(results: dict[str, dict]) -> dict:
    usable = {n: r for n, r in results.items() if r.get("usable")}
    ctx, reasons, stats = Counter(), Counter(), Counter()
    for r in results.values():
        stats.update({k: v for k, v in r["stats"].items() if isinstance(v, int)})
        stats.update({f"counted_only {k}": v for k, v in r["stats"]["counted_only"].items()})
    readings = Counter()
    for r in results.values():
        readings.update(r["readings"])
    for r in usable.values():
        ctx.update(r["context_seconds"])
        reasons.update(r["unknown_reasons"])
    seconds = sum(r["seconds"] for r in usable.values())

    skew = np.concatenate([r["sync"]["skew_s"] for r in usable.values()]) if usable else np.array([])
    pedal = {}
    for name in ("idle", "raised_rpm_stationary"):       # summed key by key: Counter addition drops zeros
        keys = next(iter(usable.values()))["pedal"][name] if usable else {}
        pedal[name] = {k: sum(r["pedal"][name][k] for r in usable.values()) for k in keys}
    for key in ("stationary_before_moving", "stationary_before_moving_speed_stale"):
        pedal[key] = sum(r["pedal"][key] for r in usable.values())

    fuel_files = [r for r in usable.values() if r["fuel"]["readings"]]
    fuel_med = [r["gaps"]["fuel_level_pct"]["median_interval_s"] for r in fuel_files
                if r["gaps"]["fuel_level_pct"]["median_interval_s"] is not None]
    rpm_gaps = [r["gaps"]["rpm"] for r in results.values() if "gaps" in r]

    spans = sorted((r["start"], r["end"], n) for n, r in results.items() if "start" in r)
    overlaps = [(a[2], b[2]) for a, b in pairwise(spans) if b[0] < a[1]]

    intervals = {str(m): {"count": sum(r["intervals"][str(m)]["count"] for r in usable.values()),
                          "hours": sum(r["intervals"][str(m)]["seconds"] for r in usable.values()) / 3600}
                 for m in MIN_VALID_S}
    by_ctx = {c: {str(m): sum(r["intervals_by_context"][c][str(m)] for r in usable.values()) for m in MIN_VALID_S}
              for c in ("engine_off", "idle", "raised_rpm_stationary", "moving")}
    return {
        "source": "fau_obd v1 (datasets/catalog.json); develop_check only",
        "files": len(results), "usable_files": len(usable),
        "lines": dict(stats), "readings": dict(readings),
        "span_hours": sum(r.get("span_s", 0.0) for r in results.values()) / 3600,
        "grid_hours": seconds / 3600,
        "context_hours": {c: n / 3600 for c, n in ctx.most_common()},
        "unknown_reasons_hours": {k: n / 3600 for k, n in reasons.most_common()},
        "rpm_gaps_over_5s": {"count": sum(g["count"] for g in rpm_gaps),
                             "hours": sum(g["total_s"] for g in rpm_gaps) / 3600},
        "sparse_polling": {"files": sum(r["sparse_rpm"]["count"] > 0 for r in results.values() if "sparse_rpm" in r),
                           "stretches": sum(r["sparse_rpm"]["count"] for r in results.values() if "sparse_rpm" in r),
                           "hours": sum(r["sparse_rpm"]["total_s"] for r in results.values()
                                        if "sparse_rpm" in r) / 3600},
        "sync": {"seconds_with_both": int(skew.size), "median_s": _pct(skew, 50), "p90_s": _pct(skew, 90),
                 "p99_s": _pct(skew, 99), "share_over_1s": float((skew > 1).mean()) if skew.size else None,
                 "share_over_2s": float((skew > 2).mean()) if skew.size else None},
        "pedal": {"pressed_means": f"pedal D at least {PEDAL_PRESSED_PTS} points above the file's 5th percentile",
                  **pedal},
        "fuel": {"files_with_fuel": len(fuel_files),
                 "median_interval_s": _pct(fuel_med, 50),
                 "seconds_covered_share": (sum(r["fuel"]["seconds_covered"] for r in usable.values()) / seconds
                                           if seconds else None),
                 "files_with_step_over_5pts": sum((r["fuel"]["largest_step"] or 0) > 5 for r in fuel_files)},
        "usable_periods": intervals, "usable_periods_by_context": by_ctx,
        "files_overlapping_the_previous": len(overlaps),
        "per_file": {n: {k: r.get(k) for k in ("usable", "span_s", "seconds", "context_seconds")}
                     | {"fuel_readings": r["readings"]["fuel_level_pct"]} for n, r in sorted(results.items())},
    }


def main() -> None:
    with zipfile.ZipFile(ZIP) as z:
        names = sorted(n for n in z.namelist() if n.endswith("_obd.jsonl"))   # GPS and IMU files are skipped
    with Pool() as pool:
        results = dict(pool.map(_one, names, chunksize=8))
    summary = summarise(results)
    OUT.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_file"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
