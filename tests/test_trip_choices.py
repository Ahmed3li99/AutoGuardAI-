"""REV-021: the trip chart's chosen signals and the playback speed survive a page rebuild (appearance, system
mode, language) and return to the defaults only when another trip is opened."""
import numpy as np
import pandas as pd
import pytest

from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def _session(name="trip.csv"):
    t = np.arange(300.0)
    data = pd.DataFrame({"t_s": t, "rpm": 800.0 + t, "speed_kmh": t / 10, "coolant_temp_c": 85.0})
    return NormalizedSession(data, SessionMetadata(name, DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))


@pytest.fixture
def win(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from app import theme
    from app.main_window import MainWindow
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    w = MainWindow(AppState(Repository(connect(tmp_path / "t.sqlite3"))))
    w.state.set_session(_session(), None, None)
    w.navigate("trip")
    yield w
    w.close()
    theme.apply("light")
    qapp.setStyleSheet(theme.QSS)


def _trip(w):
    return w.pages["trip"]


def _choose(w):
    page = _trip(w)
    page.checks["rpm"].setChecked(False)                  # the user hides RPM
    page.speed.setCurrentIndex(page.speed.findData(16.0))  # and plays at 16x
    return page


def _assert_kept(w, before):
    page = _trip(w)
    assert page is not before and w.current() == "trip"
    assert not page.checks["rpm"].isChecked() and page.checks["speed_kmh"].isChecked()
    assert "rpm" not in page._selected()
    assert page.speed.currentData() == 16.0 and w.state.engine.speed == 16.0


def test_choices_survive_an_appearance_change(win):
    before = _choose(win)
    win.state.set_appearance("dark")
    _assert_kept(win, before)


def test_choices_survive_a_system_mode_change(win):
    from PySide6.QtCore import Qt
    before = _choose(win)
    win._system_scheme_changed(Qt.ColorScheme.Dark)
    _assert_kept(win, before)


def test_choices_survive_a_language_change(win):
    from app.i18n import lang, set_lang
    previous = lang()
    try:
        before = _choose(win)
        win.toggle_lang()
        _assert_kept(win, before)
    finally:
        set_lang(previous)


def test_another_trip_starts_from_the_default_signals(win):
    _choose(win)
    win.state.set_session(_session("other.csv"), None, None)
    page = _trip(win)
    assert page.checks["rpm"].isChecked() and "rpm" in page._selected()
    assert win.state.engine.speed == 16.0                 # the speed is a preference, kept across trips
