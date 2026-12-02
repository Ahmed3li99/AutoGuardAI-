"""Audit regressions for failed code requests and measured standstill coverage."""
import numpy as np
import pandas as pd
import pytest

from ai.case_result import axis_lines, build_case_result
from ai.events import AnalysisResult
from ai.explain import diagnostic_summary, scan_brief, trip_summary
from core.analytics.motion import observed_context
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
from database.connection import connect
from database.repositories import Repository
from reporting.csv_export import case_result_frame, diagnostic_scan_frame


def stopped_session(scan):
    data = pd.DataFrame({"t_s": np.arange(451.0), "speed_kmh": 0.0, "rpm": 700.0, "coolant_temp_c": 85.0})
    meta = SessionMetadata("audit", DataOrigin.LIVE_OBD, TimeBasis.RELATIVE_RECORDED, diagnostic_scan=scan)
    return NormalizedSession(data, meta)


def test_failed_stored_scan_with_good_samples_stays_incomplete_everywhere(qapp, tmp_path):
    from PySide6.QtWidgets import QLabel

    from app.i18n import lang, set_lang
    from app.pages.results_page import ResultsPage
    from app.state import AppState
    from reporting.pdf_export import build_pdf_report

    pymupdf = pytest.importorskip("pymupdf")
    scan = {"status": "failed", "codes": [], "pending": {"status": "ok", "codes": []},
            "permanent": {"status": "unsupported", "codes": []}, "mil": False, "mil_status": "ok"}
    quality = {"status": "OK", "signals": [{"name": "speed_kmh", "missing_rate": 0.0}], "n_gaps": 0}
    repo = Repository(connect(tmp_path / "audit.sqlite3"))
    sid = repo.save_session(stopped_session(scan), quality)
    session, quality = repo.load_session(sid)
    case = build_case_result([], None, session, quality)
    assert (case.status, case.level) == ("Diagnostic scan incomplete", "none")
    assert case.completeness["partial"] and case.data_quality["valid_share"] == 1.0
    assert "1 of 3" in dict(axis_lines(case, "en"))["Check completeness"]
    brief = scan_brief({"diagnostic_scan": scan}, "en")
    assert "Stored scan incomplete" in brief and "No codes returned by the pending scan" in brief
    csv = diagnostic_scan_frame(session)
    assert csv["kind_status"].tolist() == ["failed", "ok", "unsupported"] and csv["code"].isna().all()
    summary = case_result_frame(case, session).iloc[0]
    assert summary["scan_part_status"] == "stored=failed;pending=ok;permanent=unsupported"
    assert summary["stationary_s"] == summary["idle_s"] == summary["warm_s"] == 450
    prior_language = lang()
    try:
        set_lang("en")
        state = AppState(repo)
        state.set_session(session, quality, sid)
        page = ResultsPage(state, lambda: None)
        qapp.processEvents()
        labels = " ".join(label.text() for label in page.findChildren(QLabel))
        assert "Diagnostic scan incomplete" in labels and "Observed standstill" in labels and "07:30" in labels
        page.close()
    finally:
        set_lang(prior_language)
    pdf = build_pdf_report(tmp_path / "audit.pdf", session, quality, None, sid, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(page.get_text() for page in doc).split())
    assert "Diagnostic scan incomplete" in text and "permanent-code scan was incomplete" in text
    assert "Observed standstill" in text and "07:30" in text


def test_partial_request_keeps_verified_codes_per_responder_plus_permanent_code():
    scan = {"status": "partial", "codes": ["P0300", "P0300"], "pending": {"status": "failed", "codes": ["P0400"]},
            "permanent": {"status": "ok", "codes": ["P0171"]}, "mil": False, "mil_status": "ok",
            "details": [{"kind": "stored", "code": "P0300", "tx_id": 0x7E8},
                        {"kind": "stored", "code": "P0300", "tx_id": 0x7E9}]}
    session = stopped_session(scan)
    case = build_case_result([], None, session, None)
    assert case.status == "Attention" and case.completeness["partial"]
    assert [(row["code"], row["tx_id"]) for row in case.conclusions] == [
        ("P0300", 0x7E8), ("P0300", 0x7E9), ("P0171", None)]
    summary = diagnostic_summary(session, "en")
    assert all(evidence in summary for evidence in ("P0300", "P0171", "7E8", "7E9", "pending-code scan was incomplete"))
    assert "P0400" not in summary
    exported = diagnostic_scan_frame(session)
    assert exported["kind_status"].tolist() == ["partial", "partial", "partial", "failed", "ok"]
    assert exported["code"].dropna().tolist() == ["P0300", "P0300", "P0171"]


def test_observed_context_excludes_dropped_samples_and_speed_transitions():
    session = stopped_session(None)
    session.data = pd.DataFrame({
        "t_s": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 19, 20],
        "speed_kmh": [0, 0, 0, 0, np.nan, np.nan, 15, 15, 0, 0, 0, 0],
        "rpm": [0, 0, 700, 700, 700, 700, 1500, 1500, 700, 700, 700, 700],
        "coolant_temp_c": [20, 20, 20, 20, 45, 45, 70, 70, 82, 82, 85, 85],
    })
    context = observed_context(session)
    assert context["stationary_engine_off_s"] == 1
    assert context["driving_s"] == 1 and context["stationary_s"] == 5 and context["motion_unknown_s"] == 14
    assert context["cold_s"] == 1 and context["warming_s"] == 3 and context["warm_s"] == 2
    rows = {en: value for _, en, value in trip_summary(session)}
    assert rows["Avg speed while observed moving"] == "15.0 km/h"
    assert rows["Top speed"] == "15 km/h" and rows["Assessment window"] == "Short session"
    session.meta.time_basis = TimeBasis.SYNTHETIC_CLOCK
    assert observed_context(session) is None


def test_stationary_live_session_does_not_claim_road_coverage():
    session = stopped_session({"status": "ok", "codes": [], "mil": False})
    result = AnalysisResult([], {}, {"rules": {"status": "ok"}, "consistency": {"status": "ok"}}, {}, {})
    case = build_case_result([], result, session, None)
    assert (case.status, case.level, case.headline["en"]) == ("Limited operating context", "none", "Stationary check")
    assert "Driving conditions" in case.headline["en_sub"]
