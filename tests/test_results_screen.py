"""T17, Results screen (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found."""
import numpy as np
import pandas as pd
import pytest

from ai.events import Alert, AnalysisResult
from ai.explain import findings
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def _session(scan=None):
    t = np.arange(600.0)
    data = pd.DataFrame({"t_s": t, "rpm": 800.0, "speed_kmh": 0.0, "coolant_temp_c": 90.0})
    return NormalizedSession(data, SessionMetadata("trip.csv", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED,
                                                   diagnostic_scan=scan))


def _result():
    alerts = [Alert(100 + 40 * i, 130 + 40 * i, "warning", "rule:coolant_high", "heuristic_rule",
                    ["coolant_temp_c"], "coolant high") for i in range(6)]
    alerts.append(Alert(10, 20, "attention", "model:moment", "ml_anomaly", ["rpm"], "x"))
    return AnalysisResult(alerts, {}, {"rules": {"status": "ok"}, "consistency": {"status": "ok"},
                                       "moment": {"status": "ok", "approval": "approved"}}, {}, {})


@pytest.fixture
def page(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.pages.results_page import ResultsPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("en")
    state = AppState(Repository(connect(tmp_path / "r.sqlite3")))
    session = _session({"status": "ok", "codes": [], "pending": {"status": "ok", "codes": []}, "details": [],
                        "mil": True, "scanned_at": "2026-11-28T00:00:00+00:00", "source": "obd:COM5"})
    state.set_session(session, None, None)
    state.result = _result()
    state.findings = findings(state.result, session)
    p = ResultsPage(state, lambda: None)
    p.resize(1200, 700)
    p.show()
    qapp.processEvents()
    yield p
    import shiboken6
    if shiboken6.isValid(p):                              # one test deletes the page itself
        p.close()
    set_lang(previous)


def _texts(p):
    from PySide6.QtWidgets import QAbstractButton, QLabel
    return [w.text() for w in p.findChildren(QLabel) + p.findChildren(QAbstractButton)]


def test_toggling_keeps_the_scroll_position(page, qapp):
    bar = page.scroll.verticalScrollBar()
    assert bar.maximum() > 200
    bar.setValue(bar.maximum() // 2)
    kept = bar.value()
    page._toggle_methods()
    qapp.processEvents()
    assert abs(page.scroll.verticalScrollBar().value() - kept) <= 2


def test_a_message_from_another_screen_does_not_rebuild_the_page(page, qapp):
    bar = page.scroll.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    body = page.scroll.widget()
    page.state.busy_changed.emit(False, "PDF saved")          # e.g. the report screen finished an export
    qapp.processEvents()
    assert page.scroll.widget() is body


def test_reliability_card_states_each_fact_once(page):
    texts = " ".join(_texts(page))
    for repeated in ("Checks that ran", "Valid data", "Trip long enough"):   # covered by the four result lines
        assert repeated not in texts
    for kept in ("Check completeness", "Data quality", "Severity", "Cause and next step", "Sensors available"):
        assert kept in texts


def test_conflicts_have_a_heading_not_only_a_colour(page):
    texts = _texts(page)
    assert "Conflicting evidence" in texts
    assert any("MIL on but no trouble code" in t for t in texts)


def test_section_headings_carry_no_decorative_icon_tiles(page):
    from PySide6.QtWidgets import QLabel
    tiles = [w for w in page.findChildren(QLabel) if w.pixmap() is not None and not w.pixmap().isNull()]
    assert len(tiles) <= 1 + len([1 for _ in page.findChildren(QLabel) if _.objectName() == "markIcon"])


def test_values_start_next_to_their_labels_in_both_directions(page):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel

    from app.i18n import set_lang
    set_lang("ar")                                       # the fixture restores the language afterwards
    page.rebuild()
    value = next(w for w in page.findChildren(QLabel) if w.text().startswith("3 من 8"))   # sensors available
    assert value.alignment() & Qt.AlignHorizontal_Mask == Qt.AlignLeading     # Qt mirrors it to the right


def test_rebuild_then_delete_before_the_next_event_loop_is_quiet(page, qapp, monkeypatch):   # REV-023
    import sys

    from PySide6.QtCore import QCoreApplication, QEvent
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *exc: errors.append(exc))
    page.rebuild()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()
    assert not errors


def test_trip_summary_does_not_present_playback_time_as_a_duration():          # REV-022
    from ai.explain import trip_summary
    untimed = NormalizedSession(pd.DataFrame({"t_s": np.arange(3000.0), "rpm": 800.0}),
                                SessionMetadata("diesel.xlsx", DataOrigin.RECORDED, TimeBasis.SYNTHETIC_CLOCK))
    rows = {en: val for _, en, val in trip_summary(untimed, "en")}
    assert "unknown" in rows["Session duration"] and "49:59" not in rows["Session duration"]
