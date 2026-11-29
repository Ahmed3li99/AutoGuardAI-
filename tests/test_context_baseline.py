"""T11 (tasks/T11-baseline-spec-AR.md): the context-conditioned quantile baseline of protocol
expected-range-rpm-v1 §3, and the §5–§6 measures, on hand-worked examples."""
import numpy as np
import pandas as pd
import pytest

from evaluation.context_baseline import ContextQuantileBaseline, cell_keys, speed_bin
from evaluation.expected_range_metrics import (
    alarm_runs,
    bootstrap_ci,
    car_stats,
    dev_check_decision,
    second_table,
    summarise,
)


def _trip(speed, rpm, t=None):
    speed = np.asarray(speed, dtype=float)
    t = np.arange(len(speed), dtype=float) if t is None else np.asarray(t, dtype=float)
    rpm = np.broadcast_to(np.asarray(rpm, dtype=float), speed.shape)
    return pd.DataFrame({"t_s": t, "speed_kmh": speed, "rpm": rpm})


# ---- cells -----------------------------------------------------------------------------------
def test_speed_bins_follow_the_protocol_edges():
    got = speed_bin(np.array([0.0, 0.1, 10.0, 10.01, 119.9, 120.0, 120.5, 250.0]))
    assert list(got) == [0, 1, 1, 2, 12, 12, 13, 13]


def test_direction_uses_the_speed_three_seconds_earlier():
    keys = cell_keys(_trip([0, 0, 0, 0, 5, 10, 10, 10, 4], 800))
    assert list(keys["direction"][:3]) == [None, None, None]          # no history yet
    assert list(keys["direction"][3:]) == ["0", "+", "+", "+", "+", "-"]
    assert list(keys["bin"][3:]) == [0, 1, 1, 1, 1, 1]


def test_a_time_gap_removes_the_history():
    keys = cell_keys(_trip([20] * 9, 2000, t=[0, 1, 2, 3, 4, 10, 11, 12, 13]))
    assert keys["direction"].iloc[5] is None and keys["direction"].iloc[8] == "0"


# ---- fitting ---------------------------------------------------------------------------------
def _idle_trip(n=3030):
    return _trip(np.zeros(n), 700 + (np.arange(n) % 200))


def test_range_is_the_training_quantiles_of_eligible_seconds():
    model = ContextQuantileBaseline.fit([_idle_trip()])
    eligible_rpm = (700 + (np.arange(3030) % 200))[30:]                  # 30 s warm-up excluded (§4)
    lo, hi = np.quantile(eligible_rpm, [0.025, 0.975])
    pred = model.predict(_idle_trip(100))
    assert pred["lo"].iloc[3:].eq(lo).all() and pred["hi"].iloc[3:].eq(hi).all()
    assert pred["lo"].iloc[:3].isna().all()                             # no 3 s history: abstain
    assert model.table["0|0"]["n"] == 3000


def test_small_cells_pool_neighbour_speed_bins_within_the_same_context_only():
    model = ContextQuantileBaseline.fit([_trip(np.full(1030, 45.0), 2000), _trip(np.full(330, 55.0), 2600)])
    own, pooled = model.table["5|0"], model.table["6|0"]
    assert own["n"] == 1000 and own["pooled_bins"] == [5]
    assert pooled["n"] == 1300 and pooled["pooled_bins"] == [5, 6, 7]
    lo, hi = np.quantile(np.r_[np.full(1000, 2000.0), np.full(300, 2600.0)], [0.025, 0.975])
    assert (pooled["lo"], pooled["hi"]) == (lo, hi)
    assert "0|0" not in model.table                                     # stationary never borrows moving data
    assert model.predict(_trip(np.zeros(10), 800))["lo"].isna().all()


def test_the_range_never_reads_rpm_or_later_values():
    model = ContextQuantileBaseline.fit([_trip(np.full(1030, 45.0), 2000), _trip(np.full(1030, 25.0), 1500)])
    base = _trip(np.r_[np.full(20, 45.0), np.full(20, 25.0)], 2000)
    changed = base.copy()
    changed["rpm"] = np.random.default_rng(1).uniform(0, 7000, len(changed))
    changed.loc[25:, "speed_kmh"] = 90.0                                 # the future changes
    a, b = model.predict(base), model.predict(changed)
    pd.testing.assert_frame_equal(a.iloc[:25], b.iloc[:25])
    pd.testing.assert_frame_equal(model.predict(base.drop(columns="rpm")), a)


