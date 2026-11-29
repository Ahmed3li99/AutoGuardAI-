"""evaluation/async_obd.py: asynchronous OBD lines (one reading per line, own clock per signal), as in the
FAU Florida logs. Synthetic lines only; the real check is experiments/check_fau_context.py."""
import json
from datetime import datetime, timedelta

import numpy as np
import pytest

from evaluation.async_obd import check_file, read_readings, source_times

T0 = datetime(2023, 6, 19, 18, 0, 0)
UNITS = {"obd.rpm": "revolutions_per_minute", "obd.speed": "kph", "obd.fuel_level": "percent",
         "obd.accelerator_pos_d": "percent", "obd.accelerator_pos_e": "percent"}


def line(t_s, tag, value, unit=None):
    return json.dumps({"@ts": (T0 + timedelta(seconds=t_s)).isoformat(), "value": value,
                       "unit": unit or UNITS.get(tag, "x"), "@t": tag})


def test_wrong_units_unknown_tags_and_backward_time_are_counted_not_used():
    lines = [line(0.1, "obd.rpm", 800), line(0.5, "obd.speed", 3, unit="mph"),     # wrong unit: dropped
             line(0.4, "obd.gps_lat", 26.3),                                       # not an OBD signal
             line(0.9, "obd.accelerator_pos_e", 14), "not json", ""]
    readings, stats = read_readings(lines)
    assert list(readings["field"]) == ["rpm"]
    assert stats["unit_mismatch"] == 1 and stats["unknown_tags"] == 1 and stats["bad_lines"] == 1
    assert stats["nonpositive_steps"] == 1                                         # 0.5 then 0.4
    assert stats["counted_only"]["obd.accelerator_pos_e"] == 1


def test_readings_are_sorted_by_time_after_counting():
    readings, _ = read_readings([line(2.0, "obd.rpm", 900), line(1.0, "obd.rpm", 800)])
    assert list(readings["value"]) == [800, 900]


def test_source_time_is_the_reading_the_grid_used_and_ends_after_the_fill_limit():
    times = np.array([0.2, 0.7])
    src = source_times(times, np.arange(6))
    assert src[0] == pytest.approx(0.7)                  # the last reading inside second 0
    assert src[3] == pytest.approx(0.7)                  # carried for 3 s, as resample_1hz does
    assert np.isnan(src[4]) and np.isnan(src[5])         # then missing


def _drive(stationary_s=10, pedal_from=6, moving_s=40):
    """Engine running: stopped with the pedal pressed from pedal_from, then moving."""
    out = []
    for s in range(stationary_s + moving_s):
        moving = s >= stationary_s
        out += [line(s + 0.1, "obd.speed", 20 if moving else 0),
                line(s + 0.6, "obd.rpm", 2000 if moving or s >= pedal_from else 800),
                line(s + 0.3, "obd.accelerator_pos_d", 30 if moving or s >= pedal_from else 14)]
        if s % 10 == 0:
            out.append(line(s + 0.8, "obd.fuel_level", 50 - s / 100))
    return out


def test_stationary_pedal_seconds_are_split_by_what_follows():
    r = check_file(_drive())
    assert r["usable"]
    raised = r["pedal"]["raised_rpm_stationary"]
    assert raised["seconds"] == 4 and raised["pressed"] == 4      # seconds 6 to 9: pedal and 2000 rpm
    assert raised["pressed_then_moving"] == 3                     # 7, 8, 9 reach speed within 3 s
    assert r["pedal"]["idle"]["released"] == 6
    assert r["pedal"]["stationary_before_moving"] == 1


def test_speed_and_rpm_skew_and_fuel_coverage():
    r = check_file(_drive())
    assert np.allclose(r["sync"]["skew_s"], 0.5)                  # speed at .1, rpm at .6 every second
    fuel = r["fuel"]
    assert fuel["readings"] == 5
    assert fuel["seconds_covered"] == 5 * 4                       # each reading carried 3 s by the app's fill
    assert r["gaps"]["fuel_level_pct"]["count"] == 4              # 10 s between fuel readings


def test_usable_periods_count_known_context_only():
    r = check_file(_drive())
    assert r["intervals"]["30"]["count"] == 1                     # the 40 s of driving
    assert r["intervals_by_context"]["moving"]["30"] == 1
    assert r["context_seconds"].get("unknown", 0) == 0


def test_a_file_without_speed_is_not_usable():
    r = check_file([line(0.1, "obd.rpm", 800), line(1.1, "obd.rpm", 810)])
    assert r["usable"] is False
