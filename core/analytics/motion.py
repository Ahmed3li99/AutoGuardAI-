"""Conservative session motion labels based on measured speed and recorded time.

Intervals are classified only when both endpoints have valid speed and are no
more than five seconds apart. Any uncovered interval leaves the session unknown;
this avoids treating gaps or missing measurements as stationary time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.analytics.context import MAX_GAP_S, RAISED_IDLE_RPM, RUNNING_RPM
from core.schema import CANONICAL_FIELDS, NormalizedSession, TIME_COL, TimeBasis

_MIN_DURATION_S = 5.0
_STOPPED_KMH = 0.0
COLD_COOLANT_C = 40.0
WARM_COOLANT_C = 80.0

_LABELS = {
    "unknown": ("غير معروف", "Unknown"),
    "stationary": ("متوقفة", "Stationary"),
    "moving": ("متحركة", "Moving"),
    "mixed": ("توقف وحركة", "Mixed motion"),
}


def motion_label(session: NormalizedSession, language: str) -> str:
    """Describe observed motion, or return Unknown if coverage is insufficient.

    At least three valid samples spanning five seconds are required. Mixed
    endpoint intervals are transitions and are not counted as either state.
    """
    def label(key: str) -> str:
        return _LABELS[key][0 if language == "ar" else 1]

    data = session.data
    if (session.meta.time_basis == TimeBasis.SYNTHETIC_CLOCK
            or TIME_COL not in data or "speed_kmh" not in data or len(data) < 3):
        return label("unknown")
    times = pd.to_numeric(data[TIME_COL], errors="coerce").to_numpy(dtype=float)
    speeds = pd.to_numeric(data["speed_kmh"], errors="coerce").to_numpy(dtype=float)
    if (not np.isfinite(times).all() or not np.isfinite(speeds).all()
            or ((speeds < 0) | (speeds > 255)).any()):
        return label("unknown")
    dt = np.diff(times)
    if (dt <= 0).any() or (dt > MAX_GAP_S).any() or times[-1] - times[0] < _MIN_DURATION_S:
        return label("unknown")
    stopped = speeds <= _STOPPED_KMH
    has_stopped = bool(np.any(stopped[:-1] & stopped[1:]))
    has_moving = bool(np.any(~stopped[:-1] & ~stopped[1:]))
    if has_stopped and has_moving:
        return label("mixed")
    if has_stopped and stopped.all():
        return label("stationary")
    if has_moving and (~stopped).all():
        return label("moving")
    return label("unknown")


def observed_context(session: NormalizedSession) -> dict[str, float] | None:
    """Sum elapsed intervals by measured context, without carrying values over gaps.

    Motion takes evidence from speed alone. Engine state needs RPM and thermal state
    also needs coolant temperature. Transition and unavailable time is unclassified.
    Thermal thresholds describe the recording and are independent of fault limits.
    """
    data = session.data
    if session.meta.time_basis == TimeBasis.SYNTHETIC_CLOCK or TIME_COL not in data or len(data) < 2:
        return None
    times = pd.to_numeric(data[TIME_COL], errors="coerce").to_numpy(dtype=float)
    steps = np.diff(times)
    if not np.isfinite(times).all() or (steps < 0).any() or times[-1] <= times[0]:
        return None

    def values(name: str) -> np.ndarray:
        if name not in data:
            return np.full(len(data), np.nan)
        raw = pd.to_numeric(data[name], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        spec = CANONICAL_FIELDS[name]
        return np.where((raw >= spec.valid_min) & (raw <= spec.valid_max), raw, np.nan)

    def elapsed(mask: np.ndarray) -> float:
        return float(steps[(steps <= MAX_GAP_S) & mask[:-1] & mask[1:]].sum())

    speed, rpm, coolant = values("speed_kmh"), values("rpm"), values("coolant_temp_c")
    stopped, moving = speed == 0, speed > 0
    running = rpm >= RUNNING_RPM
    cold = coolant < COLD_COOLANT_C
    warm = coolant >= WARM_COOLANT_C
    warming = (coolant >= COLD_COOLANT_C) & ~warm
    stationary, driving = elapsed(stopped), elapsed(moving)
    moving_intervals = (steps <= MAX_GAP_S) & moving[:-1] & moving[1:]
    cold_s, warming_s, warm_s = elapsed(running & cold), elapsed(running & warming), elapsed(running & warm)
    running_s = elapsed(running)
    return {
        "stationary_s": stationary, "driving_s": driving,
        "motion_unknown_s": max(0.0, float(steps.sum()) - stationary - driving),
        "stationary_running_s": elapsed(stopped & running),
        "idle_s": elapsed(stopped & running & (rpm <= RAISED_IDLE_RPM)),
        "stationary_raised_rpm_s": elapsed(stopped & (rpm > RAISED_IDLE_RPM)),
        "stationary_engine_off_s": elapsed(stopped & (rpm < RUNNING_RPM)),
        "cold_s": cold_s, "warming_s": warming_s, "warm_s": warm_s,
        "running_thermal_unknown_s": max(0.0, running_s - cold_s - warming_s - warm_s),
        "moving_distance_km": float((steps[moving_intervals] *
                                     (speed[:-1][moving_intervals] + speed[1:][moving_intervals]) / 2).sum() / 3600),
    }

