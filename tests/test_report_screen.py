"""Report screen T17: clear export state, failure recovery and files safe to retry."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app.i18n import lang, set_lang
from app.pages import report_page
from app.state import AppState
from core.data_sources.files import RecordedFileSource
from core.paths import SAMPLE_DIR
from database.connection import connect
from database.repositories import Repository


@pytest.fixture(params=["ar", "en"])
def page(request, qapp, tmp_path):
    previous = lang()
    st = AppState(Repository(connect(tmp_path / "test.sqlite3")))
    set_lang(request.param)
    p = report_page.ReportPage(st)
    p.show()
    try:
        yield p
    finally:
        p.close()
        set_lang(previous)


def load_trip(page):
    s = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_idle3.csv").read_session()
    page.state.set_session(s, None, None)


def test_report_availability_and_cancel(page):
    assert page.home.isVisible() and not page.b_pdf.isEnabled()
    load_trip(page)
    assert page.b_pdf.isEnabled() and page.b_data.isEnabled() and page.b_result.isEnabled()
    assert not page.b_find.isEnabled() and not page.b_codes.isEnabled()
    page._ask = lambda *_: None
    QTest.keyClick(page.b_data, Qt.Key_Space)
    assert page.last.text() == "" and not page.open_saved.isVisible()


def test_csv_failure_preserves_old_file_and_retry_opens_saved_action(page, monkeypatch, tmp_path):
    load_trip(page)
    target = tmp_path / "data.csv"
    target.write_bytes(b"old")
    page._ask = lambda *_: str(target)
    def interrupted(session, temp):
        temp.write_bytes(b"partial")
        raise PermissionError("locked")
    with monkeypatch.context() as patch:
        patch.setattr(report_page, "export_session_csv", interrupted)
        page.export_data()
    assert target.read_bytes() == b"old"
    assert "locked" in page.last.text() and str(target) in page.last.text() and not page.open_saved.isVisible()
    page.export_data()
    assert target.stat().st_size > 3 and page.open_saved.isVisible()
    def no_viewer(path):
        assert path == str(target)
        raise OSError("no viewer")
    monkeypatch.setattr(report_page.os, "startfile", no_viewer, raising=False)
    QTest.keyClick(page.open_saved, Qt.Key_Space)
    assert "no viewer" in page.last.text() and str(target) in page.last.text()
    assert page.open_saved.isVisible()


def test_pdf_worker_failure_restores_controls_and_keeps_saved_copy(page, monkeypatch, qtbot, tmp_path):
    load_trip(page)
    target = tmp_path / "report.pdf"
    target.write_bytes(b"previous")
    page._ask = lambda *_: str(target)
    def interrupted(temp, *args):
        temp.write_bytes(b"partial")
        raise PermissionError("locked PDF")
    monkeypatch.setattr(report_page, "build_pdf_report", interrupted)
    page.export_pdf()
    assert not page.b_pdf.isEnabled() and not page.b_data.isEnabled()
    assert "PDF" in page.last.text()
    qtbot.waitUntil(lambda: page.b_pdf.isEnabled())
    assert "locked PDF" in page.last.text() and str(target) in page.last.text()
    assert target.read_bytes() == b"previous" and not page.open_saved.isVisible()


def test_pdf_worker_success_shows_only_the_completed_file(page, qtbot, tmp_path):
    load_trip(page)
    target = tmp_path / "report.pdf"
    page._ask = lambda *_: str(target)
    page.export_pdf()
    qtbot.waitUntil(page.b_pdf.isEnabled, timeout=30000)
    assert target.read_bytes().startswith(b"%PDF")
    assert page.open_saved.isVisible() and str(target) in page.last.text()


def test_long_save_path_wraps_without_horizontal_scroll(page, qapp):
    load_trip(page)
    page.resize(720, 520)
    qapp.processEvents()
    long_path = "C:/" + ("verylongfoldernamewithoutspaces/" * 5) + "export_report_without_any_spaces.pdf"
    page._done(long_path)
    qapp.processEvents()
    assert page.last.isVisible()
    assert long_path in page.last.text()
    assert page.scroll.horizontalScrollBar().maximum() == 0
    assert page.scroll.widget().width() <= page.scroll.viewport().width()
    assert page.last.height() > page.last.fontMetrics().lineSpacing()


def test_disabled_codes_and_findings_reasons_appear_as_visible_text(page):
    from types import SimpleNamespace

    load_trip(page)
    hint_before = page.hint.text()
    if lang() == "ar":
        assert "حلّل الرحلة" in hint_before and "لا يوجد فحص أكواد" in hint_before
    else:
        assert "Analyse the trip" in hint_before and "No diagnostic scan" in hint_before

    page.state.result = SimpleNamespace()
    page.refresh()
    assert page.b_find.isEnabled() and not page.b_codes.isEnabled()
    hint_after = page.hint.text()
    if lang() == "ar":
        assert "لا يوجد فحص أكواد" in hint_after and "حلّل الرحلة" not in hint_after
    else:
        assert "No diagnostic scan" in hint_after and "Analyse the trip" not in hint_after

    page.state.session.meta.diagnostic_scan = {"status": "ok", "codes": [], "mil": False}
    page.refresh()
    assert page.b_codes.isEnabled() and page.hint.text() == ""