def test_table_round_trips_through_a_dict():
    model = ContextQuantileBaseline.fit([_idle_trip()])
    again = ContextQuantileBaseline.from_dict(model.to_dict())
    pd.testing.assert_frame_equal(again.predict(_idle_trip(50)), model.predict(_idle_trip(50)))


# ---- false alarms ----------------------------------------------------------------------------
def _runs(t, outside, valid=None):
    t = np.asarray(t, dtype=float)
    valid = np.ones(len(t), bool) if valid is None else valid
    return alarm_runs(t, np.asarray(outside), np.asarray(valid))


def test_alarm_needs_ten_consecutive_seconds_and_merges_gaps_of_twenty():
    t = np.arange(100)
    assert _runs(t, t < 9) == []
    assert _runs(t, t < 10) == [(0.0, 9.0)]
    assert _runs(t, (t < 10) | ((t >= 30) & (t < 40))) == [(0.0, 39.0)]          # 20 s between: merged
    assert _runs(t, (t < 10) | ((t >= 31) & (t < 41))) == [(0.0, 9.0), (31.0, 40.0)]


def test_a_second_without_evidence_breaks_the_run():
    t = np.arange(15)
    assert _runs(t, np.ones(15, bool), t != 7) == []                         # 7 s + 7 s
    assert _runs([0, 1, 2, 3, 4, 10, 11, 12, 13, 14], np.ones(10, bool)) == []   # time gap


# ---- measures ----------------------------------------------------------------------------------
def _worked_car():
    """60 s stationary at 800 rpm (5 s at 1000), then 40 s moving at 2000 rpm."""
    speed = np.r_[np.zeros(60), np.full(40, 50.0)]
    rpm = np.r_[np.full(60, 800.0), np.full(40, 2000.0)]
    rpm[40:45] = 1000.0
    lo = np.r_[np.full(60, 700.0), np.full(20, 1000.0), np.full(10, np.nan), np.full(10, 1800.0)]
    hi = np.r_[np.full(60, 900.0), np.full(20, 2500.0), np.full(10, np.nan), np.full(10, 2200.0)]
    trip = _trip(speed, rpm)
    return trip, pd.DataFrame({"lo": lo, "hi": hi}, index=trip.index)


def test_measures_on_a_worked_example():
    s = summarise({"car": car_stats([second_table(*_worked_car())])})
    st, mv, al = s["stationary"], s["moving"], s["all"]
    assert (st["n_eligible"], st["n_answered"]) == (30, 30)              # warm-up removes t < 30
    assert st["M1"] == pytest.approx(25 / 30) and st["M3"] == 1.0 and st["abstention"] == 0.0
    assert mv["M1"] == 1.0 and mv["M3"] == pytest.approx(10 / 30) and mv["abstention"] == pytest.approx(10 / 40)
    assert al["M1"] == pytest.approx(55 / 60) and al["M3"] == pytest.approx(40 / 60)
    assert al["abstention"] == pytest.approx(10 / 70)
    assert st["median_mid_error"] == 0.0 and mv["median_mid_error"] == 250.0
    assert (al["M2"], st["M2"], mv["M2"]) == (1.0, 0.0, 1.0)              # 0.917 and 0.833 against 0.85
    assert al["false_alarms_per_hour"] == 0.0 and al["eligible_hours"] == pytest.approx(70 / 3600)


def test_false_alarm_rate_uses_eligible_hours_and_the_start_context():
    trip, pred = _worked_car()
    trip.loc[40:51, "rpm"] = 1000.0                                      # 12 s outside while stationary
    s = summarise({"car": car_stats([second_table(trip, pred)])})
    assert s["stationary"]["false_alarms_per_hour"] == pytest.approx(1 / (30 / 3600))
    assert s["moving"]["false_alarms_per_hour"] == 0.0
    assert s["all"]["false_alarms_per_hour"] == pytest.approx(1 / (70 / 3600))


