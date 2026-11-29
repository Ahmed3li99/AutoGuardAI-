"""Operating context per second and per interval (plan layer 5; tasks/T7-context-spec-AR.md).

A context is a label of the driving situation, not a diagnosis. Each 1 Hz second is one of:
engine_off, idle, raised_rpm_stationary, moving or unknown. Zero speed alone never means idling:
without a valid RPM in the same second the context is unknown (AGENTS.md item 3). The same function
serves the analysis and the evaluation (rule 5: one preparation for training, runtime and evaluation).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.schema import CANONICAL_FIELDS, TIME_COL

CONTEXT_VERSION = "context-v1"
CONTEXTS = ("engine_off", "idle", "raised_rpm_stationary", "moving", "unknown")
RUNNING = ("idle", "raised_rpm_stationary", "moving")
STATIONARY_RUNNING = ("idle", "raised_rpm_stationary")       # the protocol's "stationary, engine running"
RUNNING_RPM = 300.0          # below this the engine is treated as off (protocol §4)
RAISED_IDLE_RPM = 1200       # rpm above which a stationary car is labelled raised_rpm_stationary
MAX_GAP_S = 5.0              # a longer jump in time makes the next second unknown


def _signal(df: pd.DataFrame, name: str) -> pd.Series:
    if name not in df:
        return pd.Series(np.nan, index=df.index, dtype=float)
    return pd.to_numeric(df[name], errors="coerce")


def context_per_second(df: pd.DataFrame, raised_rpm: float = RAISED_IDLE_RPM) -> pd.DataFrame:
    """DataFrame with columns t_s, context, reason (reason is empty unless the context is unknown)."""
    speed, rpm = _signal(df, "speed_kmh"), _signal(df, "rpm")
    t = pd.to_numeric(df[TIME_COL], errors="coerce") if TIME_COL in df else pd.Series(np.nan, index=df.index)
    s_spec, r_spec = CANONICAL_FIELDS["speed_kmh"], CANONICAL_FIELDS["rpm"]
    gap = t.diff() > MAX_GAP_S

    reason = pd.Series("", index=df.index, dtype=object)
    checks = [   # first matching reason wins
        (speed.isna(), "speed missing"),
        ((speed < s_spec.valid_min) | (speed > s_spec.valid_max), "speed out of range"),
        (rpm.isna(), "rpm missing"),
        ((rpm < r_spec.valid_min) | (rpm > r_spec.valid_max), "rpm out of range"),
        (gap, "gap"),
    ]
    for mask, text in checks:
        reason = reason.mask((reason == "") & mask.fillna(False), text)

    stationary = speed <= 0
    context = np.select(
        [reason != "", stationary & (rpm < RUNNING_RPM), stationary & (rpm <= raised_rpm), stationary, speed > 0],
        ["unknown", "engine_off", "idle", "raised_rpm_stationary", "moving"],
        default="unknown")
    return pd.DataFrame({TIME_COL: t, "context": context, "reason": reason}, index=df.index)


def context_intervals(df: pd.DataFrame, raised_rpm: float = RAISED_IDLE_RPM, real_time: bool = True) -> list[dict]:
    """Consecutive seconds with the same context and reason, in time order. Short intervals are kept,
    never merged into a different neighbour. Without a real clock the duration is None."""
    ctx = context_per_second(df, raised_rpm).reset_index(drop=True)
    if ctx.empty:
        return []
    key = ctx["context"] + "|" + ctx["reason"]
    run = (key != key.shift()).cumsum()
    out = []
    for _, part in ctx.groupby(run, sort=True):
        start, end = float(part[TIME_COL].iloc[0]), float(part[TIME_COL].iloc[-1])
        out.append({"context": part["context"].iloc[0], "reason": part["reason"].iloc[0],
                    "t_start_s": start, "t_end_s": end, "n_seconds": int(len(part)),
                    "duration_s": (end - start + 1.0) if real_time else None})
    return out


def context_coverage(df: pd.DataFrame, raised_rpm: float = RAISED_IDLE_RPM) -> dict:
    """{'n_seconds', 'share' per context, 'protocol' shares, 'version'}; empty dicts when there is no data."""
    ctx = context_per_second(df, raised_rpm)
    n = int(len(ctx))
    if n == 0:
        return {"n_seconds": 0, "share": {}, "protocol": {}, "version": CONTEXT_VERSION}
    counts = ctx["context"].value_counts()
    share = {c: float(counts.get(c, 0)) / n for c in CONTEXTS}
    protocol = {"stationary_running": sum(share[c] for c in STATIONARY_RUNNING), "moving": share["moving"]}
    return {"n_seconds": n, "share": share, "protocol": protocol, "version": CONTEXT_VERSION}
