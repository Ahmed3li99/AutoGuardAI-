import numpy as np
import pandas as pd
import pytest

from core.analytics.motion import motion_label
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def session(speeds, times=None, basis=TimeBasis.RELATIVE_RECORDED):
    if times is None:
        times = np.arange(len(speeds)) * 2.5
    return NormalizedSession(pd.DataFrame({"t_s": times, "speed_kmh": speeds}),
                             SessionMetadata("test", DataOrigin.RECORDED, basis))


@pytest.mark.parametrize(("speeds", "expected"), [
    ([0, 0, 0], "Stationary"),
    ([10, 20, 30], "Moving"),
    ([1, 1, 1], "Moving"),
    ([0, 0, 20, 20], "Mixed motion"),
    ([0, 10, 0], "Unknown"),
    ([0, np.nan, 0], "Unknown"),
    ([0, -1, 0], "Unknown"),
    ([0, 256, 0], "Unknown"),
])
def test_motion_from_measured_speed(speeds, expected):
    assert motion_label(session(speeds), "en") == expected


def test_missing_speed_is_not_stationary():
    s = session([0, 0, 0])
    s.data = s.data.drop(columns="speed_kmh")
    assert motion_label(s, "en") == "Unknown"


@pytest.mark.parametrize("times", [[0, 1, 2], [0, 1, 10], [0, 0, 5], [0, np.nan, 5]])
def test_insufficient_or_invalid_time_is_unknown(times):
    assert motion_label(session([0, 0, 0], times), "en") == "Unknown"


def test_synthetic_playback_clock_is_unknown():
    assert motion_label(session([0, 0, 0], basis=TimeBasis.SYNTHETIC_CLOCK), "en") == "Unknown"


def test_arabic_stationary_does_not_claim_idle():
    assert motion_label(session([0, 0, 0]), "ar") == "متوقفة"

