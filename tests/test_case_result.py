"""T13 (tasks/T13-case-result-spec-AR.md): one versioned result per case (plan layer 9, R12, R22).
The screen, the PDF, the CSV and the self-test read the same object; its four axes stay separate."""
import json

import numpy as np
import pandas as pd
import pytest

from ai.case_result import RESULT_VERSION, build_case_result
from ai.events import Alert, AnalysisResult
from ai.explain import findings
from ai.pipeline import overall_status
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis

OK = {"rules": {"status": "ok"}, "consistency": {"status": "ok"}}


def _session(n=600, scan=None, **cols):
    data = {"t_s": np.arange(n, dtype=float), "rpm": 800.0, "speed_kmh": 0.0, "coolant_temp_c": 90.0, **cols}
    meta = SessionMetadata("test", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED, diagnostic_scan=scan)
    return NormalizedSession(pd.DataFrame(data), meta)


def _case(alerts, session, status=OK, quality=None):
    result = AnalysisResult(alerts, {}, status, {}, {})
    return build_case_result(findings(result, session), result, session, quality), result


def _rule(t0=100, t1=130):
    return Alert(t0, t1, "warning", "rule:coolant_high", "heuristic_rule", ["coolant_temp_c"], "coolant high")


def _scan(stored=(), pending=(), mil=None, stored_status="ok", pending_status="ok"):
    return {"status": stored_status, "codes": list(stored),
            "pending": {"status": pending_status, "codes": list(pending)},
            "details": [{"code": c, "description": "", "definition": "none", "module": None, "kind": k}
                        for k, cs in (("stored", stored), ("pending", pending)) for c in cs],
            "mil": mil, "scanned_at": "2026-11-28T00:00:00+00:00", "source": "obd:COM5"}


# ---- one status rule -----------------------------------------------------------------------------
@pytest.mark.parametrize("alerts,status,expected", [
    ([_rule()], OK, "Warning"),
    ([Alert(10, 20, "warning", "model:expected_vs_actual", "ml_anomaly", ["rpm"], "x")],
     {**OK, "expected_vs_actual": {"status": "ok", "approval": "approved"}}, "Attention"),
    ([Alert(10, 20, "warning", "model:moment", "ml_anomaly", ["rpm"], "x")],         # one low-confidence blip:
     {**OK, "moment": {"status": "ok", "approval": "approved"}}, "Normal"),        # the headline ignores it
    ([Alert(10, 20, "warning", "model:moment", "ml_anomaly", ["rpm"], "x")], OK, "Normal"),     # research model
    ([], {**OK, "expected_vs_actual": {"status": "unavailable", "approval": "approved"}}, "Normal (partial check)"),
    ([], OK, "Normal"),
])
def test_status_and_headline_come_from_one_rule(alerts, status, expected):
    session = _session()
    case, result = _case(alerts, session, status)
    assert case.status == expected and overall_status(result, session) == expected
    assert case.level == {"Warning": "warning", "Attention": "attention"}.get(expected, "ok")


