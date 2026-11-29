"""T12: train the first expected-range RPM candidate and compare it with the T11 baseline and with the
system (rules + consistency checks) on the VED dev calibration cars. Spec: tasks/T12-candidate-spec-AR.md.

Development check only: protocol expected-range-rpm-v1 is a draft and no sealed final test set exists,
so the decision is 'insufficient_evidence' (§9, §11). Not read: VED test cars, Toyota, Ford, Chrysler (§8).
Injected RPM steps are synthetic faults and are reported apart from the normal-trip results (rule 5).

Usage:  python experiments/compare_expected_range.py
Output: data/processed/expected_range_comparison.json
        data/processed/expected_range_qr_<variant>.pkl  (local models, not distributed)
"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from common import PROCESSED
from measure_context_baseline import SPLIT, _clean, frames_by_car

from ai.approvals import decision_alerts
from ai.model_registry import ModelRegistry
from ai.pipeline import run_analysis
from core.analytics.injection import InjectedEvent, inject
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
from evaluation.context_baseline import ContextQuantileBaseline
from evaluation.criteria import eligible_seconds, false_alarm_comparison
from evaluation.expected_range_metrics import (
    added_alarms,
    alarm_runs,
    bootstrap_ci,
    candidate_events,
    car_stats,
    chance_from_starts,
    detection,
    dev_check_decision,
    live_events,
    sample_size,
    second_table,
    summarise,
    window_starts,
)
from evaluation.quantile_candidate import SEED, VARIANTS, QuantileCandidate

STEP_RPM, STEP_S = 600.0, 60
NO_MODELS = ModelRegistry(nbm_dir=Path("no-model-here"), nbm_drivetrain_dir=Path("no-model-here"))


def internal_split(cars: list[str]) -> tuple[list[str], list[str]]:
    order = [str(c) for c in np.random.default_rng(SEED).permutation(sorted(cars))]
    k = max(1, len(order) // 5)
    return sorted(order[k:]), sorted(order[:k])


def system_alerts(frame, name: str) -> list:
    session = NormalizedSession(frame, SessionMetadata(name, DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    return decision_alerts(run_analysis(session, NO_MODELS))


def runs_of(frame, pred) -> list[tuple[float, float]]:
    tab = second_table(frame, pred)
    ans = tab["answered"].to_numpy()
    return alarm_runs(tab["t_s"].to_numpy(), ans & ~tab["covered"].to_numpy(), ans)


def step_event(start: float) -> InjectedEvent:
    return InjectedEvent("step_jump", "rpm", start, start + STEP_S, "synthetic +600 rpm step", STEP_RPM)


def system_trip(job) -> tuple[dict, dict]:
    """The system's part for one normal trip, run in a worker: the chance share per context and the detection
    of each injected fault, both from the system run second by second on the recording up to that second, so
    no later sample changes a window's result (REV-017 and REV-018, third round)."""
    car, frame, starts, picks = job

    def alerts_of(prefix):
        return system_alerts(prefix, car)
    chance, found = {}, {}
    windows = [st for st in starts.values() if len(st)]
    if windows:
        lo = min(float(st.min()) for st in windows)
        hi = max(float(st.max()) for st in windows) + STEP_S - 1
        events = live_events(frame, alerts_of, lo, hi)
        chance = {c: chance_from_starts(events, st, STEP_S) for c, st in starts.items()}
    for c, start in picks.items():
        end = start + STEP_S - 1
        found[c] = detection(live_events(inject(frame, [step_event(start)]), alerts_of, start, end,
                                         first_only=True), start, end)
    return chance, found


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    t_start = time.perf_counter()
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    train = frames_by_car(split["kept_trips"]["train"])
    calib = frames_by_car(split["kept_trips"]["calibration"])
    assert not set(train) & set(calib)
    fit_cars, val_cars = internal_split(list(train))
    all_train = [f for fs in train.values() for f in fs]

    systems = {"baseline": ContextQuantileBaseline.fit(all_train)}
    selection = {}
    for v in VARIANTS:
        chosen = QuantileCandidate.select_iterations(v, [f for c in fit_cars for f in train[c]],
                                                     [f for c in val_cars for f in train[c]])
        selection[v] = {str(q): n for q, n in chosen.items()}
        systems[v] = QuantileCandidate(v).fit(all_train, chosen)
        (PROCESSED / f"expected_range_qr_{v}.pkl").write_bytes(pickle.dumps(systems[v]))
        print(f"{v}: trees {selection[v]} ({time.perf_counter() - t_start:.0f} s)")

    preds = {name: {car: [m.predict(f) for f in fs] for car, fs in calib.items()} for name, m in systems.items()}
    stats = {name: {car: car_stats([second_table(f, p) for f, p in zip(calib[car], preds[name][car])])
                    for car in calib} for name in systems}
    summary = {name: summarise(s) for name, s in stats.items()}
    train_m1 = {name: summarise({car: car_stats([second_table(f, m.predict(f)) for f in fs])
                                 for car, fs in train.items()}) for name, m in systems.items()}

    rates = {name: {c: summary[name][c]["false_alarms_per_hour"] for c in ("all", "stationary", "moving")}
             for name in systems}
    per_car = {}
    for name in VARIANTS:
        diff = {k: {"better": 0, "worse": 0, "same": 0} for k in ("M1", "false_alarms_per_hour")}
        for car in calib:
            b, c = summarise({car: stats["baseline"][car]})["all"], summarise({car: stats[name][car]})["all"]
            for k, sign in (("M1", 1), ("false_alarms_per_hour", -1)):
                d = sign * (c[k] - b[k])
                diff[k]["better" if d > 0 else "worse" if d < 0 else "same"] += 1
        per_car[name] = diff

    # ---- the system with and without the candidate --------------------------------------
    rng = np.random.default_rng(SEED)
    normal = {"system": 0, **{f"added_by_{n}": 0 for n in systems}}
    synthetic = {c: {"events": 0, **{k: {"detected": 0, "delays_s": []} for k in
                                     ("system", *systems, *(f"system+{n}" for n in systems))}}
                 for c in ("moving", "stationary")}
    hours = sum(int(eligible_seconds(f).sum()) for fs in calib.values() for f in fs) / 3600
    # chance = for each trip, the share of its pickable windows that would count a detection from the alarms a
    # system raised alone on the normal trip; the same windows and the same detection rule (REV-018)
    chance = {c: {k: 0.0 for k in ("system", *systems)} for c in ("moving", "stationary")}
    jobs, candidate_found = [], []
    for car, frames in calib.items():
        for i, f in enumerate(frames):
            sys_alerts = system_alerts(f, car)
            spans = [(a.t_start_s, a.t_end_s) for a in sys_alerts]
            normal["system"] += len(sys_alerts)
            starts = window_starts(f, STEP_S)
            for n in systems:
                runs = runs_of(f, preds[n][car][i])
                normal[f"added_by_{n}"] += len(added_alarms(runs, spans))
                for c, st in starts.items():
                    chance[c][n] += chance_from_starts(candidate_events(runs), st, STEP_S)
            picks = {}
            for c, st in starts.items():
                if not len(st):
                    continue
                start = float(st[int(rng.integers(len(st)))])
                picks[c] = start
                g = inject(f, [step_event(start)])
                candidate_found.append({n: detection(candidate_events(runs_of(g, m.predict(g))), start,
                                                     start + STEP_S - 1) for n, m in systems.items()})
            jobs.append((car, f, starts, picks))
    with Pool() as pool:
        system_parts = pool.map(system_trip, jobs, chunksize=1)
    candidate_found = iter(candidate_found)
    for sys_chance, sys_found in system_parts:
        for c, share in sys_chance.items():
            chance[c]["system"] += share
        for c, hit in sys_found.items():
            found = {"system": hit, **next(candidate_found)}
            for n in systems:
                both = [d for d in (found["system"], found[n]) if d[0]]
                found[f"system+{n}"] = (True, min(d[1] for d in both)) if both else (False, None)
            synthetic[c]["events"] += 1
            for k, (detected, delay) in found.items():
                if detected:
                    synthetic[c][k]["detected"] += 1
                    synthetic[c][k]["delays_s"].append(delay)
    for c, block in synthetic.items():
        for v in block.values():
            if isinstance(v, dict):
                n_ev = block["events"]
                v["share"] = v["detected"] / n_ev if n_ev else None
                v["median_delay_s"] = float(np.median(v["delays_s"])) if v["delays_s"] else None
                del v["delays_s"]
        block["chance_hits_expected"] = chance[c]    # same windows and rule as the detections

    cost = {}
    minute = calib[next(iter(calib))][0].iloc[:60]
    for n, m in systems.items():
        t0 = time.perf_counter()
        for _ in range(50):
            m.predict(minute)
        size = (PROCESSED / f"expected_range_qr_{n}.pkl").stat().st_size if n in VARIANTS else None
        cost[n] = {"predict_ms_per_recording_minute": (time.perf_counter() - t0) / 50 * 1000, "model_bytes": size}

    report = {
        "experiment": "T12 first expected-range candidate, development check",
        "protocol": "expected-range-rpm-v1 (draft, not frozen)",
        "split_sha256": hashlib.sha256(SPLIT.read_bytes()).hexdigest(),
        "cars": {"train": len(train), "internal_fit": len(fit_cars), "internal_validation": len(val_cars),
                 "calibration": len(calib)},
        "candidates": {n: systems[n].meta for n in VARIANTS},
        "tree_selection": selection,
        "calibration_cars": {n: {"summary": summary[n], "bootstrap_95": bootstrap_ci(stats[n])} for n in systems},
        "sample_size": sample_size(stats["baseline"]),
        "train_validation_gap_M1": {n: {c: train_m1[n][c]["M1"] - summary[n][c]["M1"] for c in summary[n]}
                                    for n in systems},
        "false_alarm_rule_vs_baseline": {n: dict(zip(("passes", "reasons"), false_alarm_comparison(
            rates["baseline"], rates[n]))) for n in VARIANTS},
        "per_car_vs_baseline": per_car,
        "system_normal_trips": {"eligible_hours": hours, "alerts": normal,
                                "alerts_per_hour": {k: v / hours for k, v in normal.items()}},
        "synthetic_rpm_step_faults": synthetic,
        "cost": cost,
        "decision": {n: dev_check_decision(summary[n], frozen=False, final_test_available=False) for n in VARIANTS},
        "runtime_s": time.perf_counter() - t_start,
    }
    out = PROCESSED / "expected_range_comparison.json"
    out.write_text(json.dumps(_clean(report), indent=1), encoding="utf-8")
    keys = ("M1", "M2", "M3", "abstention", "false_alarms_per_hour", "median_mid_error", "car_coverage_std")
    for n in systems:
        print(n)
        for c in ("all", "stationary", "moving"):
            print("  ", c, {k: round(summary[n][c][k], 4) for k in keys})
    print(json.dumps(_clean({k: report[k] for k in ("train_validation_gap_M1", "false_alarm_rule_vs_baseline",
                                                    "per_car_vs_baseline", "system_normal_trips",
                                                    "synthetic_rpm_step_faults", "cost", "runtime_s")}), indent=1))


if __name__ == "__main__":
    main()
