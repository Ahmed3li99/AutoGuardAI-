"""T17, Technical details (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found."""
import numpy as np
import pandas as pd
import pytest

from ai.events import Alert, AnalysisResult, DetectorScores
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def _session():
    t = np.arange(300.0)
    data = pd.DataFrame({"t_s": t, "rpm": 800.0 + t, "coolant_temp_c": np.where(t >= 200, 112.0, 90.0)})
    return NormalizedSession(data, SessionMetadata("trip.csv", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))


def _result(alerts=True):
    found = [Alert(200, 299, "warning", "rule:coolant_high", "heuristic_rule", ["coolant_temp_c"], "coolant high",
                   values={"coolant_temp_c": 112.0})] if alerts else []
    scores = {"expected_vs_actual": DetectorScores(list(np.arange(300.0)), [0.5] * 300,
                                                   {"attention": 1.0, "warning": 1.5})}
    status = {"rules": {"status": "ok", "kind": "heuristic_rule", "version": "rules-v1"},
              "expected_vs_actual": {"status": "ok", "kind": "ml_anomaly", "version": "m1"}}
    return AnalysisResult(found, scores, status, {"rules": 0.01}, {})


@pytest.fixture
def tech(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("ar")
    state = AppState(Repository(connect(tmp_path / "t.sqlite3")))
    pages = []

    def open_page():
        from app.pages.ai_page import AIPage
        page = AIPage(state)
        page.resize(1100, 760)
        page.show()
        pages.append(page)
        return page
    yield state, open_page
    for p in pages:
        p.close()
    set_lang(previous)


def _cells(table, column):
    heads = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    c = heads.index(column)
    return [table.item(r, c).text() for r in range(table.rowCount())]


def test_without_a_trip_it_does_not_ask_to_press_a_disabled_button(tech):
    from app.i18n import tr
    _, open_page = tech
    page = open_page()
    note = page.status_tbl.item(0, 0).text()
    assert not page.b_run.isEnabled() and tr("analyse") not in note and note == tr("no_trip")


def test_an_analysis_without_alerts_says_so(tech):
    state, open_page = tech
    state.set_session(_session(), None, None)
    state.result = _result(alerts=False)
    page = open_page()
    assert page.alert_tbl.rowCount() == 1 and "مفيش تنبيهات" in page.alert_tbl.item(0, 0).text()


def test_severity_status_and_kind_are_written_in_the_interface_language(tech):
    from app.i18n import tr
    state, open_page = tech
    state.set_session(_session(), None, None)
    state.result = _result()
    page = open_page()
    assert _cells(page.alert_tbl, "الشدة") == [tr("sev_warning")]       # words, not only a colour
    assert set(_cells(page.status_tbl, "الحالة")) == {"اشتغل"}
    assert "قاعدة" in _cells(page.status_tbl, "النوع")


def test_threshold_lines_are_labelled_not_only_coloured(tech):
    import pyqtgraph as pg

    from app.i18n import tr
    state, open_page = tech
    state.set_session(_session(), None, None)
    state.result = _result()
    page = open_page()
    labels = [item.textItem.toPlainText() for item in page.score_plot.scene().items()
              if isinstance(item, pg.InfLineLabel)]
    assert tr("sev_attention") in labels and tr("sev_warning") in labels


def test_the_evidence_names_signals_and_severity_in_words(tech, qapp):
    from app.i18n import tr
    from app.widgets.common import signal_label
    state, open_page = tech
    state.set_session(_session(), None, None)
    state.result = _result()
    page = open_page()
    # through the selection model: selectRow() depends on keyboard-modifier state other tests can leave behind
    from PySide6.QtCore import QItemSelectionModel
    page.alert_tbl.selectionModel().select(page.alert_tbl.model().index(0, 0),
                                           QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
    qapp.processEvents()
    text = page.ev_text.toPlainText()
    assert tr("sev_warning") in text and signal_label("coolant_temp_c") in text
    assert "coolant_temp_c=" not in text


def test_the_busy_line_never_shows_internal_codes(tech):
    from app.i18n import tr
    state, open_page = tech
    page = open_page()
    state.busy_changed.emit(True, "analysing")
    assert page.busy.text() == tr("analysing")
    state.busy_changed.emit(False, "done:3")
    assert page.busy.text() == "" and not page.b_run.isEnabled()        # still no trip to analyse


def _select_first_alert(page, qapp):
    from PySide6.QtCore import QItemSelectionModel
    page.alert_tbl.selectionModel().select(page.alert_tbl.model().index(0, 0),
                                           QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
    qapp.processEvents()
    return page.ev_text.toPlainText()


def test_in_arabic_the_evidence_explains_the_alert_in_arabic_and_keeps_the_checks_text(tech, qapp):
    from ai.explain import finding_of, findings
    state, open_page = tech
    state.set_session(_session(), None, None)
    state.result = _result()
    page = open_page()
    text = _select_first_alert(page, qapp)
    found = finding_of(state.result.alerts[0], findings(state.result, state.session))
    assert found is not None and found.ar["what"] in text           # the same words as the results screen
    assert "نص الفحص زي ما هو (بالإنجليزي)" in text and "coolant high" in text


def test_in_english_the_evidence_shows_the_checks_text_only(tech, qapp):
    from app.i18n import set_lang
    state, open_page = tech
    set_lang("en")
    state.set_session(_session(), None, None)
    state.result = _result()
    text = _select_first_alert(open_page(), qapp)
    assert "coolant high" in text and "نص الفحص" not in text


def test_a_research_alert_marks_its_english_text_in_arabic(tech, qapp):
    state, open_page = tech
    state.set_session(_session(), None, None)
    res = _result(alerts=False)
    res.alerts.append(Alert(10, 20, "attention", "model:expected_vs_actual", "ml_anomaly", ["rpm"],
                            "rpm < expected", values={"rpm": 900.0}))
    state.result = res                       # the model is research, so this alert is in no finding
    text = _select_first_alert(open_page(), qapp)
    assert "نص الفحص زي ما هو (بالإنجليزي)" in text and "rpm < expected" in text   # escaped, not lost as a tag


def test_status_notes_and_approval_are_written_in_arabic(tech):
    state, open_page = tech
    state.set_session(_session(), None, None)
    res = _result()
    res.detector_status["expected_vs_actual"].update(
        status="insufficient_data", reason="Only 42 s with all required signals (< 60).", approval="research")
    res.detector_status["consistency"] = {"status": "error", "kind": "data_consistency",
                                          "reason": "ValueError: boom"}
    state.result = res
    page = open_page()
    notes = _cells(page.status_tbl, "السبب / ملاحظة")
    assert "42 ثانية بس فيها كل الإشارات المطلوبة (أقل من 60)." in notes
    assert "ValueError: boom" in notes                               # an unlisted note is kept as written
    assert "لأ (بحثي)" in _cells(page.status_tbl, "في الحكم")
    assert "حصل خطأ" in _cells(page.status_tbl, "الحالة")


@pytest.mark.parametrize("note", [
    "not loaded", "Model file not found (run training script).", "Required signals missing: ['rpm']",
    "No calibrated threshold.", "Only 5 s with all required signals (< 60).",
    ("Threshold was calibrated on 'toyota_carobd' data; this session is 'unknown', so the score scale is "
     "UNCALIBRATED here."),
    "Hybrid/electric car profile: 'moving with 0 RPM' is not checked.", "Trained with scikit-learn 1.9.1",
])
def test_every_known_status_note_has_arabic_words(note):
    import re

    from ai.explain import detector_note
    arabic = detector_note(note, "ar")
    assert arabic != note and re.search(r"[؀-ۿ]", arabic)
    assert detector_note(note, "en") == note


@pytest.mark.parametrize("ledger", [
    {"error": "bad json", "models": {}}, {"models": {}}, {"models": {"m": []}},
    {"models": {"m": {"status": "approved", "versions": "v1"}}},
    {"models": {"m": {"status": "approved", "versions": ["v1"]}}}])
def test_every_approval_reason_the_gate_gives_has_arabic_words(ledger):
    """Built from ai/approvals.approval itself, so a reworded reason fails here instead of showing English."""
    import re

    from ai.approvals import approval
    from ai.explain import detector_note
    reason = approval("m", "v2", ledger)["reason"]
    assert re.search(r"[؀-ۿ]", detector_note(reason, "ar")), reason


def test_a_research_models_row_says_why_it_is_not_in_the_verdict(tech):
    state, open_page = tech
    state.set_session(_session(), None, None)
    res = _result()
    res.detector_status["expected_vs_actual"].update(approval="research",
                                                     approval_reason="Not listed in the approval ledger.")
    state.result = res
    assert "مش مذكور في سجل الاعتماد." in _cells(open_page().status_tbl, "السبب / ملاحظة")
