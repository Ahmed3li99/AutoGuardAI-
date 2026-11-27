"""Executable form of the comparison rules in docs/evaluation/protocol-expected-range-v1.md §6.

Rates are unrounded false alerts per hour measured on the same cars and seconds for both systems.
"""
from __future__ import annotations

POOLED = "all"


def false_alarm_comparison(baseline: dict[str, float], candidate: dict[str, float]) -> tuple[bool, list[str]]:
    """(passes, reasons). Every context: candidate <= baseline (a tie is accepted).
    Pooled ('all'): candidate < baseline (a tie fails: no benefit shown)."""
    reasons = []
    missing = sorted(set(baseline) ^ set(candidate))
    if POOLED not in baseline or missing:
        return False, [f"Rates must cover the same contexts including '{POOLED}'; mismatch: {missing or [POOLED]}"]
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
    rpm, speed, t = trip["rpm"], trip["speed_kmh"], trip["t_s"]
    return rpm.notna() & speed.notna() & (rpm >= MIN_RUNNING_RPM) & (t - t.iloc[0] >= warmup_s)


def abstention_rate(eligible, answered) -> float:
    """Share of eligible seconds without an answer. Answers outside the eligible set do not count."""
    n = int(eligible.sum())
    if n == 0:
        raise ValueError("No eligible seconds: the decision is 'insufficient evidence', not a rate.")
    return float((eligible & ~answered).sum()) / n
