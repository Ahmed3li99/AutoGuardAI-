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
