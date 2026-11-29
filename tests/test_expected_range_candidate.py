"""T12 (tasks/T12-candidate-spec-AR.md): the first expected-range RPM candidate and the helpers that
compare it with the system. Synthetic frames only; the real comparison is experiments/compare_expected_range.py."""
import numpy as np
import pandas as pd
import pytest

from evaluation.expected_range_metrics import added_alarms, alarm_runs, candidate_events, detection
from evaluation.quantile_candidate import HISTORY_DELAY_S, QuantileCandidate, candidate_features


def _frame(speed, rpm):
    speed = np.asarray(speed, dtype=float)
    return pd.DataFrame({"t_s": np.arange(len(speed), dtype=float), "speed_kmh": speed,
                         "rpm": np.broadcast_to(np.asarray(rpm, dtype=float), speed.shape).copy()})


def _drive(seed, n=600):
    rng = np.random.default_rng(seed)
    speed = np.clip(np.cumsum(rng.normal(0, 2.0, n)) + 40, 0, 110)
    speed[:60] = 0.0
    rpm = np.where(speed > 0, 800 + 25 * speed, 800) + rng.normal(0, 100, n)
    return _frame(speed, rpm)


def test_speed_only_never_reads_rpm():
    f = _drive(1)
    changed = f.assign(rpm=np.random.default_rng(2).uniform(0, 7000, len(f)))
    a = candidate_features(f, "speed_only")
    pd.testing.assert_frame_equal(a, candidate_features(changed, "speed_only"))
    pd.testing.assert_frame_equal(a, candidate_features(f.drop(columns="rpm"), "speed_only"))


def test_trip_history_reads_rpm_only_after_the_delay_and_never_the_future():
    assert HISTORY_DELAY_S == 60
    f = _drive(3, 300)
    changed = f.copy()
    changed.loc[changed["t_s"] > 100, "rpm"] = 6500.0                  # recent and future rpm
    changed.loc[changed["t_s"] > 160, "speed_kmh"] = 99.0              # future speed
    a, b = candidate_features(f, "trip_history"), candidate_features(changed, "trip_history")
    pd.testing.assert_frame_equal(a[f["t_s"] <= 160], b[f["t_s"] <= 160])


def test_trip_references_on_a_worked_example():
    speed = np.r_[np.zeros(100), np.full(100, 30.0)]
    rpm = np.r_[np.full(50, 700.0), np.full(50, 900.0), np.full(100, 2000.0)]
    feats = candidate_features(_frame(speed, rpm), "trip_history")
    assert feats.loc[110, "idle_rpm_ref"] == pytest.approx((50 * 700 + 900) / 51)    # seconds t <= 50
    assert feats.loc[170, "idle_rpm_ref"] == pytest.approx(800.0)
    assert feats.loc[170, "rpm_per_kmh_ref"] == pytest.approx(2000 / 30)             # moving t in 100..110
    assert np.isnan(feats.loc[150, "rpm_per_kmh_ref"])                               # nothing moving by t = 90


def test_fit_gives_ordered_ranges_near_the_nominal_coverage():
    train, test = [_drive(s) for s in range(20)], [_drive(100 + s) for s in range(5)]
    model = QuantileCandidate("speed_only").fit(train, {0.025: 60, 0.975: 60})
    covered, answered = 0, 0
    for f in test:
        p = model.predict(f)
        ok = p["lo"].notna() & (f["t_s"] >= 30)
        assert (p["lo"][ok] <= p["hi"][ok]).all()
        covered += int(((f["rpm"] >= p["lo"]) & (f["rpm"] <= p["hi"]))[ok].sum())
        answered += int(ok.sum())
    assert 0.88 <= covered / answered <= 0.99
    again = QuantileCandidate("speed_only").fit(train, {0.025: 60, 0.975: 60})
    pd.testing.assert_frame_equal(again.predict(test[0]), model.predict(test[0]))


def test_iterations_are_chosen_on_validation_cars():
    train, val = [_drive(s) for s in range(8)], [_drive(50 + s) for s in range(3)]
    chosen = QuantileCandidate.select_iterations("speed_only", train, val, max_iter=40)
    assert set(chosen) == {0.025, 0.975} and all(1 <= v <= 40 for v in chosen.values())


def test_no_valid_speed_means_no_range():
    model = QuantileCandidate("speed_only").fit([_drive(s) for s in range(4)], {0.025: 20, 0.975: 20})
    f = _drive(9, 100)
    f.loc[40:49, "speed_kmh"] = np.nan
    assert model.predict(f)["lo"].iloc[40:50].isna().all()


def test_added_alarms_count_only_those_the_system_did_not_raise():
    runs = [(0.0, 9.0), (50.0, 70.0), (200.0, 215.0)]
    system = [(60.0, 65.0), (300.0, 310.0)]
    assert added_alarms(runs, system) == [(0.0, 9.0), (200.0, 215.0)]
    assert added_alarms(runs, []) == runs


