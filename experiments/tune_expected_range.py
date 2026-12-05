"""T12 tuning on the VED calibration cars, then freeze (owner's decision of 4 Dec 2026; REV-015).

The candidates are loaded exactly as trained on 28 November (data/processed/expected_range_qr_*.pkl); the
baseline is refit on the training cars as in compare_expected_range.py. Only the 25 calibration cars are scored.
Not read: VED test cars, LEVIN, or any other set. The single final measurement waits for the new car group
(PROJECT_STATE list 4, item 5) and uses the frozen file written here, unchanged.

The grid and the rule are fixed in evaluation/expected_range_tuning.py before any result is seen.

Usage:  python experiments/tune_expected_range.py
Output: data/processed/expected_range_tuning.json   (every setting on the calibration cars)
        data/processed/expected_range_t12_frozen.json (the chosen settings, with the model and split fingerprints)
"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
import time

import numpy as np
from common import PROCESSED
from measure_context_baseline import SPLIT, _clean, frames_by_car

from evaluation.context_baseline import ContextQuantileBaseline
from evaluation.expected_range_metrics import car_stats, second_table, summarise
from evaluation.expected_range_tuning import admissible, alarm_length, choose, widen_table
from evaluation.quantile_candidate import VARIANTS

STATIONARY = (0, 50, 100, 150, 200, 300)
MOVING = (0, 100, 200, 300, 400)
ALARM_S = (10, 20, 30)
MAIN_ALARM_S = 10          # §6; REV-015 keeps it for the comparison


def _sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.perf_counter()
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    train = frames_by_car(split["kept_trips"]["train"])
    calib = frames_by_car(split["kept_trips"]["calibration"])
    assert not set(train) & set(calib)
    systems = {"baseline": ContextQuantileBaseline.fit([f for fs in train.values() for f in fs])}
    model_sha = {}
    for v in VARIANTS:
        path = PROCESSED / f"expected_range_qr_{v}.pkl"
        model_sha[v] = _sha(path)
        with path.open("rb") as f:
            systems[v] = pickle.load(f)   # our own file from 28 Nov, never a downloaded one
    print(f"loaded ({time.perf_counter() - t0:.0f} s)", flush=True)

    # One base table per system and trip; widening only moves the edges, so the slow parts run once.
    base = {}
    for name, m in systems.items():
        base[name] = {}
        for car, fs in calib.items():
            rows = []
            for f in fs:
                p = m.predict(f).reindex(f.index)
                rows.append((second_table(f, p), f["rpm"].to_numpy(dtype=float),
                             p["lo"].to_numpy(dtype=float), p["hi"].to_numpy(dtype=float)))
            base[name][car] = rows
        print(f"{name}: tables ready ({time.perf_counter() - t0:.0f} s)", flush=True)

    def score(name: str, offsets: dict) -> dict:
        return summarise({car: car_stats([widen_table(t, r, lo, hi, offsets) for t, r, lo, hi in rows])
                          for car, rows in base[name].items()})

    zero = {"stationary": 0.0, "moving": 0.0}
    results = {}
    for a in ALARM_S:
        with alarm_length(a):
            ref = score("baseline", zero)
            results[a] = {"baseline": {"offsets": zero, "summary": ref}}
            for v in VARIANTS:
                grid = []
                for s in STATIONARY:
                    for mv in MOVING:
                        off = {"stationary": float(s), "moving": float(mv)}
                        summ = score(v, off)
                        grid.append({"offsets": off, "summary": summ, "check": admissible(summ, ref)})
                results[a][v] = {"grid": grid, "chosen": choose(grid)}
        print(f"alarm {a} s done ({time.perf_counter() - t0:.0f} s)", flush=True)

    def brief(r):
        if r is None:
            return None
        s = r["summary"]
        return {"offsets": r["offsets"], **{k: s["all"][k] for k in ("M1", "M2", "M3", "false_alarms_per_hour")},
                "false_alarms_per_hour_stationary": s["stationary"]["false_alarms_per_hour"],
                "false_alarms_per_hour_moving": s["moving"]["false_alarms_per_hour"],
                "M3_stationary": s["stationary"]["M3"], "M3_moving": s["moving"]["M3"]}

    frozen = {
        "experiment": "T12 tuning on calibration cars, 5 Dec 2026",
        "split_sha256": _sha(SPLIT), "model_sha256": model_sha, "calibration_cars": len(calib),
        "rule": "evaluation/expected_range_tuning.py: choose (no more alarms than the baseline in either context, "
                "M1 >= 0.90, highest M3, ties to the smaller widening)",
        "grid": {"stationary_rpm": list(STATIONARY), "moving_rpm": list(MOVING), "alarm_s": list(ALARM_S)},
        "main": {"alarm_s": MAIN_ALARM_S, **{v: brief(results[MAIN_ALARM_S][v]["chosen"]) for v in VARIANTS},
                 "baseline": brief({"offsets": zero, "summary": results[MAIN_ALARM_S]["baseline"]["summary"]})},
        "alarm_length_variant": {str(a): {v: brief(results[a][v]["chosen"]) for v in VARIANTS} for a in ALARM_S},
        "status": "frozen before the final measurement; the calibration numbers are in-sample for this choice",
    }
    out = {str(a): {name: ({"summary": r["summary"]} if name == "baseline" else
                           {"grid": r["grid"], "chosen": r["chosen"]})
                    for name, r in results[a].items()} for a in ALARM_S}
    (PROCESSED / "expected_range_tuning.json").write_text(
        json.dumps(_clean({"frozen": frozen, "results": out, "runtime_s": time.perf_counter() - t0}),
                   ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    (PROCESSED / "expected_range_t12_frozen.json").write_text(
        json.dumps(_clean(frozen), ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps(_clean(frozen["main"]), ensure_ascii=False, indent=1, default=float))
    print(json.dumps(_clean(frozen["alarm_length_variant"]), ensure_ascii=False, default=float))


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
