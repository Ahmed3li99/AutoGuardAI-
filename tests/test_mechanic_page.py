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


def test_follow_up_answer_is_sent_back_with_the_history_and_a_new_complaint_starts_over(tmp_path, qtbot):
    calls = []

    def ask(text, session, **kw):
        calls.append((text, kw.get("history")))
        return SimpleNamespace(reply="رد", question="هل المروحة بتلف؟", history=kw.get("history") or [],
                               systems=[("cooling", 0.9)], similar=[], evidence={"connected": False})

    page = _page(tmp_path, qtbot, ask)
    page.text.setPlainText("الحرارة بتعلى في الزحمة")
    page.submit()
    qtbot.waitUntil(lambda: page.ask_btn.isEnabled() and not page.followup.isHidden(), timeout=5000)
    assert "هل المروحة بتلف؟" in page.question_lbl.text() and calls[0][1] == []
    page.answer_box.setPlainText("لا واقفة")
    page.send_answer()
    qtbot.waitUntil(lambda: len(calls) == 2 and page.ask_btn.isEnabled(), timeout=5000)
    assert calls[1][1] == [{"question": "هل المروحة بتلف؟", "answer": "لا واقفة"}]
    assert "قلت: لا واقفة" in page.history_lbl.text() or "You said: لا واقفة" in page.history_lbl.text()
    page.send_answer()                                   # empty answer box: nothing sent
    page.text.setPlainText("الفرامل بتصفر")
    page.submit()
    qtbot.waitUntil(lambda: len(calls) == 3 and page.ask_btn.isEnabled(), timeout=5000)
    assert calls[2] == ("الفرامل بتصفر", [])              # a new complaint drops the old conversation


def test_urgency_badge_shows_stop_now_and_hides_when_undecided(tmp_path, qtbot):
    from app.i18n import pick
    replies = iter(["stop_now", ""])

    def ask(text, session, **kw):
        return SimpleNamespace(reply="رد", question="", history=[], urgency=next(replies),
                               systems=[("engine", 0.9)], similar=[], evidence={"connected": False})

    page = _page(tmp_path, qtbot, ask)
    page.text.setPlainText("لمبة الزيت الحمرا نورت")
    page.submit()
    qtbot.waitUntil(lambda: page.ask_btn.isEnabled() and not page.answer.isHidden(), timeout=5000)
    assert not page.urgency_pill.isHidden() and page.urgency_pill.text() == pick("وقّف حالًا", "Stop now")
    page.text.setPlainText("صوت خفيف")
    page.submit()
    qtbot.waitUntil(lambda: page.ask_btn.isEnabled() and page.urgency_pill.isHidden(), timeout=5000)


def test_missing_libraries_in_the_packaged_build_are_said_plainly(tmp_path, qtbot):
    def no_runtime(text, session, **kw):
        raise ImportError("No module named 'onnxruntime'", name="onnxruntime")

    page = _page(tmp_path, qtbot, no_runtime)
    page.text.setPlainText("صوت في العفشة")
    page.submit()
    qtbot.waitUntil(lambda: not page.answer.isHidden(), timeout=5000)
    assert "onnxruntime" in page.reply_lbl.text()


def test_selftest_mechanic_check_reports_missing_models_and_the_route_loaded(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from ai import model_paths
    from app import main as app_main
    from app.pages import mechanic_page
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: tmp_path / "u")
    monkeypatch.setattr(model_paths, "resource_root", lambda: tmp_path / "r")
    missing = app_main.mechanic_check()
    assert missing["status"] == "models_missing" and len(missing["missing"]) == 7    # not a program failure
    monkeypatch.setattr(model_paths, "missing_files", lambda dirs=None: [])
    fake = SimpleNamespace(embedding=SimpleNamespace(backend="onnx"), top=lambda t, k: [("cooling", 0.9)],
                           similar=lambda t, k: [{}] * k)
    monkeypatch.setattr(mechanic_page, "load_models", lambda: fake)
    out = app_main.mechanic_check()
    assert (out["status"], out["backend"], out["top_system"], out["similar_cases"]) == ("ok", "onnx", "cooling", 3)