def test_detection_uses_the_time_the_alarm_is_confirmed():              # REV-017
    t = np.arange(200.0)
    runs = alarm_runs(t, t >= 100, np.ones(200, bool))
    assert runs == [(100.0, 199.0)]
    events = candidate_events(runs)
    assert events == [(100.0, 109.0)]                                    # 10th outside second confirms it
    assert detection(events, 100.0, 105.0) == (False, None)              # window over before confirmation
    assert detection(events, 100.0, 159.0) == (True, 9.0)
    assert detection(candidate_events([(95.0, 150.0)]), 100.0, 159.0) == (False, None)   # began before


def test_chance_keeps_the_alarms_a_system_raises_alone():                  # REV-018
    from evaluation.expected_range_metrics import chance_from_starts
    runs = [(100.0, 199.0)]
    assert added_alarms(runs, [(105.0, 120.0)]) == []                   # not "added" to the system ...
    # ... but the candidate alone still raised it, so its chance estimate keeps it
    assert chance_from_starts(candidate_events(runs), np.array([100.0]), 60) == 1.0


# ---- REV-017 and REV-018: the system run on prefixes, and the chance windows ----------------------------
def _system():
    from pathlib import Path

    from ai.approvals import decision_alerts
    from ai.model_registry import ModelRegistry
    from ai.pipeline import run_analysis
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    registry = ModelRegistry(nbm_dir=Path("no-model-here"), nbm_drivetrain_dir=Path("no-model-here"))

    def alerts_of(frame):
        meta = SessionMetadata("t", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED)
        return decision_alerts(run_analysis(NormalizedSession(frame.reset_index(drop=True), meta), registry))
    return alerts_of


def _stuck(n):
    rng = np.random.default_rng(4)
    rpm = 900 + rng.normal(0, 15, n).round()
    rpm[60:] = 1400.0                                                   # frozen from t = 60
    return _frame(np.zeros(n), rpm)


def test_chance_counts_only_windows_the_experiment_could_pick():            # REV-018, reviewer's case
    from evaluation.expected_range_metrics import chance_from_starts, window_starts
    short, long_ = _frame(np.full(50, 50.0), 1100.0), _frame(np.full(120, 50.0), 1100.0)
    assert len(window_starts(short, 60)["moving"]) == 0                  # 50 s: no 60 s window fits
    starts = window_starts(long_, 60)["moving"]
    assert starts[0] == 30.0 and starts[-1] == 60.0                       # eligible from 30 s, windows to 119
    assert chance_from_starts([(35.0, 44.0)], window_starts(short, 60)["moving"], 60) == 0.0
    assert chance_from_starts([(70.0, 79.0)], starts, 60) == pytest.approx(1.0)    # every window holds it
    assert chance_from_starts([(100.0, 109.0)], starts, 60) == pytest.approx(11 / 31)   # starts 50..60 only


# ---- REV-017 (third round) and REV-018 (third round) -------------------------------------------------
def _coolant(n):
    rng = np.random.default_rng(5)
    frame = _frame(np.zeros(n), 900 + rng.normal(0, 15, n).round())
    t = frame["t_s"].to_numpy()
    frame["coolant_temp_c"] = np.where(t < 119, 50.0, np.where(t < 122, 70.0, 101.0))
    return frame


def test_a_window_keeps_its_detection_when_later_samples_are_appended():    # REV-017, reviewer's case
    from evaluation.expected_range_metrics import live_events
    alerts_of = _system()
    # on the whole longer recording the detector keeps the stronger jump at 121-122, outside 60-119 ...
    late = [a for a in alerts_of(_coolant(150)) if a.detector == "consistency:coolant_temp_c_jump"]
    assert late and all(a.t_start_s > 119 for a in late)
    # ... but at 119 the system already showed the 118-119 jump, and later samples cannot undo that
    found = [detection(live_events(_coolant(n), alerts_of, 60.0, 119.0), 60.0, 119.0) for n in (120, 150)]
    assert found[0] == found[1] and found[0][0]


def test_live_events_use_no_sample_after_the_second_they_report():          # REV-017, rpm frozen from 60
    from evaluation.expected_range_metrics import live_events
    alerts_of = _system()
    for n in (120, 150):
        assert (60.0, 79.0) in live_events(_stuck(n), alerts_of, 60.0, 119.0)
    assert live_events(_stuck(150), alerts_of, 60.0, 70.0) == []        # not known by 70
    first = live_events(_stuck(150), alerts_of, 60.0, 119.0, first_only=True)
    assert detection(first, 60.0, 119.0) == (True, 19.0)


def test_chance_counts_a_window_once_however_many_alarms_it_holds():       # REV-018, reviewer's case
    from evaluation.expected_range_metrics import chance_from_starts
    two_alarms = [(35.0, 36.0), (45.0, 47.0)]
    assert detection(two_alarms, 30.0, 89.0)[0]                          # one window, one detection
    assert chance_from_starts(two_alarms, np.array([30.0]), 60) == 1.0
    starts = np.array([30.0, 200.0])
    assert chance_from_starts([(35.0, 44.0), (210.0, 219.0)], starts, 60) == 1.0   # one in each window
    assert chance_from_starts([(35.0, 44.0), (40.0, 49.0)], starts, 60) == 0.5     # both in the first only
