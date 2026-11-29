"""T17, Trip screen (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found."""
import numpy as np
import pandas as pd
import pytest

from ai.events import Alert, AnalysisResult
from ai.explain import findings
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def _session(signals=("rpm", "speed_kmh", "coolant_temp_c")):
    t = np.arange(900.0)
    cols = {"rpm": 800.0 + t, "speed_kmh": t / 20, "coolant_temp_c": np.where((t >= 400) & (t < 440), 112.0, 90.0),
            "fuel_level_pct": 50.0}
    data = pd.DataFrame({"t_s": t, **{k: cols[k] for k in signals}})
    return NormalizedSession(data, SessionMetadata("trip.csv", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))


@pytest.fixture
def trip(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.pages.trip_page import TripPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("en")
    state = AppState(Repository(connect(tmp_path / "t.sqlite3")))
    session = _session()
    state.set_session(session, None, None)
    state.result = AnalysisResult([Alert(400, 439, "warning", "rule:coolant_high", "heuristic_rule",
                                         ["coolant_temp_c"], "coolant high")], {}, {"rules": {"status": "ok"}}, {}, {})
    state.findings = findings(state.result, session)
    page = TripPage(state)
    page.resize(1300, 800)
    page.show()
    state.analysis_changed.emit()
    qapp.processEvents()
    yield page
    state.stop_replay()
    page.close()
    set_lang(previous)


def test_after_show_on_chart_playing_follows_the_playhead_again(trip, qapp):
    trip.state.focus_time.emit(400.0, 439.0)
    qapp.processEvents()
    lo, hi = trip.plots[0].vb.viewRange()[0]
    assert (lo, hi) == pytest.approx((280.0, 559.0), abs=1)            # the finding window
    trip._play()
    trip.state.seek(600.0)                                              # the playhead moves past that window
    trip.state.pause()
    for _ in range(3):
        qapp.processEvents()
    # REV-024: judge what is visible. Every chart, the main one and those linked to it, must show the playhead,
    # not stay on the old 280-559 window.
    for p in trip.plots:
        lo, hi = p.vb.viewRange()[0]
        assert hi >= 600.0, (lo, hi)


def test_the_time_slider_seeks_from_the_keyboard(trip, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    before = trip.state.engine.elapsed_s
    trip.slider.setFocus()
    QTest.keyClick(trip.slider, Qt.Key_PageUp)
    QTest.keyClick(trip.slider, Qt.Key_PageUp)
    assert trip.state.engine.elapsed_s > before


def test_the_slider_runs_the_same_way_as_the_chart_time_axis(trip, qapp):
    from PySide6.QtCore import Qt

    from app.pages.trip_page import TripPage
    qapp.setLayoutDirection(Qt.RightToLeft)                             # as in the Arabic interface
    try:
        page = TripPage(trip.state)
        assert page.slider.layoutDirection() == Qt.LeftToRight          # charts always run left to right
        page.close()
    finally:
        qapp.setLayoutDirection(Qt.LeftToRight)


def test_severity_is_written_not_only_coloured(trip, qapp):
    from app.i18n import tr
    trip.state.seek(410.0)                                              # inside the coolant warning
    qapp.processEvents()
    assert trip.cards["coolant_temp_c"].state_lbl.text() == tr("sev_warning")
    assert trip.cards["rpm"].state_lbl.text() == ""
    assert tr("sev_warning") in trip.region_labels                     # the shaded window is labelled too


def test_an_empty_chart_says_why(trip, qapp):
    for cb in trip.checks.values():
        cb.setChecked(False)
    qapp.processEvents()
    assert trip.chart_note.isVisibleTo(trip) and trip.chart_note.text()
    trip.state.set_session(_session(signals=("fuel_level_pct",)), None, None)
    qapp.processEvents()
    assert trip.chart_note.isVisibleTo(trip) and "no signal" in trip.chart_note.text().lower()
