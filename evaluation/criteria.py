"""Executable form of the comparison rules in docs/evaluation/protocol-expected-range-v1.md §6.

Rates are unrounded false alerts per hour measured on the same cars and seconds for both systems.
"""
from __future__ import annotations

import math

import pandas as pd

POOLED = "all"
CONTEXTS = ("stationary", "moving")          # protocol §2: the two contexts of the claim
REQUIRED_RATES = (POOLED, *CONTEXTS)


def _valid_rate(value) -> bool:
    """A comparable false-alarm rate: a real, finite, non-negative number (not a bool or text)."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def false_alarm_comparison(baseline: dict[str, float], candidate: dict[str, float]) -> tuple[bool, list[str]]:
    """(passes, reasons). Every context: candidate <= baseline (a tie is accepted).
    Pooled ('all'): candidate < baseline (a tie fails: no benefit shown)."""
    reasons = []
    missing = sorted(set(baseline) ^ set(candidate))
    absent = [k for k in REQUIRED_RATES if k not in baseline or k not in candidate]
    if missing or absent:      # REV-005: no pass without evidence for the pooled rate and both contexts
        return False, [f"Rates must cover {list(REQUIRED_RATES)} for both systems; "
                       f"missing: {sorted(set(absent) | set(missing))}"]
    invalid = [f"{who}.{k}={v!r}" for who, rates in (("baseline", baseline), ("candidate", candidate))
               for k, v in rates.items() if not _valid_rate(v)]
    if invalid:
        return False, [f"Rates must be finite non-negative numbers; insufficient evidence: {invalid}"]
    for context in sorted(set(baseline) - {POOLED}):
        if candidate[context] > baseline[context]:
            reasons.append(f"{context}: {candidate[context]} > baseline {baseline[context]} (regression)")
    if not candidate[POOLED] < baseline[POOLED]:
        reasons.append(f"{POOLED}: {candidate[POOLED]} is not below baseline {baseline[POOLED]} (no benefit shown)")
    return not reasons, reasons


WARMUP_S = 30.0
MIN_RUNNING_RPM = 300.0


def eligible_seconds(trip, warmup_s: float = WARMUP_S):
    """Boolean mask of eligible seconds for one 1 Hz trip (columns t_s, rpm, speed_kmh), protocol §4.
    Shared by every candidate and the baseline; it never looks at any candidate's inputs."""
    # One preparation for training, runtime and evaluation (rule 5): eligibility starts from the shared
    # operating context (T7), so a missing, out-of-range or post-gap second is never eligible.
    from core.analytics.context import RUNNING, context_per_second
    ctx = context_per_second(trip)["context"]
    rpm, t = pd.to_numeric(trip["rpm"], errors="coerce"), trip["t_s"]
    return ctx.isin(RUNNING) & (rpm >= MIN_RUNNING_RPM) & (t - t.iloc[0] >= warmup_s)


def abstention_rate(eligible, answered) -> float:
    """Share of eligible seconds without an answer (REV-006). ``answered`` is aligned to the eligible
    mask by index: a second it does not list, or lists as NA/NaN/False, counts as unanswered.
    Answers outside the eligible set do not count."""
    eligible = pd.Series(eligible).fillna(False).astype(bool)
    if not isinstance(answered, pd.Series):
        if len(answered) != len(eligible):
            raise ValueError("Cannot align answers without an index: lengths differ from the eligible mask.")
        answered = pd.Series(list(answered), index=eligible.index)
    aligned = answered.reindex(eligible.index)
    given = aligned.notna() & aligned.map(lambda v: bool(v) if pd.notna(v) else False).astype(bool)
    n = int(eligible.sum())
    if n == 0:
        raise ValueError("No eligible seconds: the decision is 'insufficient evidence', not a rate.")
    return float((eligible & ~given).sum()) / n
