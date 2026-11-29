"""T17, Home screen (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found on Home."""
import numpy as np
import pandas as pd
import pytest

from ai.events import AnalysisResult
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def _session(n=300, name="trip.csv"):
    data = pd.DataFrame({"t_s": np.arange(n, dtype=float), "rpm": 800.0, "speed_kmh": 0.0})
    return NormalizedSession(data, SessionMetadata(name, DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))


@pytest.fixture
def home(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.pages.home_page import HomePage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("ar")
    state = AppState(Repository(connect(tmp_path / "h.sqlite3")))
    page = HomePage(state, lambda: None, lambda: None, lambda: None)
    yield page
    page.close()
    set_lang(previous)


def _select_first_row(page):
    """Select row 0 through the selection model: selectRow() depends on the keyboard-modifier state
    that earlier window tests can leave behind."""
    from PySide6.QtCore import QItemSelectionModel
    model = page.table.selectionModel()
    model.select(page.table.model().index(0, 0),
                 QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)


def _cells(page, column):
    headers = [page.table.horizontalHeaderItem(c).text() for c in range(page.table.columnCount())]
    c = headers.index(column)
    return [page.table.item(r, c).text() for r in range(page.table.rowCount())]


def test_a_trip_never_analysed_does_not_show_zero_alerts(home):
    repo = home.state.repo
    repo.save_session(_session())                                       # never analysed
    analysed = repo.save_session(_session())
    repo.save_analysis(analysed, AnalysisResult([], {}, {"rules": {"status": "ok"}}, {}, {}))
    home.refresh()
    alerts = _cells(home, "التنبيهات")
    assert sorted(alerts) == ["0", "لم تُحلَّل"]                          # newest first; order not asserted


def test_duration_is_written_in_the_interface_language(home):
    home.state.repo.save_session(_session(600))
    home.refresh()
    assert _cells(home, "المدة") == ["10 دقائق"]                         # 599 s, nearest minute
    home.state.repo.save_session(_session(30))
    home.refresh()
    assert "أقل من دقيقة" in _cells(home, "المدة")


def test_open_and_delete_need_a_selected_trip(home):
    home.state.repo.save_session(_session())
    home.refresh()
    assert not home.b_open.isEnabled() and not home.b_delete.isEnabled()
    _select_first_row(home)
    assert home.b_open.isEnabled() and home.b_delete.isEnabled()


def test_enter_opens_the_selected_trip_and_delete_asks_first(home, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from app.pages import home_page
    sid = home.state.repo.save_session(_session())
    home.refresh()
    opened = []
    home.state.open_saved_session = lambda s: opened.append(s)
    home.window = lambda: type("W", (), {"navigate": lambda self, k: None})()
    _select_first_row(home)
    QTest.keyClick(home.table, Qt.Key_Return)
    assert opened == [sid]
    asked = []
    monkeypatch.setattr(home_page, "ask", lambda *a, **k: asked.append(a) or False)
    QTest.keyClick(home.table, Qt.Key_Delete)
    assert asked and home.state.repo.list_sessions()["id"].tolist() == [sid]   # declined: nothing deleted


def test_home_and_advanced_import_offer_the_same_library(home):
    from app.pages.import_page import ImportPage
    imp = ImportPage(home.state)
    home_items = [(home.samples.itemText(i), home.samples.itemData(i)) for i in range(home.samples.count())]
    imp_items = [(imp.samples.itemText(i), imp.samples.itemData(i)) for i in range(imp.samples.count())]
    assert home_items == imp_items and home_items
    imp.close()


def test_heading_names_the_screen_like_its_tab(home):
    from PySide6.QtWidgets import QLabel

    from app.i18n import tr
    assert any(w.objectName() == "h1" and w.text() == tr("nav_home") for w in home.findChildren(QLabel))


def test_every_history_column_is_visible_without_side_scrolling(home, qapp):
    sid = home.state.repo.save_session(_session(name="synthetic:real_trip_faults"))   # the longest trip name
    home.state.repo.save_analysis(sid, AnalysisResult([], {}, {"rules": {"status": "ok"}}, {}, {}))
    from app import theme
    theme.load_fonts()
    previous = qapp.styleSheet()
    qapp.setStyleSheet(theme.QSS)                      # the real fonts and sizes, as in the window
    try:
        home.resize(1360, 880)                         # the main window's default size
        home.show()
        home.refresh()
        qapp.processEvents()
        assert home.table.horizontalScrollBar().maximum() == 0
    finally:
        qapp.setStyleSheet(previous)


@pytest.mark.parametrize("language", ["ar", "en"])
def test_a_file_without_time_shows_an_unknown_duration(home, language):       # REV-022
    from app.i18n import set_lang
    set_lang(language)                                   # the fixture restores the language afterwards
    untimed = NormalizedSession(pd.DataFrame({"t_s": np.arange(3000.0), "rpm": 800.0}),
                                SessionMetadata("diesel.xlsx", DataOrigin.RECORDED, TimeBasis.SYNTHETIC_CLOCK))
    home.state.repo.save_session(untimed)
    home.state.repo.save_session(_session(600))                                   # a recorded clock
    home.refresh()
    cells = _cells(home, {"ar": "المدة", "en": "Duration"}[language])
    unknown = {"ar": "غير معروفة", "en": "unknown"}[language]
    assert sum(unknown in c for c in cells) == 1
    assert {"ar": "10 دقائق", "en": "10 min"}[language] in cells
    assert not any("50" in c for c in cells)              # the playback span is not shown as the trip length
