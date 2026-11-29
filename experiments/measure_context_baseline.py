"""T11: fit the context-conditioned RPM baseline (protocol expected-range-rpm-v1 §3) on the VED dev
TRAIN cars and measure it with the §5-§6 measures on the VED dev CALIBRATION cars (cars it never saw).

This is a development check. The protocol is a draft and no sealed final test set exists, so the
decision is 'insufficient_evidence' whatever the numbers (§9, §11). The 132 VED test cars, Toyota
carOBD, Ford and Chrysler are not read (§8). Spec: tasks/T11-baseline-spec-AR.md.

Usage:  python experiments/measure_context_baseline.py
Output: data/processed/context_baseline_rpm.json  (the fitted table)
        data/processed/context_baseline_dev.json  (measures, intervals, cells, cost, decision)
"""
from __future__ import annotations

import hashlib
import json
import sys
import time

import numpy as np
from common import PROCESSED, ROOT
from evaluate_other_cars import ved_frames

from evaluation.context_baseline import ContextQuantileBaseline
from evaluation.expected_range_metrics import (
    bootstrap_ci,
    car_stats,
    dev_check_decision,
    sample_size,
    second_table,
    summarise,
)

SPLIT = ROOT / "datasets" / "splits" / "multicar_split.json"
COLS = ["t_s", "rpm", "speed_kmh"]


def frames_by_car(kept: list[list[int]]) -> dict[str, list]:
    cache: dict[int, list] = {}
    out: dict[str, list] = {}
    for vid, i in kept:
        if vid not in cache:
            cache[vid] = ved_frames(vid)
        out.setdefault(f"ved_{vid}", []).append(cache[vid][i][COLS].reset_index(drop=True))
    return out


def measure(model, cars: dict[str, list]) -> dict[str, dict]:
    return {car: car_stats([second_table(f, model.predict(f)) for f in frames]) for car, frames in cars.items()}


def _clean(x):
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items() if k != "abs_err"}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    train = frames_by_car(split["kept_trips"]["train"])
    calib = frames_by_car(split["kept_trips"]["calibration"])
    assert not set(train) & set(calib), "a car is in both train and calibration"

    model = ContextQuantileBaseline.fit([f for fs in train.values() for f in fs])
    table_path = PROCESSED / "context_baseline_rpm.json"
    table_path.write_text(json.dumps(model.to_dict(), indent=1), encoding="utf-8")

    stats_cal, stats_tr = measure(model, calib), measure(model, train)
    summary_cal, summary_tr = summarise(stats_cal), summarise(stats_tr)

    minute = calib[next(iter(calib))][0].iloc[:60]
    t0 = time.perf_counter()
    for _ in range(200):
        model.predict(minute)
    ms_per_minute = (time.perf_counter() - t0) / 200 * 1000

    report = {
        "experiment": "T11 context baseline, development check",
        "protocol": "expected-range-rpm-v1 (draft, not frozen)",
        "baseline": model.meta,
        "split_file": "datasets/splits/multicar_split.json",
        "split_sha256": hashlib.sha256(SPLIT.read_bytes()).hexdigest(),
        "table_sha256": hashlib.sha256(table_path.read_bytes()).hexdigest(),
        "cars": {"train": len(train), "calibration": len(calib)},
        "calibration_cars": {"summary": summary_cal, "bootstrap_95": bootstrap_ci(stats_cal),
                             "sample_size": sample_size(stats_cal)},
        "train_cars": {"summary": summary_tr},
        "train_validation_gap": {
            "M1_train_minus_calibration": {c: summary_tr[c]["M1"] - summary_cal[c]["M1"] for c in summary_cal},
            "car_coverage_std_calibration": {c: summary_cal[c]["car_coverage_std"] for c in summary_cal}},
        "cells": {k: {"lo": v["lo"], "hi": v["hi"], "n": v["n"], "own_n": v["own_n"],
                      "pooled_bins": v["pooled_bins"], "pooled_directions": v["pooled_directions"]}
                  for k, v in model.table.items()},
        "cost": {"predict_ms_per_recording_minute": ms_per_minute, "table_bytes": table_path.stat().st_size},
        "decision": dev_check_decision(summary_cal, frozen=False, final_test_available=False),
    }
    out = PROCESSED / "context_baseline_dev.json"
    out.write_text(json.dumps(_clean(report), indent=1), encoding="utf-8")
    keys = ("M1", "M2", "M3", "abstention", "false_alarms_per_hour", "median_mid_error", "n_cars_eligible",
            "n_cars_above_threshold",
            "n_invalid_range", "eligible_hours")
    for name, s in (("calibration cars", summary_cal), ("train cars", summary_tr)):
        print(name)
        for c in s:
            print("  ", c, {k: round(s[c][k], 4) if isinstance(s[c][k], float) else s[c][k] for k in keys})
    print("bootstrap 95% (calibration):", json.dumps(_clean(report["calibration_cars"]["bootstrap_95"])))
    print("sample size:", report["calibration_cars"]["sample_size"])
    print("cost:", report["cost"])
    print("decision:", report["decision"])


if __name__ == "__main__":
    main()
