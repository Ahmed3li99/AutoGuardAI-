"""Conservative session motion labels based on measured speed and recorded time.

Intervals are classified only when both endpoints have valid speed and are no
more than five seconds apart. Any uncovered interval leaves the session unknown;
this avoids treating gaps or missing measurements as stationary time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.schema import NormalizedSession, TIME_COL, TimeBasis

_MAX_GAP_S = 5.0
_MIN_DURATION_S = 5.0
_STOPPED_KMH = 0.0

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
    if (dt <= 0).any() or (dt > _MAX_GAP_S).any() or times[-1] - times[0] < _MIN_DURATION_S:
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