def test_window_mechanic_check_reports_a_timeout_instead_of_quitting_silently(tmp_path, qtbot, monkeypatch):
    """A reply slower than the limit used to end the check with exit 0 and no file; now it says "timeout"."""
    import json

    from app import main as app_main
    monkeypatch.setattr(MechanicPage, "submit", lambda self: None)          # the reply never comes
    exits, out = [], tmp_path / "smoke.json"
    win = SimpleNamespace(state=AppState(Repository(connect(tmp_path / "w.sqlite3"))))
    app = SimpleNamespace(quit=lambda: exits.append(0), exit=exits.append)
    app_main.gui_mechanic_check(win, str(out), app, timeout_s=0.05)
    qtbot.waitUntil(out.exists, timeout=3000)
    assert json.loads(out.read_text(encoding="utf-8"))["outcome"] == "timeout" and exits == [1]


def test_window_mechanic_check_reports_done_only_for_a_written_reply(tmp_path, qtbot, monkeypatch):
    """REV-066: a written reply is done (exit 0); an answer without one, as when the chat model is down, is
    no_reply and ends the check with a failure code."""
    import json

    from app import main as app_main
    for reply, expected, code in (("الأسباب المحتملة: مروحة الرادياتير", "done", 0), (None, "no_reply", 1)):
        monkeypatch.setattr(MechanicPage, "submit", lambda self, reply=reply: self._show(_answer(reply=reply)))
        exits, out = [], tmp_path / f"smoke_{expected}.json"
        win = SimpleNamespace(state=AppState(Repository(connect(tmp_path / f"{expected}.sqlite3"))))
        app = SimpleNamespace(quit=lambda exits=exits: exits.append(0), exit=exits.append)
        app_main.gui_mechanic_check(win, str(out), app, timeout_s=30)
        assert json.loads(out.read_text(encoding="utf-8"))["outcome"] == expected and exits == [code]


def test_missing_models_name_the_file_and_where_to_put_them(tmp_path, qtbot):
    def missing(text, session, **kw):
        raise FileNotFoundError(2, "local models not downloaded", str(tmp_path / "onnx" / "model.onnx_data"))

    page = _page(tmp_path, qtbot, missing)
    page.text.setPlainText("صوت في العفشة")
    page.submit()
    qtbot.waitUntil(lambda: not page.answer.isHidden(), timeout=5000)
    text = page.reply_lbl.text()
    assert "model.onnx_data" in text and "models" in text and ("مش متنزلة" in text or "not on this computer" in text)


def test_measurement_models_hold_out_the_questions_before_any_retrieval_rev068(monkeypatch):
    """REV-068: the full-path measurement gets its own models, already without the measured questions; the
    app's shared models are not touched, and a measurement that names no questions is refused."""
    import numpy as np
    import pytest

    from ai.complaint import EmbeddingComplaintModel
    from app.pages import mechanic_page

    class Encoder:
        def encode(self, texts, **_k):
            return np.stack([np.array([1, 0], dtype="float32") if t.startswith("Brakes") else
                             np.array([0, 1], dtype="float32") for t in texts])

    def build():
        emb = object.__new__(EmbeddingComplaintModel)
        emb.encoder, emb.index_sha256, emb.held_out = Encoder(), "abc", None
        emb.cases = [{"id": "1", "title": "Brakes squeal"}, {"id": "5", "title": "Radio is dead"}]
        emb.index = np.array([[1, 0], [0, 1]], dtype="float32")
        return SimpleNamespace(embedding=emb, similar=emb.similar)

    app_models = object()
    monkeypatch.setattr(mechanic_page, "_MODELS", app_models)
    models, report = mechanic_page.load_models_for_measurement([{"id": "1", "title": "Brakes squeal"}], build=build)
    assert [c["id"] for c in models.similar("Brakes squeal. ", 2)] == ["5"]    # first retrieval: already held out
    assert report["removed"] == 1 and report["used_index_sha256"] == models.embedding.used_index_sha256()
    assert mechanic_page._MODELS is app_models
    with pytest.raises(ValueError, match="no questions"):
        mechanic_page.load_models_for_measurement([], build=build)


