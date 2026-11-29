"""T17 slice 1: window frame behaviour found in the T15 inventory (docs/ui/SCREENS_INVENTORY_AR.md)."""
import pytest


def _window(tmp_path):
    from app.main_window import MainWindow
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    return MainWindow(AppState(Repository(connect(tmp_path / "f.sqlite3"))))


def test_nav_tabs_take_focus_from_the_keyboard_only(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    win = _window(tmp_path)
    win.show()
    qapp.processEvents()
    # An exclusive button group behaves like radio buttons: Tab reaches the selected tab and the arrow keys
    # move between tabs; a mouse click gives no focus, so no second tab shows a focus frame.
    checked = [b for b in win.nav_buttons.values() if b.isChecked()]
    assert len(checked) == 1 and checked[0].focusPolicy() == Qt.TabFocus
    assert all(not (b.focusPolicy() & Qt.ClickFocus) for b in win.nav_buttons.values())
    assert win.focusWidget() not in win.nav_buttons.values()   # no tab looks selected twice at start
    win.navigate("report")
    qapp.processEvents()
    assert win.nav_buttons["report"].focusPolicy() == Qt.TabFocus
    win.close()


@pytest.mark.parametrize("language", ["ar", "en"])
def test_every_page_dialog_has_a_close_button_and_escape(tmp_path, qapp, language):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel, QPushButton

    from app.i18n import lang, set_lang, tr
    previous = lang()
    try:
        set_lang(language)
        win = _window(tmp_path)
        for _ in range(2):
            d = win._dialog("x", QLabel("body"))
            closers = [b for b in d.findChildren(QPushButton) if b.text() == tr("close")]
            assert len(closers) == 1
            closed = []
            d.finished.connect(closed.append)                     # the dialog deletes itself on close
            d.show()
            if _ == 0:
                closers[0].click()
            else:
                QTest.keyClick(d, Qt.Key_Escape)
            qapp.processEvents()
            assert closed
        win.close()
    finally:
        set_lang(previous)


def test_new_car_buttons_are_labelled_in_the_interface_language(qapp):
    from PySide6.QtWidgets import QDialogButtonBox

    from app.i18n import lang, set_lang
    from app.pages.cars_dialog import NewCarDialog
    previous = lang()
    try:
        set_lang("ar")
        dialog = NewCarDialog()
        bb = dialog.findChild(QDialogButtonBox)
        assert bb.button(QDialogButtonBox.Ok).text() == "احفظ"
        assert bb.button(QDialogButtonBox.Cancel).text() == "إلغاء"
    finally:
        set_lang(previous)


@pytest.mark.parametrize("page_name", ["AIPage", "ImportPage"])
def test_specialist_dialogs_speak_arabic_in_arabic_mode(tmp_path, qapp, page_name):
    import re

    from PySide6.QtWidgets import QGroupBox, QLabel, QPushButton, QTabWidget

    from app.i18n import lang, set_lang
    from app.pages.ai_page import AIPage
    from app.pages.import_page import ImportPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    try:
        set_lang("ar")
        page = {"AIPage": AIPage, "ImportPage": ImportPage}[page_name](
            AppState(Repository(connect(tmp_path / "a.sqlite3"))))
        texts = ([w.text() for w in page.findChildren(QLabel) + page.findChildren(QPushButton)]
                 + [g.title() for g in page.findChildren(QGroupBox)]
                 + [t.tabText(i) for t in page.findChildren(QTabWidget) for i in range(t.count())])
        english_only = [t for t in texts if re.search(r"[A-Za-z]{3}", t) and not re.search(r"[؀-ۿ]", t)]
        assert not english_only
    finally:
        set_lang(previous)


@pytest.mark.parametrize(("n", "ar", "en"), [(0, "اتحللت الرحلة: مفيش ملاحظات", "Trip analysed: no findings"),
                                           (1, "اتحللت الرحلة: ملاحظة واحدة", "Trip analysed: 1 finding"),
                                           (3, "اتحللت الرحلة: 3 ملاحظات", "Trip analysed: 3 findings")])
def test_the_analysis_status_says_zero_in_words(tmp_path, qapp, n, ar, en):
    from app.i18n import lang, set_lang
    previous = lang()
    try:
        for language, expected in (("ar", ar), ("en", en)):
            w = _window(tmp_path)                                           # takes its saved language ...
            set_lang(language)                                              # ... so choose one after it
            w._busy(False, f"done:{n}")
            assert w.statusBar().currentMessage() == expected               # not "0 ملاحظات"
            w.close()
    finally:
        set_lang(previous)
