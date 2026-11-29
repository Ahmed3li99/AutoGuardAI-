"""T7 (tasks/T7-context-spec-AR.md): operating context per second and per interval.

Plan layer 5: never infer idling from zero speed alone; a missing reading is "unknown", not zero.
"""
import numpy as np
import pandas as pd
import pytest

from core.analytics.context import CONTEXTS, RAISED_IDLE_RPM, context_coverage, context_intervals, context_per_second


def _reference_session():
    """Engine off, idle, raised RPM while stopped, driving, missing speed, then a 10 s gap."""
    rows = []
    t = 0.0
    for n, speed, rpm in ((20, 0.0, 0.0), (30, 0.0, 800.0), (20, 0.0, 1600.0), (40, 45.0, 2100.0),
                          (10, np.nan, 900.0)):
        for _ in range(n):
            rows.append((t, speed, rpm))
            t += 1.0
    t += 10.0                                              # recording gap
    for _ in range(15):
        rows.append((t, 30.0, 1800.0))
        t += 1.0
    return pd.DataFrame(rows, columns=["t_s", "speed_kmh", "rpm"])


def test_every_second_gets_its_expected_context_and_reason():
    ctx = context_per_second(_reference_session())
    assert list(ctx["context"][:20].unique()) == ["engine_off"]
    assert list(ctx["context"][20:50].unique()) == ["idle"]
    assert list(ctx["context"][50:70].unique()) == ["raised_rpm_stationary"]
    assert list(ctx["context"][70:110].unique()) == ["moving"]
    assert list(ctx["context"][110:120].unique()) == ["unknown"]
    assert set(ctx["reason"][110:120]) == {"speed missing"}
    assert ctx["context"].iloc[120] == "unknown" and ctx["reason"].iloc[120] == "gap"     # first second after a gap
    assert list(ctx["context"][121:].unique()) == ["moving"]
    assert set(ctx["context"]) <= set(CONTEXTS)


def test_zero_speed_without_rpm_is_not_idle():
    df = pd.DataFrame({"t_s": np.arange(10.0), "speed_kmh": 0.0, "rpm": np.nan})
    ctx = context_per_second(df)
    assert set(ctx["context"]) == {"unknown"} and set(ctx["reason"]) == {"rpm missing"}


def test_rpm_without_speed_is_neither_moving_nor_idle():
    df = pd.DataFrame({"t_s": np.arange(10.0), "rpm": 800.0})            # no speed column at all
    ctx = context_per_second(df)
    assert set(ctx["context"]) == {"unknown"} and set(ctx["reason"]) == {"speed missing"}


def test_out_of_range_readings_are_unknown():
    df = pd.DataFrame({"t_s": np.arange(3.0), "speed_kmh": [-5.0, 0.0, 400.0], "rpm": [800.0, 20000.0, 900.0]})
    ctx = context_per_second(df)
    assert list(ctx["context"]) == ["unknown"] * 3
    assert list(ctx["reason"]) == ["speed out of range", "rpm out of range", "speed out of range"]


def test_raised_rpm_threshold_is_a_versioned_setting_not_a_diagnosis():
    assert RAISED_IDLE_RPM == 1200
    df = pd.DataFrame({"t_s": np.arange(2.0), "speed_kmh": 0.0, "rpm": [1200.0, 1201.0]})
    assert list(context_per_second(df)["context"]) == ["idle", "raised_rpm_stationary"]
    assert list(context_per_second(df, raised_rpm=1300)["context"]) == ["idle", "idle"]


def test_intervals_keep_short_changes_and_real_durations():
    intervals = context_intervals(_reference_session())
    assert [i["context"] for i in intervals] == ["engine_off", "idle", "raised_rpm_stationary", "moving",
                                                 "unknown", "unknown", "moving"]
    first = intervals[0]
    assert first["t_start_s"] == 0.0 and first["t_end_s"] == 19.0 and first["duration_s"] == 20.0
    assert intervals[5]["reason"] == "gap"


def test_synthetic_clock_has_contexts_but_no_real_durations():
    df = pd.DataFrame({"t_s": np.arange(5.0), "speed_kmh": 0.0, "rpm": 800.0})
    intervals = context_intervals(df, real_time=False)
    assert intervals[0]["context"] == "idle" and intervals[0]["duration_s"] is None


def test_coverage_sums_to_one_with_a_known_denominator():
    cov = context_coverage(_reference_session())
    assert cov["n_seconds"] == 135
    assert sum(cov["share"].values()) == pytest.approx(1.0)
    assert cov["share"]["unknown"] == pytest.approx(11 / 135)
    assert cov["protocol"]["stationary_running"] == pytest.approx(50 / 135)    # idle + raised RPM
    assert cov["protocol"]["moving"] == pytest.approx(54 / 135)


def test_empty_session_is_insufficient_evidence():
    cov = context_coverage(pd.DataFrame({"t_s": [], "speed_kmh": [], "rpm": []}))
    assert cov["n_seconds"] == 0 and cov["share"] == {} and cov["protocol"] == {}


def test_evaluation_eligibility_matches_the_shared_context():
    # rule 5: one preparation for training, runtime and evaluation
    from evaluation.criteria import eligible_seconds
    df = _reference_session()
    ctx = context_per_second(df)
    eligible = eligible_seconds(df)
    running = ctx["context"].isin(["idle", "raised_rpm_stationary", "moving"])
    assert not (eligible & ~running).any()            # every eligible second has a running-engine context


def test_real_idle_sample_is_mostly_stationary():
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    from core.preprocessing.resample import resample_1hz
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_idle3.csv").read_session()
    df, _ = resample_1hz(session.data, session.signals)
    cov = context_coverage(df)
    stationary = cov["share"].get("idle", 0) + cov["share"].get("raised_rpm_stationary", 0)
    assert stationary > 0.8, cov["share"]