def test_scan_state_is_said_in_words_and_case_links_take_the_theme_colour_t17(tmp_path, qtbot):
    """T17 (5 Dec captures): the Arabic note showed the internal word «complete», and the case links kept the
    default blue, which is unreadable on the dark theme."""
    from app import theme
    from app.i18n import lang, set_lang
    ans = _answer()
    ans.evidence = {"has_data": True, "connected": False, "origin": "live_obd", "recorded_at": "2026-12-02 03:40",
                    "scan": "complete", "codes": []}
    before_lang, before_mode = lang(), theme.MODE
    set_lang("ar")
    try:
        for mode in ("light", "dark"):
            theme.apply(mode)
            page = _page(tmp_path, qtbot, lambda text, session, **kw: ans)
            page.text.setPlainText("الحرارة بتعلى")
            page.submit()
            qtbot.waitUntil(lambda p=page: not p.answer.isHidden() and p.ask_btn.isEnabled(), timeout=5000)
            assert "والفحص كامل" in page.note_lbl.text() and "complete" not in page.note_lbl.text()
            assert f"color: {theme.LINK}" in page.cases_lbl.text()
    finally:
        theme.apply(before_mode)
        set_lang(before_lang)


def test_no_codes_reads_none_only_after_a_complete_scan_rev069(tmp_path, qtbot):
    """REV-069: an empty code list was shown as «مفيش» whatever the scan state, so an unrun scan read as clean."""
    from app.i18n import lang, set_lang
    cases = {  # (scan, codes) -> words expected after «الأكواد:» / "Codes:", per language
        ("complete", ()): {"ar": "الأكواد: مفيش،", "en": "Codes: none;"},
        ("not_run", ()): {"ar": "الأكواد: ما اتقرتش،", "en": "Codes: not read;"},
        ("incomplete", ()): {"ar": "الأكواد: ما وصلش أكواد،", "en": "Codes: none received;"},
        ("incomplete", ("P0128",)): {"ar": "الأكواد: P0128،", "en": "Codes: P0128;"},
        (None, ()): {"ar": "الأكواد: غير معروف،", "en": "Codes: unknown;"},
    }
    before = lang()
    try:
        for (scan, codes), want in cases.items():
            for language in ("ar", "en"):
                set_lang(language)
                ans = _answer()
                ans.evidence = {"has_data": True, "connected": False, "origin": "live_obd", "scan": scan,
                                "recorded_at": "2026-12-02 03:40", "codes": [{"code": c} for c in codes]}
                page = _page(tmp_path, qtbot, lambda text, session, a=ans, **kw: a)
                page.text.setPlainText("الحرارة بتعلى")
                page.submit()
                qtbot.waitUntil(lambda p=page: not p.answer.isHidden() and p.ask_btn.isEnabled(), timeout=5000)
                note = page.note_lbl.text()
                assert want[language] in note, (scan, codes, language, note)
                if scan != "complete":
                    assert "مفيش" not in note and "none;" not in note, (scan, language, note)
    finally:
        set_lang(before)


