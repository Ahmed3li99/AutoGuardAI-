"""Scenario-lab regressions, moved from tests/test_advanced_regressions.py with the lab (T4)."""
import numpy as np
import pandas as pd

from ai.events import Alert, AnalysisResult
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def session():
    return NormalizedSession(pd.DataFrame({"t_s": np.arange(120.), "rpm": 1400.,
                                          "speed_kmh": 40., "coolant_temp_c": 90.}),
                             SessionMetadata("reference", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))


def result(alerts=None):
    return AnalysisResult(alerts or [], {}, {"rules": {"status": "ok"}}, {}, {})


def test_scenario_recomputes_before_under_current_configuration(monkeypatch):
    import research.scenarios as mod
    calls = []
    def analyse(s, registry, cfg):
        calls.append((s, cfg)); return result()
    monkeypatch.setattr(mod, "run_analysis", analyse)
    stored = result([Alert(0, 10, "warning", "rule:old", "heuristic_rule", ["rpm"], "old")])
    cfg = object()
    compared = mod.run_scenario(session(), [], object(), cfg, before=stored)
    assert len(calls) == 2 and all(c[1] is cfg for c in calls)
    assert not compared.result_before.alerts and not compared.diff["new"]


def test_what_if_selects_model_for_available_signals(monkeypatch):
    import research.scenarios as mod
    from types import SimpleNamespace
    captured = []
    s = session()
    model = SimpleNamespace(models={"rpm": True},
                            predict=lambda d: pd.DataFrame({"rpm__expected": np.full(len(d), 1300.)}))
    def choose(signals):
        captured.append(signals); return model
    monkeypatch.setattr(mod, "run_analysis", lambda *args: result())
    mod.what_if_normal(s, "rpm", 20, 30, SimpleNamespace(expected_vs_actual=choose))
    assert captured == [s.signals]
