"""Measures of protocol expected-range-rpm-v1 §5-§6 for any expected-range candidate (T11).

Every candidate and the baseline share the same eligible seconds (§4, evaluation.criteria.eligible_seconds)
and the same contexts (core.analytics.context). Rules and their worked examples:
tasks/T11-baseline-spec-AR.md and tests/test_context_baseline.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.analytics.context import STATIONARY_RUNNING, context_per_second
from core.schema import TIME_COL
from evaluation.criteria import eligible_seconds

CONTEXTS = ("all", "stationary", "moving")
WIDTH_LIMIT = {"moving": 1200.0, "stationary": 500.0}     # §5 M3
CAR_COVERAGE_MIN = 0.85                                    # §5 M2
ALARM_MIN_S, ALARM_MERGE_S = 10, 20                        # §6
BOOTSTRAP_N, BOOTSTRAP_SEED = 2000, 20261127               # §4
GATE = 0.90
MIN_TEST_CARS, MIN_CAR_HOURS = 60, 1.0                     # §6 sample size
MIN_STATIONARY_CARS, MIN_STATIONARY_S = 20, 600
_SUMS = ("n_eligible", "n_answered", "n_covered", "n_narrow", "alarms", "n_invalid_range")


def second_table(trip: pd.DataFrame, pred: pd.DataFrame) -> pd.DataFrame:
    """Per second: context, eligible, answered, covered, narrow and |rpm - range midpoint|.
    A range with a missing edge or a lower edge above the upper one is no answer (REV-014): it counts
    as abstention, earns no coverage or width credit, and is counted in ``invalid_range``."""
    eligible = eligible_seconds(trip).to_numpy(dtype=bool)
    ctx = context_per_second(trip)["context"].to_numpy()
    context = np.where(np.isin(ctx, STATIONARY_RUNNING), "stationary",
                       np.where(ctx == "moving", "moving", "none")).astype(object)
    rpm = pd.to_numeric(trip["rpm"], errors="coerce").to_numpy(dtype=float)
    pred = pred.reindex(trip.index)
    lo, hi = pred["lo"].to_numpy(dtype=float), pred["hi"].to_numpy(dtype=float)
    both = np.isfinite(lo) & np.isfinite(hi)
    with np.errstate(invalid="ignore"):
        valid_range = both & (hi >= lo)
    answered = eligible & valid_range
    invalid_range = eligible & both & ~valid_range
    with np.errstate(invalid="ignore"):
        covered = answered & (rpm >= lo) & (rpm <= hi)
        limit = np.where(context == "moving", WIDTH_LIMIT["moving"], WIDTH_LIMIT["stationary"])
        narrow = answered & (hi - lo <= limit)
        err = np.where(answered, np.abs(rpm - (lo + hi) / 2), np.nan)
    return pd.DataFrame({TIME_COL: pd.to_numeric(trip[TIME_COL], errors="coerce").to_numpy(dtype=float),
                         "context": context, "eligible": eligible, "answered": answered, "covered": covered,
                         "narrow": narrow, "invalid_range": invalid_range, "abs_mid_err": err}, index=trip.index)


def alarm_runs(t: np.ndarray, outside: np.ndarray, valid: np.ndarray) -> list[tuple[float, float]]:
    """(t_start, t_end) of alarms: >= 10 consecutive seconds outside the range, merged when 20 s or
    fewer lie between them. A second without evidence (``valid`` False) or a time jump ends a run."""
    flag = np.asarray(outside, dtype=bool) & np.asarray(valid, dtype=bool)
    t = np.asarray(t, dtype=float)
    runs, start = [], None
    for i in range(len(t)):
        if flag[i] and start is not None and t[i] - t[i - 1] == 1:
            continue
        if start is not None:
            runs.append((t[start], t[i - 1]))
            start = None
        if flag[i]:
            start = i
    if start is not None:
        runs.append((t[start], t[-1]))
    runs = [r for r in runs if r[1] - r[0] + 1 >= ALARM_MIN_S]
    merged: list[tuple[float, float]] = []
    for r in runs:
        if merged and r[0] - merged[-1][1] - 1 <= ALARM_MERGE_S:
            merged[-1] = (merged[-1][0], r[1])
        else:
            merged.append(r)
    return merged


def car_stats(tables: list[pd.DataFrame]) -> dict[str, dict]:
    """Sums for one car over its trips, per context: counts, alarms and the midpoint errors."""
    out = {c: {**{k: 0 for k in _SUMS}, "abs_err": []} for c in CONTEXTS}
    for tab in tables:
        t = tab[TIME_COL].to_numpy()
        runs = alarm_runs(t, tab["answered"].to_numpy() & ~tab["covered"].to_numpy(), tab["answered"].to_numpy())
        start_ctx = [tab["context"].to_numpy()[np.flatnonzero(t == r[0])[0]] for r in runs]
        for c in CONTEXTS:
            m = np.ones(len(tab), bool) if c == "all" else (tab["context"].to_numpy() == c)
            s = out[c]
            s["n_eligible"] += int((tab["eligible"].to_numpy() & m).sum())
            s["n_answered"] += int((tab["answered"].to_numpy() & m).sum())
            s["n_covered"] += int((tab["covered"].to_numpy() & m).sum())
            s["n_narrow"] += int((tab["narrow"].to_numpy() & m).sum())
            s["n_invalid_range"] += int((tab["invalid_range"].to_numpy() & m).sum())
            s["alarms"] += len(runs) if c == "all" else sum(x == c for x in start_ctx)
            s["abs_err"].append(tab["abs_mid_err"].to_numpy()[tab["answered"].to_numpy() & m])
    for c in CONTEXTS:
        out[c]["abs_err"] = np.concatenate(out[c]["abs_err"]) if out[c]["abs_err"] else np.array([])
    return out


def _ratio(a, b):
    return float(a) / float(b) if b else float("nan")


def _car_passes(s: dict) -> bool:
    """M2 for one car: its own coverage above 0.85. A car the candidate never answered fails (REV-015)."""
    return bool(s["n_answered"]) and s["n_covered"] / s["n_answered"] > CAR_COVERAGE_MIN


def summarise(stats_by_car: dict[str, dict]) -> dict[str, dict]:
    """M2's denominator is every car with eligible seconds in the context, the same for every candidate
    (REV-015). A car without eligible seconds there is outside it and counted in n_cars_no_eligible."""
    out = {}
    for c in CONTEXTS:
        cars = [s[c] for s in stats_by_car.values()]
        tot = {k: sum(s[k] for s in cars) for k in _SUMS}
        eligible_cars = [s for s in cars if s["n_eligible"]]
        per_car = [_ratio(s["n_covered"], s["n_answered"]) for s in cars if s["n_answered"]]
        above = sum(_car_passes(s) for s in eligible_cars)
        errs = np.concatenate([s["abs_err"] for s in cars]) if cars else np.array([])
        hours = tot["n_eligible"] / 3600
        out[c] = {
            "M1": _ratio(tot["n_covered"], tot["n_answered"]),
            "M2": _ratio(above, len(eligible_cars)),
            "M3": _ratio(tot["n_narrow"], tot["n_answered"]),
            "abstention": 1 - _ratio(tot["n_answered"], tot["n_eligible"]) if tot["n_eligible"] else float("nan"),
            "false_alarms_per_hour": _ratio(tot["alarms"], hours),
            "median_mid_error": float(np.median(errs)) if len(errs) else float("nan"),
            "car_coverage_std": float(np.std(per_car)) if per_car else float("nan"),
            "n_cars_eligible": len(eligible_cars), "n_cars_answered": sum(1 for s in eligible_cars if s["n_answered"]),
            "n_cars_above_threshold": int(above), "n_cars_no_eligible": len(cars) - len(eligible_cars),
            "eligible_hours": hours,
            **{k: int(v) for k, v in tot.items()},
        }
    return out


def bootstrap_ci(stats_by_car: dict[str, dict], n: int = BOOTSTRAP_N, seed: int = BOOTSTRAP_SEED) -> dict:
    """95% intervals (percentiles 2.5 and 97.5) from resampling whole cars with replacement."""
    names = sorted(stats_by_car)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(names), size=(n, len(names)))
    out = {}
    for c in CONTEXTS:
        a = {k: np.array([stats_by_car[x][c][k] for x in names], dtype=float) for k in _SUMS}
        s = {k: v[idx].sum(axis=1) for k, v in a.items()}
        with np.errstate(invalid="ignore", divide="ignore"):
            cov_car = np.where(a["n_answered"] > 0, a["n_covered"] / np.maximum(a["n_answered"], 1), np.nan)
            # REV-015: the same denominator as summarise, every car with eligible seconds
            good, has = ((a["n_answered"] > 0) & (cov_car > CAR_COVERAGE_MIN))[idx], (a["n_eligible"] > 0)[idx]
            values = {"M1": s["n_covered"] / s["n_answered"], "M2": (good & has).sum(1) / has.sum(1),
                      "M3": s["n_narrow"] / s["n_answered"], "abstention": 1 - s["n_answered"] / s["n_eligible"],
                      "false_alarms_per_hour": s["alarms"] / (s["n_eligible"] / 3600)}
        out[c] = {m: [float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))]
                  if np.isfinite(v).any() else [float("nan")] * 2 for m, v in values.items()}
    return out


def sample_size(stats_by_car: dict[str, dict]) -> dict:
    """§6: cars with >= 1 eligible hour, and cars with >= 10 eligible stationary minutes."""
    hours = sum(s["all"]["n_eligible"] >= MIN_CAR_HOURS * 3600 for s in stats_by_car.values())
    still = sum(s["stationary"]["n_eligible"] >= MIN_STATIONARY_S for s in stats_by_car.values())
    return {"cars_with_1h": int(hours), "cars_with_10min_stationary": int(still),
            "enough": hours >= MIN_TEST_CARS and still >= MIN_STATIONARY_CARS}


def dev_check_decision(summary: dict, frozen: bool, final_test_available: bool) -> dict:
    """Decision for a development check. Without a frozen protocol and a sealed final test set the
    highest possible decision is 'insufficient_evidence' (§9, §11), whatever the numbers."""
    reasons = ["development cars only: this is not the final evaluation"]
    if not frozen:
        reasons.append("protocol expected-range-rpm-v1 is a draft, not frozen (§11)")
    if not final_test_available:
        reasons.append("no sealed final test set exists (§9)")
    preview = {c: {m: bool(np.isfinite(summary[c][m]) and summary[c][m] > GATE)
                   for m in ("M1", "M2", "M3") if m in summary.get(c, {})} for c in CONTEXTS if c in summary}
    return {"decision": "insufficient_evidence", "reasons": reasons, "gate_preview": preview}


def added_alarms(runs: list[tuple[float, float]], system: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Candidate alarms that overlap no system alert in time: what the candidate adds (T12)."""
    return [r for r in runs if not any(r[0] <= s[1] and s[0] <= r[1] for s in system)]


