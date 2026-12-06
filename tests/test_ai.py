"""Rules, thresholds, Isolation Forest, MOMENT loading/failure, pipeline statuses."""

import numpy as np
import pandas as pd
import pytest

from ai.model_registry import ModelRegistry
from ai.pipeline import overall_status, run_analysis
from ai.rules_baseline import RuleConfig, run_rules
from ai.thresholds import calibrate, scores_to_alerts
from core.data_sources.files import RecordedFileSource
from core.data_sources.synthetic_demo import SyntheticDemoDataSource
from core.paths import MODELS_DIR


def frame(n=300, **cols):
    d = {"t_s": np.arange(n, dtype=float)}
    d.update({k: np.full(n, v, dtype=float) if np.isscalar(v) else np.asarray(v, float) for k, v in cols.items()})
    return pd.DataFrame(d)


def test_rule_coolant_requires_duration():
    c = np.full(300, 90.0)
    c[100:105] = 115            # 5 s spike: below 10 s minimum
    c[200:230] = 112            # 30 s: warning
    alerts = run_rules(frame(coolant_temp_c=c))
    assert len(alerts) == 1 and alerts[0].severity == "warning"
    assert (alerts[0].t_start_s, alerts[0].t_end_s) == (200, 229)
    assert alerts[0].values["coolant_temp_c"] == 112


def test_rule_low_voltage_only_with_engine_running():
    v = np.full(300, 11.5)
    rpm = np.zeros(300)
    rpm[150:] = 800
    alerts = run_rules(frame(control_module_voltage=v, rpm=rpm))
    assert [a.detector for a in alerts] == ["rule:charging_voltage_low"]
    from core.analytics.context import START_SETTLE_S
    assert alerts[0].t_start_s == 150 + START_SETTLE_S        # REV-080: judged once the charge had time to come up


def test_rules_configurable():
    c = np.full(100, 100.0)
    assert run_rules(frame(100, coolant_temp_c=c)) == []
    assert run_rules(frame(100, coolant_temp_c=c), RuleConfig(coolant_attention_c=99)) != []


def test_threshold_calibration_and_alert_merging():
    rng = np.random.default_rng(0)
    thr = calibrate(rng.normal(size=10000), "unit")
    assert thr.attention == pytest.approx(np.quantile(rng.normal(size=10**6), 0.995), abs=0.1)
    s = np.zeros(200)
    s[50:60] = 10
    s[65:70] = 10               # gap 5 s <= merge gap -> one alert
    alerts = scores_to_alerts(frame(200, rpm=1000), s, thr, "model:x", "v1")
    assert len(alerts) == 1 and alerts[0].t_start_s == 50 and alerts[0].t_end_s == 69
    with pytest.raises(ValueError):
        calibrate(np.array([1.0, 2.0]), "too small")


def test_analysis_runs_without_the_removed_models():
    # Isolation Forest and MOMENT left the product on 2026-11-27 (docs/decisions/0001-remove-iforest-moment-AR.md).
    reg = ModelRegistry()
    s = SyntheticDemoDataSource().read_session()    # full length: includes injected events
    r = run_analysis(s, reg)
    assert "isolation_forest" not in r.detector_status and "moment" not in r.detector_status
    assert not any(a.detector in ("model:isolation_forest", "model:moment") for a in r.alerts)
    assert any(a.detector.startswith("rule:") for a in r.alerts)     # rules still work
    assert overall_status(r, s) == "Warning"


def test_product_does_not_import_the_research_detectors():
    import subprocess
    import sys
    code = ("import sys, ai.pipeline, ai.model_registry, app.state; "
            "bad = [m for m in sys.modules if m.startswith(('research', 'torch', 'momentfm', 'transformers'))]; "
            "print(bad); sys.exit(1 if bad else 0)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(MODELS_DIR.parent))
    assert out.returncode == 0, out.stdout + out.stderr


def test_models_report_missing_signals():
    reg = ModelRegistry()
    df = pd.DataFrame({"t_s": np.arange(200.0), "fuel_level_pct": 50.0})   # no signal the model predicts
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    s = NormalizedSession(df, SessionMetadata("x", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    r = run_analysis(s, reg)
    assert r.detector_status["expected_vs_actual"]["status"] == "unavailable"
    assert "Required signals missing" in r.detector_status["expected_vs_actual"]["reason"]


def test_ml_only_alerts_never_raise_warning_status(toyota_sample):
    from ai.events import Alert, AnalysisResult
    s = RecordedFileSource(toyota_sample).read_session()
    # T13: the status follows the one case result. An approved expected-vs-actual alert is a medium-confidence
    # finding, so it raises Attention but never Warning. (A single low-confidence model blip raises nothing,
    # exactly as the screen's headline already did.)
    ml = Alert(10, 20, "warning", "model:expected_vs_actual", "ml_anomaly", ["rpm"], "x")
    approved = {"expected_vs_actual": {"status": "ok", "approval": "approved"}}   # even an approved model ...
    assert overall_status(AnalysisResult([ml], {}, approved, {}, {}), s) == "Attention"   # ... stays at Attention
    rule = Alert(10, 20, "warning", "rule:coolant_high", "heuristic_rule", ["coolant_temp_c"], "x")
    assert overall_status(AnalysisResult([ml, rule], {}, approved, {}, {}), s) == "Warning"
    assert overall_status(AnalysisResult([ml], {}, {}, {}, {}), s) == "Normal"   # unapproved: not in the status


def test_insufficient_data_status():
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    s = NormalizedSession(frame(20, rpm=800), SessionMetadata("x", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    from ai.events import AnalysisResult
    assert overall_status(None, s) == "Not Analysed"
    assert overall_status(AnalysisResult([], {}, {"rules": {"status": "ok"}}, {}, {}), s) == "Insufficient Data"


def test_synthetic_demo_is_labelled_and_deterministic():
    a = SyntheticDemoDataSource().read_session()
    b = SyntheticDemoDataSource().read_session()
    pd.testing.assert_frame_equal(a.data, b.data)
    assert a.meta.origin.value == "synthetic"
    assert any("SYNTHETIC" in n for n in a.meta.notes)
    r = run_analysis(a, ModelRegistry())
    assert all(x.origin == "synthetic" for x in r.alerts)
    kinds = {x.detector for x in r.alerts}
    assert {"rule:coolant_high", "rule:charging_voltage_low", "rule:rpm_stuck"} <= kinds