def test_bootstrap_resamples_whole_cars_and_is_reproducible():
    trip, pred = _worked_car()
    good = car_stats([second_table(trip, pred)])
    bad_pred = pred.assign(lo=5000.0, hi=6000.0)
    bad = car_stats([second_table(trip, bad_pred)])
    cars = {"a": good, "b": good, "c": bad}
    first, second = bootstrap_ci(cars, n=200, seed=20261127), bootstrap_ci(cars, n=200, seed=20261127)
    assert first == second
    lo, hi = first["all"]["M1"]
    assert lo < summarise(cars)["all"]["M1"] < hi
    same = bootstrap_ci({"a": good, "b": good}, n=50, seed=1)["all"]["M1"]
    assert same[0] == same[1]                                            # identical cars: no spread


def test_a_development_check_is_never_an_approval():
    perfect = {c: {"M1": 1.0, "M2": 1.0, "M3": 1.0} for c in ("all", "stationary", "moving")}
    d = dev_check_decision(perfect, frozen=False, final_test_available=False)
    assert d["decision"] == "insufficient_evidence"
    assert any("draft" in r for r in d["reasons"]) and any("final test" in r for r in d["reasons"])
    preview = dev_check_decision({**perfect, "moving": {"M1": 0.95, "M2": 0.5, "M3": 0.2}},
                                 frozen=False, final_test_available=False)["gate_preview"]
    assert preview["moving"] == {"M1": True, "M2": False, "M3": False}


# ---- REV-014 and REV-015 ------------------------------------------------------------------------
def _pred(trip, lo, hi):
    return pd.DataFrame({"lo": np.broadcast_to(lo, len(trip)).astype(float),
                         "hi": np.broadcast_to(hi, len(trip)).astype(float)}, index=trip.index)


def test_an_inverted_range_is_an_abstention_not_a_narrow_answer():
    trip = _trip(np.zeros(80), 1000)                                      # 50 eligible seconds
    tab = second_table(trip, _pred(trip, 1100.0, 900.0))                 # the reviewer's case
    assert int(tab["answered"].sum()) == 0 and int(tab["narrow"].sum()) == 0
    assert int(tab["invalid_range"].sum()) == 50

    trip = _trip(np.zeros(130), 1000)                                     # 100 eligible seconds
    lo = np.r_[np.full(80, 1100.0), np.full(50, 950.0)]                  # inverted for t 30..79
    hi = np.r_[np.full(80, 900.0), np.full(50, 1050.0)]
    s = summarise({"car": car_stats([second_table(trip, pd.DataFrame({"lo": lo, "hi": hi}, index=trip.index))])})
    st = s["stationary"]
    assert (st["n_answered"], st["n_invalid_range"]) == (50, 50)
    assert st["M1"] == 1.0 and st["M3"] == 1.0 and st["abstention"] == 0.5   # valid seconds still count


def test_car_share_counts_a_fully_abstained_car_as_failing():
    trip = _trip(np.zeros(130), 800)                                      # 100 eligible seconds
    cars = {"a": car_stats([second_table(trip, _pred(trip, 700.0, 900.0))]),
            "b": car_stats([second_table(trip, _pred(trip, np.nan, np.nan))])}
    s = summarise(cars)["all"]
    assert s["M2"] == 0.5 and s["abstention"] == 0.5
    assert (s["n_cars_eligible"], s["n_cars_answered"], s["n_cars_above_threshold"]) == (2, 1, 1)
    assert bootstrap_ci(cars, n=200, seed=1)["all"]["M2"] == [0.0, 1.0]

    short = _trip(np.zeros(20), 800)                                      # only warm-up: nothing eligible
    with_short = {**cars, "c": car_stats([second_table(short, _pred(short, 700.0, 900.0))])}
    s = summarise(with_short)["all"]
    assert s["M2"] == 0.5 and s["n_cars_eligible"] == 2 and s["n_cars_no_eligible"] == 1
    moving = summarise(with_short)["moving"]
    assert moving["n_cars_eligible"] == 0 and np.isnan(moving["M2"])