def test_scan_note_names_only_the_modules_that_answered_rev047(tmp_path, qtbot):
    """REV-047 (MSG-037): the screen said a clean scan «بيغطي المحرك والفتيس بس» with no answering module recorded.
    From the session to the screen: the note carries the evidence's scope, and names addresses only when recorded."""
    import numpy as np
    import pandas as pd

    from ai.mechanic import session_evidence
    from app.i18n import lang, set_lang
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis

    def evidence(scan):
        data = pd.DataFrame({"t_s": np.arange(30.0), "speed_kmh": 0.0, "rpm": 750.0})
        return session_evidence(NormalizedSession(data, SessionMetadata(
            "obd:COM5", DataOrigin.LIVE_OBD, TimeBasis.RELATIVE_RECORDED, diagnostic_scan=scan)))

    silent = {"status": "ok", "codes": [], "pending": {"status": "ok", "codes": []}, "mil": False}
    answered = {**silent, "requests": {"03": {"replies": [{"tx_id": "7E8", "raw": "43 00"}]}}}
    before = lang()
    try:
        for language in ("ar", "en"):
            set_lang(language)
            for scan, named in ((silent, None), (answered, "7E8")):
                ans = _answer()
                ans.evidence = evidence(scan)
                page = _page(tmp_path, qtbot, lambda text, session, a=ans, **kw: a)
                page.text.setPlainText("الحرارة بتعلى")
                page.submit()
                qtbot.waitUntil(lambda p=page: not p.answer.isHidden() and p.ask_btn.isEnabled(), timeout=5000)
                note = page.note_lbl.text()
                assert "المحرك والفتيس بس" not in note and "engine and transmission only" not in note, note
                assert ("مش سلامة العربية كلها" if language == "ar" else "not a whole-car result") in note, note
                if named:
                    assert named in note, note
                else:
                    assert ("ما اتسجلش أنهي وحدة ردت" if language == "ar" else "was not recorded") in note, note
    finally:
        set_lang(before)


def test_tab_leaves_the_text_boxes_instead_of_typing_a_tab_t17(tmp_path, qtbot):
    """T17 condition 3: a keyboard user must be able to Tab out of the complaint and answer boxes."""
    page = _page(tmp_path, qtbot, lambda text, session, **kw: _answer())
    assert page.text.tabChangesFocus() and page.answer_box.tabChangesFocus()


def test_the_wait_shows_the_real_steps_the_seconds_and_a_workshop_word(tmp_path, qtbot):
    """Owner, 6 Dec 2026: «حطي ايي حاجه … مسليه لحد ما التحميل بتاع الرد يخلص». The wait shows the steps
    ask_mechanic reports, the cases found, the seconds so far and a glossary word; it goes away with the reply."""
    import threading
    release = threading.Event()

    def ask(text, session, progress=None, **kw):
        progress("understand")
        progress("search")
        progress("rank", {"cases": 5})
        release.wait(10)
        return _answer()

    page = _page(tmp_path, qtbot, ask)
    page.text.setPlainText("الحرارة بتعلى في الزحمة")
    page.submit()
    try:
        qtbot.waitUntil(lambda: "<b>← " in page.wait_steps.text(), timeout=5000)
        steps = page.wait_steps.text()
        assert not page.wait.isHidden() and not page.ask_btn.isEnabled()
        assert "✓ بيفهم كلامك" in steps and "لقى 5 حالات" in steps and "<b>← بيرتّب الأسباب المحتملة</b>" in steps
        assert "· بيكتب الرد" in steps                                   # not reached yet
        assert "ثانية" in page.wait_time.text()
        word = page.wait_word.text()
        assert word.startswith("كلمة من الورشة: «") and "» يعني " in word
        page._next_word()
        assert page.wait_word.text() != word                             # the word changes
    finally:
        release.set()
    qtbot.waitUntil(lambda: not page.answer.isHidden() and page.ask_btn.isEnabled(), timeout=5000)
    assert page.wait.isHidden() and not page._tick.isActive() and not page._word_timer.isActive()


def test_an_ask_without_progress_still_works_and_the_wait_still_goes_away(tmp_path, qtbot):
    page = _page(tmp_path, qtbot, lambda text, session, vehicle=None, history=None: _answer())
    page.text.setPlainText("الحرارة بتعلى")
    page.submit()
    qtbot.waitUntil(lambda: not page.answer.isHidden() and page.ask_btn.isEnabled(), timeout=5000)
    assert page.wait.isHidden() and page.reply_lbl.text().startswith("الأسباب المحتملة")