CONFIRM_LAG_S = ALARM_MIN_S - 1        # an alarm is known at its 10th consecutive outside second (REV-017)


def candidate_events(runs: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """(onset, confirmed) for each alarm run: the onset is the first outside second, kept to document the
    deviation; the alarm can only be acted on once it is confirmed."""
    return [(r[0], r[0] + CONFIRM_LAG_S) for r in runs]


def detection(events: list[tuple[float, float]], start: float, end: float) -> tuple[bool, float | None]:
    """Whether an alarm that began inside [start, end] was CONFIRMED by ``end``, and the delay from start
    to that confirmation (REV-017). An alarm that began before the window is no evidence of this event."""
    hits = [c for o, c in events if start <= o and c <= end]
    if not hits:
        return False, None
    return True, min(hits) - start


def live_events(frame: pd.DataFrame, alerts_of, lo: float, hi: float,
                first_only: bool = False) -> list[tuple[float, float]]:
    """(onset, first second shown) for every alert the system shows when it is run, second by second from
    ``lo`` to ``hi``, on the recording up to that second (REV-017, third round). Only alerts that begin at or
    after ``lo`` are kept. Each result uses no sample after the second it reports, so appending samples cannot
    change it: an alert shown at 119 counts even if a later, stronger one replaces it on the whole recording.
    ``first_only`` stops at the first second that shows any such alert."""
    t = pd.to_numeric(frame[TIME_COL], errors="coerce").to_numpy(dtype=float)
    seen: dict[tuple, float] = {}
    for i in np.flatnonzero((t >= lo) & (t <= hi)):
        for a in alerts_of(frame.iloc[:i + 1]):
            if a.t_start_s >= lo:
                seen.setdefault((a.detector, float(a.t_start_s)), float(t[i]))
        if first_only and seen:
            break
    return sorted((onset, shown) for (_, onset), shown in seen.items())


def window_starts(trip: pd.DataFrame, length: int) -> dict[str, np.ndarray]:
    """Per context, every start time of a ``length``-second window whose seconds are all eligible, all in that
    context and without a time gap: the windows the synthetic-fault experiment can pick from."""
    ctx = context_per_second(trip)["context"].to_numpy()
    kind = np.where(np.isin(ctx, STATIONARY_RUNNING), "stationary", np.where(ctx == "moving", "moving", ""))
    ok = eligible_seconds(trip).to_numpy(dtype=bool)
    t = pd.to_numeric(trip[TIME_COL], errors="coerce").to_numpy(dtype=float)
    out = {}
    for c in ("moving", "stationary"):
        if len(t) < length:
            out[c] = np.array([])
            continue
        good = ok & (kind == c)
        full = np.convolve(good.astype(int), np.ones(length, int), mode="valid") == length
        span = t[length - 1:] - t[:len(t) - length + 1] == length - 1
        out[c] = t[:len(t) - length + 1][full & span]
    return out


def chance_from_starts(events: list[tuple[float, float]], starts: np.ndarray, length: int) -> float:
    """Detections expected by chance in ONE window picked uniformly from ``starts`` (as the experiment does):
    the share of those windows that would count a detection, i.e. hold at least one alarm with its onset at or
    after the window start and its confirmation by the last second (REV-018). A window with two alarms is one
    detection, as ``detection`` counts it."""
    starts = np.asarray(starts, dtype=float)
    if not len(starts):
        return 0.0
    hit = np.zeros(len(starts), dtype=bool)
    for o, c in events:
        hit |= (starts <= o) & (c <= starts + length - 1)
    return float(hit.mean())
