"""T17, Advanced import (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found."""
from pathlib import Path

import pytest


@pytest.fixture
def imp(tmp_path, qapp, monkeypatch):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.pages import import_page
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("ar")
    popups = []
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: popups.append(a))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: popups.append(self.text()))
    state = AppState(Repository(connect(tmp_path / "i.sqlite3")))
    page = import_page.ImportPage(state)
    page.popups = popups
    page.resize(1200, 820)
    page.show()
    yield page
    page.close()
    set_lang(previous)


def _load_sample(page, qtbot):
    from app.samples import sample_choices
    path = Path(sample_choices()[0][1])
    page._load_path(path)
    qtbot.waitUntil(lambda: page.pending is not None, timeout=20000)
    return path


def test_a_file_that_cannot_be_read_says_why_in_the_page(imp, qtbot, tmp_path):
    bad = tmp_path / "broken.xlsx"
    bad.write_bytes(b"not a spreadsheet")
    imp._load_path(bad)
    assert not imp.b_open.isEnabled()                                   # one load at a time
    qtbot.waitUntil(lambda: imp.b_open.isEnabled(), timeout=20000)
    assert imp.info.text().startswith("فشل الاستيراد")
    assert not imp.popups                                               # no blocking window with an English OK


def test_file_quality_is_not_worded_like_the_health_of_the_car(imp, qtbot):
    _load_sample(imp, qtbot)
    summary = imp.q_summary.text()
    assert "جودة الملف" in summary and "سليمة" not in summary
    assert "Recorded" not in summary                                    # origin and time basis in Arabic


def test_signals_have_readable_names_and_ignore_is_arabic(imp, qtbot):
    from app.widgets.common import signal_label
    _load_sample(imp, qtbot)
    signals = [imp.q_table.item(r, 0).text() for r in range(imp.q_table.rowCount())]
    assert signal_label("rpm") in signals and "rpm" not in signals
    box = imp.map_table.cellWidget(0, 1)
    assert box.itemText(0) == "تجاهل" and box.itemData(0) is None
    assert signal_label("rpm") in [box.itemText(i) for i in range(box.count())]


def test_a_changed_mapping_still_validates_and_catches_duplicates(imp, qtbot):
    _load_sample(imp, qtbot)
    rows = [r for r in range(imp.map_table.rowCount()) if imp.map_table.cellWidget(r, 1).currentData()]
    first, second = rows[0], rows[1]
    target = imp.map_table.cellWidget(first, 1).currentData()
    box = imp.map_table.cellWidget(second, 1)
    box.setCurrentIndex(box.findData(target))                            # two columns -> one signal
    imp.validate()
    assert "مربوطة بأكتر من عمود" in imp.q_summary.text() and not imp.b_use.isEnabled()
    box.setCurrentIndex(0)                                               # ignore it instead
    imp.validate()
    assert imp.b_use.isEnabled()


def test_the_raw_preview_shows_plain_numbers(imp, qtbot):
    _load_sample(imp, qtbot)
    cells = [imp.preview.item(r, c).text() for r in range(imp.preview.rowCount())
             for c in range(imp.preview.columnCount()) if imp.preview.item(r, c)]
    assert not any("e+" in c for c in cells)                             # 1650 rpm, not 1.65e+03


def test_the_source_line_reads_in_arabic_order(imp, qtbot):
    path = _load_sample(imp, qtbot)
    lines = imp.info.text().split("<br>")
    assert lines[0].startswith("الملف:") and path.name in lines[0]
    assert any(line.startswith("الربط المكتشف:") for line in lines)


def test_a_negative_number_keeps_its_minus_in_front_in_arabic(qapp):
    """Found in the captures: in a right-to-left table -2.34 was drawn as 2.34-."""
    import pandas as pd

    from app.widgets.common import fill_table, readonly_table
    table = readonly_table()
    fill_table(table, pd.DataFrame({"trim": [-2.34375, 1.5]}), float_fmt="{:.6g}")
    assert table.item(0, 0).text() == "‎-2.34375"                 # left-to-right mark keeps "-2.34375"
    assert table.item(1, 0).text() == "1.5"


def test_larger_text_keeps_the_page_in_its_window(imp, qtbot, qapp):
    """Found in the large-font capture: the button row widened the window and the report shrank to its header."""
    import re

    from app import theme
    previous = qapp.styleSheet()
    theme.load_fonts()
    qapp.setStyleSheet(re.sub(r"font-size:\s*([\d.]+)pt", lambda m: f"font-size: {float(m.group(1)) * 1.4:.1f}pt",
                              theme.build_qss(theme.PALETTES["light"])))
    try:
        from app.pages.import_page import ImportPage
        page = ImportPage(imp.state)
        page.resize(1200, 820)
        page.show()
        _load_sample(page, qtbot)
        qapp.processEvents()
        assert page.minimumSizeHint().width() <= 1200
        assert page.q_table.height() >= 100                             # the report shows rows, not only its header
        page.close()
    finally:
        qapp.setStyleSheet(previous)


def test_a_failed_file_does_not_leave_the_previous_file_ready_to_save(imp, qtbot, tmp_path):
    """Found in the failure capture: the old file's tables and an enabled Save stayed under 'Import failed'."""
    _load_sample(imp, qtbot)
    assert imp.b_use.isEnabled()
    bad = tmp_path / "broken.xlsx"
    bad.write_bytes(b"not a spreadsheet")
    imp._load_path(bad)
    qtbot.waitUntil(lambda: imp.b_open.isEnabled(), timeout=20000)
    assert not imp.b_use.isEnabled() and imp.pending is None
    assert imp.preview.rowCount() == 0 and imp.q_table.rowCount() == 0