def test_the_models_load_while_the_owner_types_only_in_the_real_assistant(tmp_path, qtbot, monkeypatch):
    """The head start runs for the real assistant (no ask given), never with a test's ask or with
    AUTOGUARD_NO_WARMUP set; a missing model is left for the question to report."""
    from PySide6.QtCore import QRunnable

    from app.pages import mechanic_page
    started = []

    class Recorder(QRunnable):
        def run(self):
            started.append(1)

    monkeypatch.setattr(mechanic_page, "_WarmJob", Recorder)
    _page(tmp_path, qtbot, lambda *a, **k: _answer())
    page = mechanic_page.MechanicPage(AppState(Repository(connect(tmp_path / "w.sqlite3"))))   # env set: no start
    qtbot.addWidget(page)
    mechanic_page.QThreadPool.globalInstance().waitForDone(5000)
    assert started == []
    monkeypatch.delenv("AUTOGUARD_NO_WARMUP")
    real = mechanic_page.MechanicPage(AppState(Repository(connect(tmp_path / "r.sqlite3"))))
    qtbot.addWidget(real)
    mechanic_page.QThreadPool.globalInstance().waitForDone(5000)
    assert started == [1]

    calls = []
    monkeypatch.setattr(mechanic_page, "_ensure_server", lambda: calls.append("server"))
    monkeypatch.setattr("ai.complaint.warm_chat_model", lambda: calls.append("chat") or True)
    monkeypatch.setattr(mechanic_page, "load_models", lambda: calls.append("models"))
    mechanic_page.warm_up()
    assert calls == ["models", "server", "chat"]
    calls.clear()

    def missing():
        raise FileNotFoundError("local models not downloaded")

    monkeypatch.setattr(mechanic_page, "load_models", missing)
    mechanic_page.warm_up()
    assert calls == []


def test_send_answer_shows_it_was_taken_scrolls_to_the_wait_and_keeps_the_conversation(tmp_path, qtbot):
    """Field session 22: the owner pressed «ابعت ردّك» many times. The wait card opened at the top of the page,
    out of view, and the button stayed enabled, so nothing near it changed while the reply was prepared."""
    import threading

    from PySide6.QtWidgets import QScrollArea
    release, calls = threading.Event(), []

    def ask(text, session, **kw):
        calls.append((text, kw.get("history")))
        if len(calls) == 2:
            release.wait(5)
        return SimpleNamespace(reply="رد", question="هل المروحة بتلف؟" if len(calls) == 1 else "",
                               history=kw.get("history") or [], systems=[("cooling", 0.9)], similar=[],
                               evidence={"connected": False})

    page = _page(tmp_path, qtbot, ask)
    page.resize(700, 300)
    page.show()
    page.text.setPlainText("الحرارة بتعلى في الزحمة")
    page.submit()
    qtbot.waitUntil(lambda: page.ask_btn.isEnabled() and not page.followup.isHidden(), timeout=5000)
    page.send_answer()                                   # empty answer box: says so instead of doing nothing
    assert len(calls) == 1 and page.reply_note.isVisible() and page.reply_note.text()
    bar = page.findChild(QScrollArea).verticalScrollBar()
    bar.setValue(bar.maximum())                          # the owner is at the bottom, next to the button
    page.text.clear()                                    # an emptied complaint box must not lose the answer
    page.answer_box.setPlainText("لا واقفة")
    try:
        page.send_answer()
        qtbot.waitUntil(lambda: len(calls) == 2, timeout=5000)
        assert not page.reply_btn.isEnabled() and not page.answer_box.isEnabled()
        assert page.reply_btn.text() in ("بيجهّز الرد…", "Preparing the reply…")
        view = page.findChild(QScrollArea).viewport()
        top = lambda: page.wait.mapTo(view, page.wait.rect().topLeft()).y()
        qtbot.waitUntil(lambda: 0 <= top() < view.height(), timeout=3000)     # scrolled into view
        page.reply_btn.click()
        page.send_answer()
        assert len(calls) == 2
    finally:
        release.set()
    qtbot.waitUntil(lambda: page.ask_btn.isEnabled() and not page.answer.isHidden(), timeout=5000)
    assert calls[1] == ("الحرارة بتعلى في الزحمة", [{"question": "هل المروحة بتلف؟", "answer": "لا واقفة"}])
    assert page.reply_btn.isEnabled() and page.answer_box.isEnabled()
    assert page.reply_btn.text() in ("ابعت ردّك", "Send your answer")
