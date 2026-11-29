"""Approval gate (R12, R27): only models approved in models/approvals.json may shape the user's verdict."""
import json

import pytest

from ai.approvals import APPROVALS_PATH, MODEL_DETECTORS, approval, decision_alerts, in_decision, load_ledger
from ai.events import Alert, AnalysisResult
from ai.explain import checks_ran, coverage, findings, verdict
from ai.model_registry import ModelRegistry
from ai.pipeline import overall_status, run_analysis
from core.data_sources.synthetic_demo import SyntheticDemoDataSource
from core.paths import MODELS_DIR

needs_nbm = pytest.mark.skipif(not (MODELS_DIR / "normal_behavior" / "nbm.joblib").exists(),
                               reason="model not trained")


def _model_alert(name="expected_vs_actual", version="v-test"):
    return Alert(10, 40, "attention", f"model:{name}", "ml_anomaly", ["coolant_temp_c"], "model alert",
                 peak_score=5.0, threshold=1.0, model_version=version)


def _rule_alert():
    return Alert(100, 140, "warning", "rule:coolant_high", "heuristic_rule", ["coolant_temp_c"], "rule alert")


def test_ledger_records_every_model_with_a_reason_and_approves_none():
    ledger = load_ledger()
    assert APPROVALS_PATH.exists() and "error" not in ledger
    expected = {"expected_vs_actual": "research", "isolation_forest": "disabled", "moment": "disabled"}   # T3
    for name in MODEL_DETECTORS:
        entry = ledger["models"][name]
        assert entry["status"] == expected[name] and entry["reason"] and entry["decided"]
        assert approval(name, "anything", ledger)["status"] == expected[name]
        assert not in_decision(name, {"approval": expected[name]})


def test_unreadable_or_missing_ledger_fails_closed(tmp_path):
    bad = tmp_path / "approvals.json"
    bad.write_text("{not json", encoding="utf-8")
    for path in (bad, tmp_path / "missing.json"):
        ledger = load_ledger(path)
        assert ledger["error"]
        verdict_ = approval("expected_vs_actual", "v-test", ledger)
        assert verdict_["status"] == "research" and "ledger" in verdict_["reason"]


def test_approval_needs_the_exact_version():
    ledger = {"models": {"expected_vs_actual": {"status": "approved", "versions": ["v-test"],
                                                "scope": "test", "reason": "passed", "decided": "2026-11-27"}}}
    assert approval("expected_vs_actual", "v-test", ledger)["status"] == "approved"
    assert approval("expected_vs_actual", "v-other", ledger)["status"] == "approved_unavailable"
    assert approval("expected_vs_actual", None, ledger)["status"] == "approved_unavailable"
    assert approval("isolation_forest", "v-test", ledger)["status"] == "research"


def test_research_alerts_stay_out_of_findings_verdict_and_status():
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    status = {"rules": {"status": "ok", "kind": "heuristic_rule"},
              "expected_vs_actual": {"status": "ok", "kind": "ml_anomaly", "version": "v-test",
                                     "approval": "research"}}
    result = AnalysisResult([_model_alert()], {}, status, {}, {})
    assert decision_alerts(result) == []
    assert findings(result, session) == []
    assert verdict([], result, session)["level"] == "ok"
    assert overall_status(result, session) == "Normal"
    assert checks_ran(result) == (["rules"], [])


def test_legacy_run_without_approval_marks_is_treated_as_research():
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    status = {"rules": {"status": "ok"}, "isolation_forest": {"status": "ok", "version": "old"}}
    result = AnalysisResult([_model_alert("isolation_forest", "old"), _rule_alert()], {}, status, {}, {})
    assert [a.detector for a in decision_alerts(result)] == ["rule:coolant_high"]
    assert all(not d.startswith("model:") for f in findings(result, session) for d in f.detectors)


def test_approved_model_reaches_the_verdict():
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    status = {"rules": {"status": "ok"},
              "expected_vs_actual": {"status": "ok", "version": "v-test", "approval": "approved"}}
    result = AnalysisResult([_model_alert()], {}, status, {}, {})
    assert decision_alerts(result) == result.alerts
    assert findings(result, session)
    assert set(checks_ran(result)[0]) == {"rules", "expected_vs_actual"}


@needs_nbm
def test_pipeline_marks_models_research_and_keeps_their_alerts_for_inspection():
    session = SyntheticDemoDataSource().read_session()
    result = run_analysis(session, ModelRegistry())
    assert set(MODEL_DETECTORS) & set(result.detector_status) == {"expected_vs_actual"}   # IF and MOMENT removed (T3)
    assert result.detector_status["expected_vs_actual"]["approval"] == "research"
    model_alerts = [a for a in result.alerts if a.detector.startswith("model:")]
    assert model_alerts, "the demo trip should still produce model alerts for technical review"
    assert all(not a.detector.startswith("model:") for a in decision_alerts(result))
    assert all(not d.startswith("model:") for f in findings(result, session) for d in f.detectors)
    assert verdict(findings(result, session), result, session)["level"] == "warning"   # the rules still fire
    assert result.config["approval_gate"]["version"] == "approval-gate-v1"


@needs_nbm
def test_gate_passes_an_approved_version_through_the_pipeline(tmp_path):
    session = SyntheticDemoDataSource().read_session()
    registry = ModelRegistry()
    version = registry.expected_vs_actual(session.signals).version
    ledger = tmp_path / "approvals.json"
    ledger.write_text(json.dumps({"models": {"expected_vs_actual": {
        "status": "approved", "versions": [version], "scope": "test", "reason": "test", "decided": "2026-11-27"}}}),
        encoding="utf-8")
    result = run_analysis(session, registry, ledger_path=ledger)
    assert result.detector_status["expected_vs_actual"]["approval"] == "approved"
    assert any(a.detector == "model:expected_vs_actual" for a in decision_alerts(result))


