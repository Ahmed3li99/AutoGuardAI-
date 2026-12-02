"""Compact desktop layout checks under Qt's independently configured display scaling."""
import pytest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QScrollArea

from app import theme
from app.i18n import lang, set_lang, tr
from app.main_window import MainWindow
from app.pages.import_page import ImportPage
from app.state import AppState
from core.data_sources.synthetic_demo import SCENARIOS, SyntheticDemoDataSource
from database.connection import connect
from database.repositories import Repository


@pytest.fixture(params=("ar", "en"))
def window(request, qapp, qtbot, tmp_path):
    previous = (lang(), theme.MODE, qapp.layoutDirection(), qapp.styleSheet())
    theme.load_fonts()  # match the normal startup in app.main
    repo = Repository(connect(tmp_path / "layout.sqlite3"))
    repo.set_setting("language", request.param)
    win = MainWindow(AppState(repo))
    qtbot.addWidget(win)
    win.resize(640, 420)
    win.show()
    qapp.processEvents()
    yield win
    win.close()
    set_lang(previous[0])
    theme.apply(previous[1])
    qapp.setLayoutDirection(previous[2])
    qapp.setStyleSheet(previous[3])


def _inside(widget, container):
    top_left = widget.mapTo(container, widget.rect().topLeft())
    bottom_right = widget.mapTo(container, widget.rect().bottomRight())
    return container.rect().contains(top_left) and container.rect().contains(bottom_right)


def test_navigation_analysis_and_report_at_compact_size(window, qapp, monkeypatch, qtbot):
    state = window.state
    session = SyntheticDemoDataSource("generated_normal_drive", duration_s=40).read_session()
    state.set_session(session, {}, None)
    assert window.layoutDirection() == (Qt.RightToLeft if state.lang == "ar" else Qt.LeftToRight)
    assert window.width() == 640
    for key, nav in window.nav_buttons.items():
        assert _inside(nav, window.centralWidget()), key
    if state.lang == "ar":
        assert window.nav_buttons["home"].x() > window.nav_buttons["report"].x()
    else:
        assert window.nav_buttons["home"].x() < window.nav_buttons["report"].x()

    calls = []
    monkeypatch.setattr(state, "run_analysis_async", lambda: calls.append(state.session))
    window.navigate("results")
    state.analysis_changed.emit()
    qapp.processEvents()
    results = window.pages["results"]
    analyse = next(b for b in results.findChildren(QPushButton) if b.text() == tr("analyse"))
    results.scroll.ensureWidgetVisible(analyse)
    assert _inside(analyse, results.scroll.viewport())
    qtbot.mouseClick(analyse, Qt.LeftButton)
    assert len(calls) == 1 and calls[0] is session

    window.navigate("trip")
    qapp.processEvents()
    trip = window.pages["trip"]
    viewport = trip.findChild(QScrollArea)
    assert viewport.horizontalScrollBar().maximum() == 0
    assert viewport.verticalScrollBar().maximum() > 0
    assert trip.slider.layoutDirection() == Qt.LeftToRight

    window.navigate("report")
    qapp.processEvents()
    report = window.pages["report"]
    report.scroll.ensureWidgetVisible(report.b_pdf)
    assert _inside(report.b_pdf, report.scroll.viewport()) and report.b_pdf.isEnabled()

    window.resize(1280, 800)
    qapp.processEvents()
    assert all(row == 0 for row, *_ in window.header_mode)
    assert window.width() == 1280


def test_advanced_import_keeps_action_visible_and_uses_localized_demo_labels(window, qapp, qtbot, monkeypatch):
    page = ImportPage(window.state)
    dialog = window._dialog(tr("advanced_import"), page, 610, 390)
    dialog.setAttribute(Qt.WA_DeleteOnClose, False)
    qtbot.addWidget(dialog)
    dialog.show()
    qapp.processEvents()
    assert not page.b_use.isEnabled()
    assert _inside(page.b_use, dialog)
    assert {page.scenario.itemData(i) for i in range(page.scenario.count())} == set(SCENARIOS)
    assert all(page.scenario.itemText(i) not in SCENARIOS for i in range(page.scenario.count()))
    page.scenario.setCurrentIndex(page.scenario.findData("generated_normal_drive"))
    qtbot.mouseClick(page.b_syn, Qt.LeftButton)
    qapp.processEvents()
    assert page.b_use.isEnabled()
    assert "generated_normal_drive" not in page.info.text()
    assert _inside(page.b_use, dialog)
    calls = []
    monkeypatch.setattr(window.state, "run_analysis_async", lambda: calls.append(window.state.session))
    qtbot.mouseClick(page.b_use, Qt.LeftButton)
    assert calls and calls[0].meta.source_name == "synthetic:generated_normal_drive"
    assert window.current() == "results"
