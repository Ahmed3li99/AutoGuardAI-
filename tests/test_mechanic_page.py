"""«اسأل الميكانيكي» screen: reply, chat-down fallback, missing models, no double request, header button."""
from types import SimpleNamespace

from app.pages.mechanic_page import MechanicPage
from app.state import AppState
from database.connection import connect
from database.repositories import Repository


def _answer(reply="الأسباب المحتملة: مروحة الرادياتير"):
    return SimpleNamespace(reply=reply, systems=[("cooling", 0.7), ("engine", 0.2)],
                           similar=[{"title": "Overheats in traffic", "link": "https://mechanics.stackexchange.com/q/1"}],
                           evidence={"connected": False})


def _page(tmp_path, qtbot, ask):
    page = MechanicPage(AppState(Repository(connect(tmp_path / "m.sqlite3"))), ask=ask)
    qtbot.addWidget(page)
    return page


def test_reply_and_cases_are_shown_and_say_they_are_general(tmp_path, qtbot):
    page = _page(tmp_path, qtbot, lambda text, session, **kw: _answer())
    page.text.setPlainText("الحرارة بتعلى في الزحمة")
    page.submit()
    qtbot.waitUntil(lambda: not page.answer.isHidden() and page.ask_btn.isEnabled(), timeout=5000)
    assert page.reply_lbl.text().startswith("الأسباب المحتملة")
    assert "mechanics.stackexchange.com/q/1" in page.cases_lbl.text()
    assert "عامة" in page.cases_lbl.text() or "general" in page.cases_lbl.text()
    assert not page.use_session.isEnabled()              # no session open: car data cannot be used


def test_chat_down_still_shows_systems_and_cases(tmp_path, qtbot):
    page = _page(tmp_path, qtbot, lambda text, session, **kw: _answer(reply=None))
    page.text.setPlainText("العربية مش بتدور")
    page.submit()
    qtbot.waitUntil(lambda: not page.answer.isHidden(), timeout=5000)
    assert "مش شغال" in page.reply_lbl.text() or "not running" in page.reply_lbl.text()
    assert page.systems_lbl.text() and page.cases_lbl.text()


def test_missing_models_are_said_plainly(tmp_path, qtbot):
    def missing(text, session, **kw):
        raise FileNotFoundError("local models not downloaded")

    page = _page(tmp_path, qtbot, missing)
    page.text.setPlainText("صوت في العفشة")
    page.submit()
    qtbot.waitUntil(lambda: not page.answer.isHidden(), timeout=5000)
    assert "مش متنزلة" in page.reply_lbl.text() or "not on this computer" in page.reply_lbl.text()


def test_empty_text_and_second_click_send_nothing(tmp_path, qtbot):
    calls = []

    def slow(text, session, **kw):
        calls.append(text)
        import time
        time.sleep(0.3)
        return _answer()

    page = _page(tmp_path, qtbot, slow)
    page.submit()                                        # empty: nothing sent
    page.text.setPlainText("الفرامل بتصفر")
    page.submit()
    page.submit()                                        # still running: ignored
    qtbot.waitUntil(lambda: page.ask_btn.isEnabled(), timeout=5000)
    assert calls == ["الفرامل بتصفر"]


def test_home_page_offers_the_mechanic_next_to_the_connection(tmp_path, qtbot):
    from app.main_window import MainWindow
    win = MainWindow(AppState(Repository(connect(tmp_path / "w.sqlite3"))))
    qtbot.addWidget(win)
    assert win.pages["home"].mechanic_btn.text() in ("اسأل الميكانيكي", "Ask the mechanic")
    assert not hasattr(win, "mechanic_button")          # not in the header: it would widen the compact layout
    win.close()
