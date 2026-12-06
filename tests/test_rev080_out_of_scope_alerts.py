"""REV-080: alerts the first car test (session 22, 6 Dec 2026) raised outside the conditions they were built for.

The guided stationary tests switch the engine off and hold raised rpm with the car stopped. The expected-vs-actual
model learned from normal trips, so it called a switched-off engine a fault (manifold pressure 101 kPa, load 0) and
revving in place a speed fault. The charging-voltage rule judged the first seconds after a start, before the
alternator had brought the voltage up. The trips below are MADE UP in the shape of that session: they prove the
program path, not how any car behaves (AGENTS.md rule 8).
"""
import numpy as np
import pandas as pd
import pytest

from ai.normal_behavior import NormalBehaviorModel
from ai.rules_baseline import run_rules
from core.analytics.context import engine_settled, outside_model_conditions
from core.paths import MODELS_DIR

NBM_DIR = MODELS_DIR / "normal_behavior"
needs_nbm = pytest.mark.skipif(not (NBM_DIR / "nbm.joblib").exists(), reason="model not trained")

IDLE = {"rpm": 800, "speed_kmh": 0, "engine_load_pct": 25, "manifold_pressure_kpa": 33, "throttle_pct": 15,
        "coolant_temp_c": 86, "intake_air_temp_c": 30, "ambient_air_temp_c": 25, "control_module_voltage": 14.3,
        "baro_pressure_kpa": 101}
OFF = {**IDLE, "rpm": 0, "engine_load_pct": 0, "manifold_pressure_kpa": 101, "control_module_voltage": 12.7}
REV = {**IDLE, "rpm": 2500, "engine_load_pct": 30, "manifold_pressure_kpa": 40, "throttle_pct": 22}
IMPOSSIBLE_IDLE = {**IDLE, "engine_load_pct": 0, "manifold_pressure_kpa": 101}    # running, yet looks switched off


def _trip(parts):
    df = pd.concat([pd.DataFrame({k: np.full(n, float(v)) for k, v in values.items()}).assign(part=name)
                    for name, n, values in parts], ignore_index=True)
    df["t_s"] = np.arange(len(df), dtype=float)
    return df


@needs_nbm
def test_model_stays_quiet_with_the_engine_off_and_revving_in_place_but_still_flags_a_running_fault():
    df = _trip([("idle", 120, IDLE), ("off", 40, OFF), ("idle", 90, IDLE), ("rev", 60, REV), ("idle", 90, IDLE),
                ("impossible", 40, IMPOSSIBLE_IDLE), ("idle", 60, IDLE)])
    alerts = NormalBehaviorModel.load(NBM_DIR).alerts(df.drop(columns="part"))
    where = [(df.part.iloc[int(a.t_start_s)], df.part.iloc[int(a.t_end_s)], a.signals[0]) for a in alerts]
    assert not [w for w in where if {"off", "rev"} & set(w[:2])], where
    assert {("impossible", "impossible", "manifold_pressure_kpa"), ("impossible", "impossible", "engine_load_pct")} \
        <= set(where)                                     # the same readings with the engine running still alert
    late = [a for a in alerts if df.part.iloc[int(a.t_start_s)] == "idle" and a.t_start_s > 250]
    assert not late, where                                # the minute after revving is not judged on stale averages

    started = _trip([("start", 25, {**IDLE, "control_module_voltage": 12.4}), ("idle", 120, IDLE)])
    first = NormalBehaviorModel.load(NBM_DIR).alerts(started.drop(columns="part"))
    assert not [a for a in first if a.signals == ["control_module_voltage"]]   # recording begins at the start


def test_voltage_rule_waits_for_the_charge_to_come_up_after_a_start():
    def volts(parts):
        df = _trip(parts)
        return [a for a in run_rules(df.drop(columns="part")) if a.detector == "rule:charging_voltage_low"]

    restart = {**IDLE, "control_module_voltage": 12.3}            # session 22: 12.0-12.6 V for 17 s after a restart
    assert volts([("idle", 60, IDLE), ("off", 30, OFF), ("start", 20, restart), ("idle", 60, IDLE)]) == []
    assert volts([("start", 20, restart), ("idle", 60, IDLE)]) == []            # recording begins at the start
    late = volts([("idle", 60, IDLE), ("low", 20, restart), ("idle", 30, IDLE)])
    assert len(late) == 1 and late[0].severity == "attention"     # low after a minute of running still alerts


def test_settled_and_out_of_scope_seconds():
    df = _trip([("idle", 40, IDLE), ("off", 10, OFF), ("idle", 40, IDLE)])
    settled = engine_settled(df)
    assert not settled.iloc[:30].any() and settled.iloc[30:40].all()        # 30 s after the recording's start
    assert not settled.iloc[40:80].any() and settled.iloc[80:].all()        # off, then 30 s after the restart
    skip = outside_model_conditions(df, before_s=5, after_s=20)
    assert not skip[:35].any() and skip[35:70].all() and not skip[70:].any()
    no_rpm = df.drop(columns=["rpm"])
    assert engine_settled(no_rpm).all() and not outside_model_conditions(no_rpm, 5, 20).any()   # unknown: judged
