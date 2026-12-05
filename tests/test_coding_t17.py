"""T17 on the coding section (5 Dec 2026): words instead of internal values, no stray mnemonics, no sideways scroll."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractButton, QBoxLayout, QHBoxLayout, QScrollArea, QTabWidget, QWidget

from app.i18n import lang, set_lang
from app.main_window import MainWindow
from app.pages.personal_coding import CodingPage, _StackWhenNarrow
from app.personal.bench import BenchWidget
from app.state import AppState
from database.connection import connect
from database.repositories import Repository


@pytest.fixture(params=["ar", "en"])
def page(request, qapp, tmp_path, qtbot, isolated_home):
    previous = lang()
    set_lang(request.param)
    state = AppState(Repository(connect(tmp_path / "t17.db")))
    state.lang = request.param
    p = CodingPage(state)
    qtbot.addWidget(p)
    yield p
    set_lang(previous)


def test_no_ampersand_in_buttons_tabs_or_menus_t17(page):
    """Qt reads '&' in a button or tab as a keyboard marker and shows it as an underline, not as '&'."""
    texts = [b.text() for b in page.findChildren(QAbstractButton)]
    for tabs in page.findChildren(QTabWidget):
        texts += [tabs.tabText(i) for i in range(tabs.count())]
    for w in page.findChildren(QAbstractButton):
        menu = getattr(w, "menu", lambda: None)()
        if menu is not None:
            texts += [a.text() for a in menu.actions()]
    bad = [t for t in texts if "&" in t.replace("&&", "")]
    assert not bad, bad


def test_coding_result_is_said_in_words_t17(page):
    uds = page.uds_widget
    assert uds.scan_ecus() is not None
    idx = next(i for i in range(uds.cap_box.count()) if uds.cap_box.itemData(i).id == "sim_ibu_welcome_coding")
    uds.cap_box.setCurrentIndex(idx)
    assert uds.prepare_action() is not None
    res = uds.confirm_action()
    assert res is not None and res["readback_ok"] is True and res["origin"] == "uds_simulator"
    out = uds.output.toPlainText()
    assert ("في المحاكي" in out) or ("in the simulator" in out)
    for raw in ("uds_simulator", "live_uds", "True", "False", "None"):
        assert raw not in out, (raw, out)
    backups = uds.backups_view.toPlainText()
    assert "uds_simulator" not in backups and (("في المحاكي" in backups) or ("in the simulator" in backups)), backups
    rest = uds.restore_action()
    assert rest is not None
    out2 = uds.output.toPlainText()
    for raw in ("True", "False", "None", "readback_ok"):
        assert raw not in out2, (raw, out2)


def test_first_tab_fits_a_1080_window_without_sideways_scroll_t17(page, qtbot):
    page.resize(1080, 760)
    page.show()
    qtbot.waitExposed(page)
    page.tabs.setCurrentIndex(0)
    qtbot.wait(50)
    scroll = page.tabs.widget(0).findChild(QScrollArea)
    assert scroll is not None
    assert scroll.horizontalScrollBar().maximum() == 0
    assert page.tab0_cols.direction() == QBoxLayout.LeftToRight  # wide enough: side by side


def _tab0_state(page):
    scroll = page.tabs.widget(0).findChild(QScrollArea)
    return {"viewport": scroll.viewport().width(), "needs": page._tab0_stack.needed_width(),
            "side_by_side": page.tab0_cols.direction() == QBoxLayout.LeftToRight,
            "sideways_scroll": scroll.horizontalScrollBar().maximum(), "body": scroll.widget().width()}


@pytest.mark.parametrize("language", ["ar", "en"])
def test_first_tab_follows_the_width_it_really_gets_in_the_program_dialog_rev070(language, qapp, qtbot, tmp_path,
                                                                                isolated_home):
    """REV-070: on Windows a dialog asked for 600 px stays at its own minimum (660 en, 727 ar), so the requested width
    proves nothing. Open the page in the program's own dialog, measure the space the tab really gets, and check at
    every width and font size (condition 8) that the columns sit side by side only when they fit and that nothing
    needs a sideways scroll; then back to the normal font and width."""
    previous = (lang(), qapp.layoutDirection(), qapp.styleSheet())
    repo = Repository(connect(tmp_path / "rev070.db"))
    repo.set_setting("language", language)
    win = MainWindow(AppState(repo))
    qtbot.addWidget(win)
    try:
        page = CodingPage(win.state)
        dialog = win._dialog("coding", page, 1080, 760)
        dialog.setAttribute(Qt.WA_DeleteOnClose, False)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        page.tabs.setCurrentIndex(0)
        seen = []
        for size in (None, 14, 21, 28, None):
            page.setStyleSheet("" if size is None else f"QWidget {{ font-size: {size}pt; }}")
            for width in (1080, 760, 600, 1080):
                dialog.resize(width, 760)
                qtbot.wait(30)
                got = _tab0_state(page)
                where = (size, width, dialog.width(), got)
                assert got["side_by_side"] == (got["viewport"] >= got["needs"]), where
                assert got["sideways_scroll"] == 0 and got["body"] <= got["viewport"], where
                seen.append(got)
        assert seen[-1] == seen[0], (seen[0], seen[-1])  # back to the normal font and width: the same arrangement
        assert all(s["viewport"] > 0 for s in seen)
    finally:
        win.close()
        set_lang(previous[0])
        qapp.setLayoutDirection(previous[1])
        qapp.setStyleSheet(previous[2])


def test_columns_stack_when_narrow_and_return_when_wide_on_any_platform_rev070(qtbot):
    """The order check REV-070 asks for, independent of the platform's fonts: narrow, wide, narrow by content
    (what a larger font does without any resize), then wide again."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    body = QWidget()
    cols = QHBoxLayout(body)
    left, right = QWidget(), QWidget()
    left.setMinimumWidth(300)
    right.setMinimumWidth(300)
    cols.addWidget(left)
    cols.addWidget(right)
    scroll.setWidget(body)
    _StackWhenNarrow(cols, scroll.viewport())
    qtbot.addWidget(scroll)
    scroll.show()
    qtbot.waitExposed(scroll)
    for width, side_by_side in ((900, True), (500, False), (900, True)):
        scroll.resize(width, 400)
        qtbot.waitUntil(lambda s=side_by_side: (cols.direction() == QBoxLayout.LeftToRight) == s, timeout=2000)
        assert scroll.horizontalScrollBar().maximum() == 0
    right.setMinimumWidth(700)                  # the content now needs more than the 900 px window has
    qtbot.waitUntil(lambda: cols.direction() == QBoxLayout.TopToBottom, timeout=2000)
    assert scroll.horizontalScrollBar().maximum() == 0
    right.setMinimumWidth(300)
    qtbot.waitUntil(lambda: cols.direction() == QBoxLayout.LeftToRight, timeout=2000)


def test_sandbox_status_says_on_or_off_in_words_t17(qapp, tmp_path, qtbot):
    previous = lang()
    try:
        for code, on, off in (("ar", "تشغيل", "إيقاف"), ("en", "On", "Off")):
            set_lang(code)
            bench = BenchWidget(db_path=tmp_path / f"bench-{code}.db")
            qtbot.addWidget(bench)
            current = bench.refresh()
            text = bench.status_label.text()
            word = on if current["value"] == "on" else off
            assert word in text and f": {current['value']} " not in text, text
            bench.value.setCurrentIndex(bench.value.findData("off" if current["value"] == "on" else "on"))
            assert bench.preview() is not None
            assert " on " not in f" {bench.status_label.text()} " and " off " not in f" {bench.status_label.text()} "
    finally:
        set_lang(previous)
