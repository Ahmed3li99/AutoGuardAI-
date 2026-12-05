"""T12 tuning on the calibration cars only (owner's decision of 4 Dec 2026, PROJECT_STATE §8 item 3; REV-015).

What is tuned: a fixed widening of the range edges per context (stationary, moving), the same idea as conformal
quantile regression. The trained models are not touched. Optionally, as a separately named variant, the alarm's
minimum length (the owner allowed it; REV-015 asks the comparison to keep the §6 definition, so the main frozen
setting keeps 10 s and the baseline is always scored with the same alarm length as the candidate).

The selection rule is fixed before any result is seen (``choose``): among settings whose false alarms per hour are
not above the baseline's in either context and whose M1 is at least the gate, take the highest M3; ties go to the
smaller widening. If nothing qualifies, nothing is chosen.
"""
from __future__ import annotations

from contextlib import contextmanager

import numpy as np
import pandas as pd

from evaluation import expected_range_metrics as erm

GATE_M1 = erm.GATE


def widen_table(base: pd.DataFrame, rpm: np.ndarray, lo: np.ndarray, hi: np.ndarray,
                offsets: dict[str, float]) -> pd.DataFrame:
    """``base`` is a ``second_table`` (its context and eligible columns are reused); lo and hi are the model's
    edges for the same seconds. Each edge moves out by the context's offset; a missing edge stays missing and a
    second outside both contexts is not widened. The result has the columns ``car_stats`` reads."""
    if any(v < 0 for v in offsets.values()):
        raise ValueError("a widening is never negative: narrowing would be tuning the range onto the cars")
    ctx = base["context"].to_numpy()
    d = np.where(ctx == "stationary", offsets.get("stationary", 0.0),
                 np.where(ctx == "moving", offsets.get("moving", 0.0), 0.0)).astype(float)
    lo2, hi2 = lo - d, hi + d
    eligible = base["eligible"].to_numpy(dtype=bool)
    both = np.isfinite(lo2) & np.isfinite(hi2)
    with np.errstate(invalid="ignore"):
        valid = both & (hi2 >= lo2)
        answered = eligible & valid
        covered = answered & (rpm >= lo2) & (rpm <= hi2)
        limit = np.where(ctx == "moving", erm.WIDTH_LIMIT["moving"], erm.WIDTH_LIMIT["stationary"])
        narrow = answered & (hi2 - lo2 <= limit)
        err = np.where(answered, np.abs(rpm - (lo2 + hi2) / 2), np.nan)
    return pd.DataFrame({erm.TIME_COL: base[erm.TIME_COL].to_numpy(), "context": ctx, "eligible": eligible,
                         "answered": answered, "covered": covered, "narrow": narrow,
                         "invalid_range": eligible & both & ~valid, "abs_mid_err": err}, index=base.index)


@contextmanager
def alarm_length(seconds: int):
    """Score with another minimum alarm length (§6 says 10 s); always restored."""
    old = erm.ALARM_MIN_S
    erm.ALARM_MIN_S = int(seconds)
    try:
        yield
    finally:
        erm.ALARM_MIN_S = old


def admissible(cand: dict, base: dict) -> dict:
    """Which of the rule's conditions a setting meets, against the baseline scored the same way."""
    fa = {c: cand[c]["false_alarms_per_hour"] <= base[c]["false_alarms_per_hour"] for c in ("stationary", "moving")}
    return {"no_more_alarms_than_baseline": all(fa.values()), "per_context": fa,
            "M1_at_gate": cand["all"]["M1"] >= GATE_M1}


def choose(results: list[dict]) -> dict | None:
    """results: [{"offsets": {...}, "summary": summarise(...), "check": admissible(...)}]. Highest M3 among the
    admissible ones, ties to the smaller total widening; None when nothing is admissible."""
    ok = [r for r in results if r["check"]["no_more_alarms_than_baseline"] and r["check"]["M1_at_gate"]]
    if not ok:
        return None
    return max(ok, key=lambda r: (r["summary"]["all"]["M3"], -sum(r["offsets"].values())))
