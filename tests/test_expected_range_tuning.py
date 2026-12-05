"""T12 tuning (evaluation/expected_range_tuning.py): widening the range per context on the calibration cars, the
separately named alarm-length variant, and the selection rule fixed before any result."""
import numpy as np
import pandas as pd
import pytest

from evaluation import expected_range_metrics as erm
from evaluation.expected_range_metrics import car_stats, second_table, summarise
from evaluation.expected_range_tuning import admissible, alarm_length, choose, widen_table


def _drive(seed=3, n=900):
    rng = np.random.default_rng(seed)
    speed = np.clip(np.cumsum(rng.normal(0, 2.0, n)) + 40, 0, 110)
    speed[:120] = 0.0
    rpm = np.where(speed > 0, 800 + 25 * speed, 800) + rng.normal(0, 100, n)
    return pd.DataFrame({"t_s": np.arange(n, dtype=float), "speed_kmh": speed, "rpm": rpm})


def _pred(trip, half=150.0):
    mid = np.where(trip["speed_kmh"] > 0, 800 + 25 * trip["speed_kmh"], 800)
    lo, hi = mid - half, mid + half
    lo[5] = np.nan                                         # one second without a range
    return pd.DataFrame({"lo": lo, "hi": hi}, index=trip.index)


def _parts(trip, pred):
    return (second_table(trip, pred), trip["rpm"].to_numpy(dtype=float),
            pred["lo"].to_numpy(dtype=float), pred["hi"].to_numpy(dtype=float))


def test_no_widening_scores_exactly_like_the_protocol_table():
    trip = _drive()
    base, rpm, lo, hi = _parts(trip, _pred(trip))
    same = widen_table(base, rpm, lo, hi, {"stationary": 0.0, "moving": 0.0})
    pd.testing.assert_frame_equal(same, base, check_dtype=False)
    assert repr(summarise({"c": car_stats([same])})) == repr(summarise({"c": car_stats([base])}))


def test_widening_moves_each_context_by_its_own_offset_and_keeps_missing_edges_missing():
    trip = _drive()
    pred = _pred(trip)
    base, rpm, lo, hi = _parts(trip, pred)
    wide = widen_table(base, rpm, lo, hi, {"stationary": 1000.0, "moving": 0.0})
    ctx = base["context"].to_numpy()
    st, mv = (ctx == "stationary") & base["answered"].to_numpy(), (ctx == "moving") & base["answered"].to_numpy()
    assert st.any() and mv.any()
    assert wide["covered"].to_numpy()[st].all()                     # +-1000 rpm holds every idle second
    assert not wide["narrow"].to_numpy()[st].any()                  # and is too wide to be useful (> 500)
    np.testing.assert_array_equal(wide["covered"].to_numpy()[mv], base["covered"].to_numpy()[mv])
    assert not wide["answered"].iloc[5] and not base["answered"].iloc[5]
    with pytest.raises(ValueError):
        widen_table(base, rpm, lo, hi, {"stationary": -10.0, "moving": 0.0})


def test_alarm_length_variant_is_scored_and_always_restored():
    t = np.arange(40, dtype=float)
    out = np.zeros(40, bool)
    out[5:20] = True                                                # 15 s outside
    valid = np.ones(40, bool)
    assert len(erm.alarm_runs(t, out, valid)) == 1
    with alarm_length(20):
        assert erm.alarm_runs(t, out, valid) == []
    assert erm.ALARM_MIN_S == 10
    with pytest.raises(RuntimeError), alarm_length(30):
        raise RuntimeError
    assert erm.ALARM_MIN_S == 10


def _s(m1, m3, fa_st, fa_mv):
    return {"all": {"M1": m1, "M3": m3}, "stationary": {"false_alarms_per_hour": fa_st},
            "moving": {"false_alarms_per_hour": fa_mv}}


def test_the_rule_takes_the_most_useful_admissible_setting_and_nothing_when_none_qualifies():
    base = _s(0.96, 0.2, 0.8, 0.9)
    grid = []
    for off, summ in [({"stationary": 0.0, "moving": 0.0}, _s(0.95, 0.6, 2.0, 1.2)),       # more alarms
                      ({"stationary": 100.0, "moving": 0.0}, _s(0.97, 0.5, 0.7, 0.95)),    # more moving alarms
                      ({"stationary": 100.0, "moving": 100.0}, _s(0.97, 0.45, 0.7, 0.8)),  # admissible
                      ({"stationary": 200.0, "moving": 100.0}, _s(0.98, 0.45, 0.5, 0.8)),  # same M3, wider
                      ({"stationary": 300.0, "moving": 300.0}, _s(0.89, 0.9, 0.1, 0.1))]:  # M1 below the gate
        grid.append({"offsets": off, "summary": summ, "check": admissible(summ, base)})
    assert choose(grid)["offsets"] == {"stationary": 100.0, "moving": 100.0}
    assert choose(grid[:2]) is None


def test_a_second_outside_both_contexts_is_never_widened():
    base = pd.DataFrame({"t_s": [0.0, 1.0, 2.0], "context": ["stationary", "moving", "none"],
                         "eligible": [True, True, True]})
    rpm, lo, hi = np.array([900.0, 2000.0, 2600.0]), np.array([700.0, 1500.0, 2000.0]), np.array([800.0, 1800.0, 2500.0])
    wide = widen_table(base, rpm, lo, hi, {"stationary": 150.0, "moving": 250.0})
    assert wide["covered"].tolist() == [True, True, False]           # 2600 stays outside 2000-2500 (inside if it were widened)
    assert wide["abs_mid_err"].tolist() == [150.0, 350.0, 350.0]     # midpoints unchanged by a symmetric widening