def test_approved_model_that_did_not_run_makes_the_verdict_partial():
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    status = {"rules": {"status": "ok"},
              "expected_vs_actual": {"status": "ok", "version": "v-old", "approval": "approved_unavailable"}}
    result = AnalysisResult([_model_alert(version="v-old")], {}, status, {}, {})
    assert decision_alerts(result) == []                  # the wrong version never reaches the verdict
    assert checks_ran(result) == (["rules"], ["expected_vs_actual"])
    assert verdict([], result, session)["partial"]
    assert overall_status(result, session) == "Normal (partial check)"


def test_coverage_says_no_model_is_part_of_the_verdict():
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    status = {"rules": {"status": "ok"},
              "expected_vs_actual": {"status": "ok", "version": "v-test", "approval": "research"}}
    rows = coverage(AnalysisResult([], {}, status, {}, {}), session, None)
    model_row = next(r for r in rows if r["en"] == "Models in the verdict")
    assert "none approved" in model_row["value_en"] and model_row["ok"] is None
    assert not any(r["en"] in ("Model fit for this car", "Trip long enough for the models?") for r in rows)


# REV-001 (tasks/reviews.md): a malformed ledger must never approve anything, and never crash the analysis.
@pytest.mark.parametrize("text", ["[]", "null", '"approved"', '{"models": []}', '{"models": {"moment": "approved"}}'])
def test_malformed_ledger_structure_fails_closed(tmp_path, text):
    path = tmp_path / "approvals.json"
    path.write_text(text, encoding="utf-8")
    ledger = load_ledger(path)
    decision = approval("moment", "v1", ledger)
    assert decision["status"] == "research" and decision["reason"]


@pytest.mark.parametrize("versions", ["v10", [10], None, {"v1": True}])
def test_approved_entry_with_invalid_versions_is_not_approved(versions):
    ledger = {"models": {"moment": {"status": "approved", "versions": versions}}}
    for version in ("v1", "v10"):
        decision = approval("moment", version, ledger)
        assert decision["status"] == "research" and "versions" in decision["reason"]


def test_version_match_is_exact_not_substring():
    ledger = {"models": {"moment": {"status": "approved", "versions": ["v10"]}}}
    assert approval("moment", "v10", ledger)["status"] == "approved"
    assert approval("moment", "v1", ledger)["status"] == "approved_unavailable"


@needs_nbm
def test_analysis_runs_on_rules_when_the_ledger_is_malformed(tmp_path):
    path = tmp_path / "approvals.json"
    path.write_text("[]", encoding="utf-8")
    session = SyntheticDemoDataSource().read_session()
    result = run_analysis(session, ModelRegistry(), ledger_path=path)
    assert result.config["approval_gate"]["ledger_error"]
    assert result.detector_status["expected_vs_actual"]["approval"] == "research"
    assert verdict(findings(result, session), result, session)["level"] == "warning"   # rules still decide


# REV-002 (tasks/reviews.md): the history counter shown to the user counts verdict alerts only.
def test_history_counter_ignores_research_alerts_after_reopen(tmp_path):
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    from database.connection import connect
    from database.repositories import Repository

    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    db = tmp_path / "history.sqlite3"
    repo = Repository(connect(db))
    research = {"rules": {"status": "ok"}, "moment": {"status": "ok", "version": "m1", "approval": "research"}}
    sid = repo.save_session(session)
    repo.save_analysis(sid, AnalysisResult([_model_alert("moment", "m1")], {}, research, {}, {}))
    legacy_sid = repo.save_session(session)          # a run saved before approvals were recorded
    repo.save_analysis(legacy_sid, AnalysisResult([_model_alert("moment", "m1")], {},
                                                  {"rules": {"status": "ok"}, "moment": {"status": "ok"}}, {}, {}))
    repo.conn.close()

    repo = Repository(connect(db))
    counts = dict(zip(repo.list_sessions()["id"], repo.list_sessions()["n_alerts"]))
    assert counts[sid] == 0 and counts[legacy_sid] == 0
    _, stored = repo.load_latest_analysis(sid)
    assert [a.detector for a in stored.alerts] == ["model:moment"]   # still there for technical review

    repo.save_analysis(sid, AnalysisResult([_model_alert("moment", "m1"), _rule_alert()], {}, research, {}, {}))
    assert dict(zip(repo.list_sessions()["id"], repo.list_sessions()["n_alerts"]))[sid] == 1
    approved = {"rules": {"status": "ok"}, "moment": {"status": "ok", "version": "m1", "approval": "approved"}}
    repo.save_analysis(sid, AnalysisResult([_model_alert("moment", "m1"), _rule_alert()], {}, approved, {}, {}))
    assert dict(zip(repo.list_sessions()["id"], repo.list_sessions()["n_alerts"]))[sid] == 2


def test_first_expected_range_candidate_is_recorded_as_research():
    # T12: decision recorded in the ledger; both variants stay out of the verdict
    ledger = load_ledger()
    entry = ledger["models"]["expected_range_rpm"]
    assert entry["status"] == "research" and entry["reason"] and entry["decided"]
    for version in ("expected-range-rpm-qr-speed_only-v1", "expected-range-rpm-qr-trip_history-v1"):
        assert version in entry["versions_reviewed"]
        assert approval("expected_range_rpm", version, ledger)["status"] == "research"