def test_other_states_have_one_status():
    short = _session(20)
    assert build_case_result([], None, short, None).status == "Not Analysed"
    assert _case([], short)[0].status == "Insufficient Data"
    assert _case([], _session(scan=_scan(stored_status="failed")))[0].status == "Diagnostic scan incomplete"
    assert _case([], _session(scan=_scan(stored=["P0300"])))[0].status == "Attention"
    empty = NormalizedSession(pd.DataFrame({"t_s": np.arange(10.0)}),
                              SessionMetadata("x", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    assert build_case_result([], None, empty, None).status == "Insufficient Data"


# ---- four separate axes ------------------------------------------------------------------------------
def test_scan_completeness_and_severity_are_reported_apart():
    case, _ = _case([_rule()], _session(scan=_scan(pending_status="failed")))
    assert case.level == "warning" and case.severity["level"] == "warning"
    assert case.severity["basis"] == ["limit_rule"]
    assert case.completeness["scan"]["state"] == "incomplete"
    assert [p["status"] for p in case.completeness["scan"]["parts"]] == ["ok", "failed"]
    assert case.completeness["partial"] is True


def test_data_quality_is_its_own_axis_and_unknown_without_a_report():
    case, _ = _case([], _session())
    assert case.data_quality["status"] == "unknown" and case.data_quality["valid_share"] is None
    quality = {"status": "Warnings", "n_gaps": 2, "warnings": ["gap"],
               "signals": [{"name": "rpm", "missing_rate": 0.0}, {"name": "coolant_temp_c", "missing_rate": 0.5}]}
    case, _ = _case([], _session(), quality=quality)
    assert case.data_quality["status"] == "Warnings" and case.data_quality["n_gaps"] == 2
    assert case.data_quality["valid_share"] == pytest.approx(0.75)
    assert case.data_quality["poor_signals"] == ["coolant_temp_c"]
    assert case.level == "ok"                                 # data quality does not change severity


def test_cause_confidence_is_not_assessed_until_a_diagnosis_layer_exists():
    case, _ = _case([_rule()], _session())
    assert case.cause["confidence"] == "not_assessed" and case.cause["en"]
    assert "health" not in json.dumps(case.to_dict()).lower()              # no car-health percentage (R22)


# ---- evidence and conflicts ------------------------------------------------------------------------------
def test_each_conclusion_names_its_evidence():
    case, _ = _case([_rule()], _session(scan=_scan(stored=["P0300"], pending=["P0171"], mil=True)))
    finding = next(c for c in case.conclusions if c["kind"] == "finding")
    assert finding["detectors"] == ["rule:coolant_high"] and finding["signals"] == ["coolant_temp_c"]
    assert (finding["t_start_s"], finding["t_end_s"]) == (100, 130) and finding["detection_confidence"] == "high"
    codes = [(c["code"], c["scan_kind"], c["source"]) for c in case.conclusions if c["kind"] == "code"]
    assert codes == [("P0300", "stored", "obd:COM5"), ("P0171", "pending", "obd:COM5")]


def test_mil_without_any_code_is_kept_as_a_conflict():
    case, _ = _case([], _session(scan=_scan(mil=True)))
    assert [c["kind"] for c in case.conflicts] == ["mil_without_code"]
    assert case.conflicts[0]["impact_en"]
    assert not _case([], _session(scan=_scan(mil=True, stored=["P0300"])))[0].conflicts


def test_finding_on_poor_data_is_a_conflict_not_a_silent_downgrade():
    quality = {"status": "OK", "n_gaps": 0, "signals": [{"name": "coolant_temp_c", "missing_rate": 0.4}]}
    case, _ = _case([_rule()], _session(), quality=quality)
    assert [c["kind"] for c in case.conflicts] == ["finding_on_poor_data"]
    assert case.level == "warning"                            # the conflict is shown, not averaged away


def test_a_limit_rule_and_a_sensor_doubt_in_one_finding_are_both_kept():
    doubt = Alert(110, 112, "attention", "consistency:coolant_temp_c_spike", "data_consistency",
                  ["coolant_temp_c"], "s")
    case, _ = _case([_rule(), doubt], _session())
    assert "rule_and_sensor_doubt" in [c["kind"] for c in case.conflicts]
    finding = next(c for c in case.conclusions if c["kind"] == "finding")
    assert set(finding["detectors"]) == {"rule:coolant_high", "consistency:coolant_temp_c_spike"}


def test_result_is_versioned_and_serialisable():
    case, _ = _case([_rule()], _session(scan=_scan(mil=True)))
    d = json.loads(json.dumps(case.to_dict()))
    assert d["version"] == RESULT_VERSION == "case-result-v1"
    assert set(d) >= {"status", "level", "headline", "completeness", "data_quality", "severity", "cause",
                      "conclusions", "conflicts"}


# ---- every consumer reads the same object ----------------------------------------------------------------
def test_csv_has_a_summary_row_and_one_row_per_conclusion(tmp_path):
    from reporting.csv_export import case_result_frame, export_result_csv
    session = _session(scan=_scan(stored=["P0300"]))
    case, _ = _case([_rule()], session)
    df = case_result_frame(case, session, 7)
    assert list(df["row"]) == ["summary", "finding", "code"]
    top = df.iloc[0]
    assert (top["status"], top["result_version"], top["session_id"]) == ("Warning", RESULT_VERSION, 7)
    assert top["scan_state"] == "complete" and top["cause_confidence"] == "not_assessed"
    assert df.iloc[2]["code"] == "P0300"
    path = export_result_csv(case, session, tmp_path / "result.csv", 7)
    assert pd.read_csv(path).iloc[0]["status"] == "Warning"


def test_pdf_and_screen_show_the_case_result(tmp_path, qapp):
    pymupdf = pytest.importorskip("pymupdf")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QLabel

    from app.i18n import lang, set_lang
    from app.pages.results_page import ResultsPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    from reporting.pdf_export import build_pdf_report

    session = _session(scan=_scan(mil=True))
    result = AnalysisResult([_rule()], {}, OK, {}, {})
    case = build_case_result(findings(result, session), result, session, None)
    pdf = build_pdf_report(tmp_path / "r.pdf", session, None, result, 1, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert case.headline["en"] in text and RESULT_VERSION in text
    assert "MIL on but no trouble code" in text and "Cause" in text

    state = AppState(Repository(connect(tmp_path / "s.sqlite3")))
    state.set_session(session, None, None)
    state.result, state.findings = result, findings(result, session)
    previous = lang()
    try:
        set_lang("en")
        page = ResultsPage(state, lambda: None)
        qapp.processEvents()
        texts = " ".join(label.text() for label in page.findChildren(QLabel))
        assert case.headline["en"] in texts and "MIL on but no trouble code" in texts
        page.close()
    finally:
        set_lang(previous)


@pytest.mark.parametrize("scan,basis,conflict", [                       # REV-016
    (_scan(mil=True), ["mil_on"], True),                                 # lamp alone, scans read no code
    (_scan(stored=["P0300"]), ["scan_codes"], False),                    # code alone
    (_scan(stored=["P0300"], mil=True), ["mil_on", "scan_codes"], False),
])
def test_severity_basis_names_the_lamp_and_the_codes_apart(scan, basis, conflict, tmp_path):
    from ai.case_result import axis_lines
    from reporting.csv_export import case_result_frame
    session = _session(scan=scan)
    case, _ = _case([], session)
    assert case.status == "Attention" and case.severity["basis"] == basis
    assert ("mil_without_code" in [c["kind"] for c in case.conflicts]) is conflict
    severity_line = dict(axis_lines(case, "en"))["Severity"]
    assert ("trouble codes" in severity_line) is ("scan_codes" in basis)
    assert ("MIL on" in severity_line) is ("mil_on" in basis)
    df = case_result_frame(case, session)
    assert df.iloc[0]["severity_basis"] == ";".join(basis)
    assert (df["row"] == "code").sum() == len(scan["codes"])


@pytest.mark.parametrize("language", ["ar", "en"])
def test_result_csv_from_the_report_page_follows_the_chosen_language(language, tmp_path, qapp):   # REV-019
    pytest.importorskip("PySide6")
    from app.pages.report_page import ReportPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    session = _session()
    result = AnalysisResult([_rule()], {}, OK, {}, {})
    state = AppState(Repository(connect(tmp_path / "s.sqlite3")))
    state.set_session(session, None, None)
    state.result, state.findings = result, findings(result, session)
    page = ReportPage(state)
    page.rlang.setCurrentIndex(page.rlang.findData(language))
    out = tmp_path / f"result_{language}.csv"
    page._ask = lambda default, filt: str(out)
    page._done = lambda path: None
    page.export_result()
    df = pd.read_csv(out)
    case = build_case_result(state.findings, result, session, None)
    assert df.iloc[0]["headline"] == case.headline[language]
    assert df.iloc[1]["headline"] == state.findings[0].text(language)["title"]
    assert list(df.columns)[:3] == ["row", "session_id", "source"] and df.iloc[0]["status"] == "Warning"
    page.close()


def test_arabic_axis_lines_do_not_leak_english_status_words():
    quality = {"status": "Warnings", "n_gaps": 0, "signals": [{"name": "rpm", "missing_rate": 0.0}]}
    case, _ = _case([], _session(), quality=quality)
    line = dict(axis_lines_for(case, "ar"))["جودة البيانات"]
    assert "Warnings" not in line and "تحذيرات" in line
    assert dict(axis_lines_for(case, "en"))["Data quality"].startswith("Warnings")


def axis_lines_for(case, language):
    from ai.case_result import axis_lines
    return axis_lines(case, language)
