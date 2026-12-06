"""«اسأل الميكانيكي»: the owner describes the problem in his own words and gets likely causes, one question
that separates them, safe checks he can do, and what to tell the mechanic (T14).

The work runs off the GUI thread. The first question loads the local models (several seconds); a missing
model or a stopped chat server is said plainly and the evidence that exists is still shown.
"""
from __future__ import annotations

import html
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from app import theme
from app.i18n import lang, pick
from app.state import AppState
from app.widgets.common import Card, Pill, button, h1, h2, muted, wrap

ROOT = Path(__file__).resolve().parents[2]
# Model folders are resolved at ask time (ai/model_paths): the user's copy first, then models/ beside the code.
_MODELS = None
_MODELS_LOCK = threading.Lock()


def _build_models():
    """A fresh set of the local models with the approved knowledge tables. Raises FileNotFoundError when they
    are not on this machine."""
    from ai.complaint import AveragedComplaintModel, ComplaintModel, EmbeddingComplaintModel
    from ai.model_paths import missing_files, model_dirs, write_diagnosis
    dirs = model_dirs()
    missing = missing_files(dirs)        # weights and index are local files, not in git or the EXE
    if missing:
        write_diagnosis()                # what the search saw, in the log folder and next to the program
        raise FileNotFoundError(2, "local models not downloaded", missing[0])
    models = AveragedComplaintModel(EmbeddingComplaintModel(dirs["m3"], dirs["encoder"]),
                                    ComplaintModel.load(dirs["tfidf"]))
    # REV-057: a knowledge table reaches the owner only when it is approved with its exact fingerprint
    # (datasets/knowledge_approvals.json); today all of them are research, so none is loaded here.
    from ai.knowledge import (
        WARNING_LIGHTS,
        PatternIndex,
        WarningLightIndex,
        approved_pattern_table,
        knowledge_approved,
    )
    from ai.mechanic import OWNER_CHECKS, owner_checks
    encoder = models.embedding.encoder

    def encode(texts):
        return encoder.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)
    table = approved_pattern_table()
    models.patterns = PatternIndex.load(encode, table) if table else None
    models.lights = WarningLightIndex.load(encode) if knowledge_approved(WARNING_LIGHTS) else None
    models.owner_checks = owner_checks() if knowledge_approved(OWNER_CHECKS) else None
    from ai.safety import RED_FLAG_FILES, RedFlags  # owner's words that mean stop now (MSG-024, MSG-026)
    models.red_flags = RedFlags.load_many([p for p in RED_FLAG_FILES if knowledge_approved(p)])
    import json as _json  # which car's manual the checks come from (REV-060)
    models.owner_checks_vehicle = (_json.loads(OWNER_CHECKS.read_text(encoding="utf-8"))
                                   .get("vehicle_reference") if OWNER_CHECKS.exists() else None)
    return models


def load_models():
    """The local models, loaded once for the whole app. Raises FileNotFoundError when they are not on this
    machine. Also used by the packaged self-test (app/main.py, AUTOGUARD_SELFTEST_MECHANIC)."""
    global _MODELS
    with _MODELS_LOCK:
        if _MODELS is None:
            _MODELS = _build_models()
    return _MODELS


def load_models_for_measurement(questions: list[dict], build=None):
    """REV-068: the entry for measuring the full path on Stack Exchange questions. A fresh set of the app's
    models (the app's own set is not touched) with the questions taken out of the similar-cases index before
    any retrieval can run. Returns the models and the hold-out report (fingerprints of the file and of the
    index actually searched). Refuses an empty question list: a measurement must say what it holds out."""
    if not questions:
        raise ValueError("no questions to hold out: name the measured questions")
    models = (build or _build_models)()
    report = models.embedding.hold_out(questions)
    return models, report


def default_ask(complaint: str, session, vehicle: dict | None = None, history: list[dict] | None = None):
    """Load the local models once, then ask. Raises FileNotFoundError when they are not on this machine."""
    from ai.mechanic import ask_mechanic
    from ai.ollama_server import ensure_ollama
    models = load_models()
    ensure_ollama()          # starts the installed server, hidden, if it is down; if not, the reply says so
    return ask_mechanic(complaint, models, session=session, vehicle=vehicle, history=history)


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _AskJob(QRunnable):
    def __init__(self, ask, complaint, session, vehicle=None, history=None):
        super().__init__()
        self.ask, self.complaint, self.session, self.vehicle = ask, complaint, session, vehicle
        self.history = history or []
        self.sig = _Signals()

    def run(self) -> None:
        try:
            self.sig.done.emit(self.ask(self.complaint, self.session, vehicle=self.vehicle, history=self.history))
        except ImportError as exc:
            # BGE-M3 runs on onnxruntime + tokenizers, which the EXE bundles (PyTorch is left out); say which
            # library is missing instead of a generic failure.
            name = getattr(exc, "name", None) or str(exc)
            self.sig.failed.emit(pick(f"المساعد محتاج مكتبة مش موجودة في النسخة دي من البرنامج ({name}).",
                                      f"The assistant needs a library this copy of the program does not have "
                                      f"({name})."))
        except FileNotFoundError as exc:
            # Say which file and where to put the models, and keep it in the log, so a report can be traced.
            import logging

            from ai.model_paths import user_models_dir
            logging.getLogger(__name__).warning("mechanic: a file it needs is missing: %s", exc.filename or exc)
            name = f" (ناقص: {exc.filename})" if exc.filename else ""          # the full path: which folder
            name_en = f" (missing: {exc.filename})" if exc.filename else ""
            self.sig.failed.emit(pick(
                f"الموديلات المحلية مش متنزلة على الجهاز ده{name}، فالمساعد مش متاح هنا. انسخ فولدر models "
                f"من الجهاز اللي عليه البرنامج شغال لـ{user_models_dir()} أو جنب البرنامج نفسه.",
                f"The local models are not on this computer{name_en}, so the assistant is unavailable. Copy the "
                f"models folder from a computer where it works to {user_models_dir()} or next to the program."))
        except Exception as exc:  # noqa: BLE001 - the reply is optional; the page must say what failed, never freeze
            self.sig.failed.emit(pick(f"حصلت مشكلة وإحنا بنجهّز الرد: {type(exc).__name__}",
                                      f"Something failed while preparing the reply: {type(exc).__name__}"))


class MechanicPage(QWidget):
    def __init__(self, state: AppState, ask=None, parent=None, live=None):
        """``live``: when the page is opened from an open connection, a function returning what the connection
        has read so far (a fresh snapshot for every question); the page then uses that, not the open session."""
        super().__init__(parent)
        self.state, self.ask, self._live = state, ask or default_ask, live
        self._job: _AskJob | None = None
        self._complaint, self._history, self._pending_question = "", [], ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setSpacing(12)
        outer.addWidget(scroll)

        lay.addWidget(h1(pick("اسأل الميكانيكي", "Ask the mechanic")))
        lay.addWidget(wrap(pick("اكتب المشكلة بكلامك: إمتى بتحصل، وبتسمع أو بتحس بإيه، وفيه لمبة منورة ولا لأ.",
                                "Describe the problem in your words: when it happens, what you hear or feel, "
                                "and whether a warning light is on. The mechanic understands and replies in Egyptian "
                                "Arabic only."), 10.5))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(pick("مثال: الحرارة بتعلى لما بقف في الزحمة والمروحة مش بتشتغل",
                                          "Example, in Egyptian Arabic: الحرارة بتعلى لما بقف في الزحمة والمروحة مش بتشتغل"))
        self.text.setAccessibleName(pick("وصف المشكلة", "Problem description"))
        self.text.setFixedHeight(96)
        self.text.setTabChangesFocus(True)        # T17: Tab moves on to the next control, it does not type a tab
        lay.addWidget(self.text)
        row = QHBoxLayout()
        if live is not None:
            self.use_session = QCheckBox(pick("استخدم قراءات العربية من الوصلة الشغالة دلوقتي",
                                              "Use the car's live readings from the open connection"))
            self.use_session.setChecked(True)
            lay.addWidget(wrap(pick("الأكواد اتقرت أول ما اتصلت، والقراءات من الوصلة لحد لحظة السؤال. "
                                    "اسأل والعربية واقفة.",
                                    "The codes were read when you connected; the readings are the connection's so "
                                    "far, up to the moment you ask. Ask with the car parked."), 9.5, False, theme.MUTED))
        else:
            self.use_session = QCheckBox(pick("استخدم بيانات العربية من الجلسة المفتوحة", "Use the open session's car data"))
            self.use_session.setChecked(state.session is not None)
            self.use_session.setEnabled(state.session is not None)
        self.ask_btn = button(pick("اسأل", "Ask"), "primary", self.submit)
        self.status = Pill("", theme.MUTED, theme.NEUTRAL_SOFT)
        self.status.hide()
        row.addWidget(self.use_session)
        row.addStretch()
        row.addWidget(self.status)
        row.addWidget(self.ask_btn)
        lay.addLayout(row)

        self.answer = Card()
        self.answer_title = h2(pick("رد الميكانيكي", "Mechanic's reply"))
        # How urgent, decided by the cause ranking; stop_now is the one that must never be missed.
        self.urgency_pill = Pill("", theme.MUTED, theme.NEUTRAL_SOFT)
        self.urgency_pill.hide()
        self.reply_lbl = wrap("", 11)
        self.reply_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.systems_lbl = muted("")
        self.cases_lbl = wrap("", 10)
        self.cases_lbl.setOpenExternalLinks(True)
        self.note_lbl = wrap("", 9.5, False, theme.MUTED)
        # The follow-up loop (plan §1): the owner answers the separating question and the causes are re-ranked.
        self.history_lbl = wrap("", 10, False, theme.MUTED)
        self.question_lbl = wrap("", 10.5, True)
        self.answer_box = QPlainTextEdit()
        self.answer_box.setFixedHeight(60)
        self.answer_box.setTabChangesFocus(True)
        self.answer_box.setPlaceholderText(pick("ردّك على سؤال الميكانيكي", "Your answer to the mechanic's question"))
        self.answer_box.setAccessibleName(pick("ردّك على السؤال", "Your answer"))
        self.reply_btn = button(pick("ابعت ردّك", "Send your answer"), "primary", self.send_answer)
        self.followup = QWidget()
        fl = QVBoxLayout(self.followup)
        fl.setContentsMargins(0, 8, 0, 0)
        for w in (self.question_lbl, self.answer_box, self.reply_btn):
            fl.addWidget(w)
        self.followup.hide()
        for w in (self.answer_title, self.urgency_pill, self.history_lbl, self.reply_lbl, self.followup, self.systems_lbl,
                  self.cases_lbl, self.note_lbl):
            self.answer.lay.addWidget(w)
        self.answer.hide()
        lay.addWidget(self.answer)
        lay.addWidget(wrap(pick("المساعد ده تجريبي: بيقول الأسباب المحتملة من الأدلة المتاحة، ومش بيأكد إن قطعة بعينها بايظة. "
                                "لو الفرامل مش طبيعية أو الحرارة قربت من الأحمر أو لمبة الزيت نوّرت، وقّف العربية واطلب مساعدة.",
                                "This assistant is experimental: it lists likely causes from the available evidence and "
                                "never confirms that a part has failed. If the brakes feel wrong, the temperature nears "
                                "red or the oil light comes on, stop and get help."), 9.5, False, theme.MUTED))
        lay.addStretch()

    # ---- asking -------------------------------------------------------------------------------------------
    def submit(self) -> None:
        complaint = self.text.toPlainText().strip()
        if not complaint or self._job is not None:            # no empty question, no second request at once
            return
        self.ask_btn.setEnabled(False)
        self.status.setText(pick("بيجهّز الرد…", "Preparing the reply…"))
        self.status.show()
        if complaint != self._complaint:          # a new complaint starts a new conversation
            self._complaint, self._history, self._pending_question = complaint, [], ""
        if not self.use_session.isChecked():
            session = None
        elif self._live is not None:
            session = self._live()               # what the open connection has read up to this question
        else:
            session = self.state.session
        self._job = _AskJob(self.ask, complaint, session, self._vehicle(), list(self._history))
        self._job.sig.done.connect(self._show)
        self._job.sig.failed.connect(self._fail)
        QThreadPool.globalInstance().start(self._job)

    def send_answer(self) -> None:
        """Add the owner's answer to the conversation and ask again with it."""
        answer = self.answer_box.toPlainText().strip()
        if not answer or not self._pending_question or self._job is not None:
            return
        self._history.append({"question": self._pending_question, "answer": answer})
        self.answer_box.clear()
        self.submit()

    def _vehicle(self) -> dict | None:
        """The session's car, else the car chosen in «عربياتي»; None when neither is known (REV-059)."""
        profile = self.state.vehicle_profile()
        if profile is None:
            vid = self.state.repo.get_setting("active_vehicle_id")
            profile = next((v for v in self.state.repo.list_vehicles() if v["id"] == vid), None)
        if not profile:
            return None
        # No market column exists yet (model_json belongs to the personal model, not to the car's identity), so
        # the market stays unknown and a market-specific manual is not applied (REV-059).
        return {"make": profile.get("make"), "model": profile.get("model"), "year": profile.get("year"),
                "market": profile.get("market")}

    def _finish(self) -> None:
        self._job = None
        self.ask_btn.setEnabled(True)
        self.status.hide()

    def _fail(self, message: str) -> None:
        self._finish()
        self.answer.show()
        self.followup.hide()
        self.reply_lbl.setText(message)
        self.systems_lbl.setText("")
        self.cases_lbl.setText("")
        self.note_lbl.setText("")

    def _show(self, ans) -> None:
        from ai.complaint import SYSTEMS
        self._finish()
        self.answer.show()
        turns = getattr(ans, "history", []) or []
        self.history_lbl.setText("<br>".join(
            pick(f"سألتك: {html.escape(t['question'])}<br>قلت: {html.escape(t['answer'])}",
                 f"I asked: {html.escape(t['question'])}<br>You said: {html.escape(t['answer'])}") for t in turns))
        self.history_lbl.setVisible(bool(turns))
        self._pending_question = getattr(ans, "question", "") if ans.reply else ""
        self.question_lbl.setText(pick("سؤال الميكانيكي ليك: ", "The mechanic asks: ") + self._pending_question)
        self.followup.setVisible(bool(self._pending_question))
        level = getattr(ans, "urgency", "") if ans.reply else ""
        labels = {"stop_now": (pick("وقّف حالًا", "Stop now"), theme.WARNING, theme.WARNING_SOFT),
                  "soon": (pick("روح لفني قريب", "See a mechanic soon"), theme.ATTENTION, theme.ATTENTION_SOFT),
                  "routine": (pick("مش مستعجل", "Not urgent"), theme.MUTED, theme.NEUTRAL_SOFT)}
        if level in labels:
            text, fg, bg = labels[level]
            self.urgency_pill.set(text, fg, bg)
        self.urgency_pill.setVisible(level in labels)
        if ans.reply:
            self.reply_lbl.setText(ans.reply)
        else:
            self.reply_lbl.setText(pick("موديل الكلام المحلي مش شغال دلوقتي، فمفيش رد مكتوب. "
                                        "دي الأنظمة الأقرب للمشكلة وحالات حقيقية شبهها:",
                                        "The local chat model is not running, so there is no written reply. "
                                        "These are the closest systems and real cases like yours:"))
        names = [f"{SYSTEMS[s][0] if lang() == 'ar' else SYSTEMS[s][1]} {p:.0%}"
                 for s, p in ans.systems if s in SYSTEMS]
        self.systems_lbl.setText(pick("الأنظمة الأقرب (تقدير موديل): ", "Closest systems (model estimate): ")
                                 + " · ".join(names))
        link = f'style="color: {theme.LINK};"'        # T17: the default link blue disappears on the dark theme
        cases = "<br>".join(f'<a href="{html.escape(c["link"])}" {link}>{html.escape(c["title"])}</a>'
                            for c in ans.similar)
        self.cases_lbl.setText(pick("حالات حقيقية لعربيات تانية (معلومة عامة): ",
                                    "Real cases from other cars (general information): ") + "<br>" + cases)
        ev = ans.evidence
        if ev.get("has_data"):
            got = ", ".join(c["code"] for c in ev.get("codes", []))
            # REV-069: "none" only after a complete scan; an unrun scan is never shown as a clean one.
            codes = {"complete": got or pick("مفيش", "none"),
                     "incomplete": got or pick("ما وصلش أكواد", "none received"),
                     "not_run": pick("ما اتقرتش", "not read")}.get(ev.get("scan"), got or pick("غير معروف", "unknown"))
            if ev.get("connected"):
                source = pick("القراءات الحية من الوصلة الشغالة دلوقتي", "live readings from the open connection")
            elif ev.get("origin") == "live_obd":
                source = pick("تسجيل سابق من المحوّل بتاعك، مش اتصال دلوقتي", "a past recording from your adapter, not a live connection")
            else:
                source = pick("ملف مستورد، ومش متأكدين إنه عربيتك", "an imported file, not confirmed as your car")
            scan = {"complete": pick("كامل", "complete"), "incomplete": pick("ناقص", "incomplete"),
                    "not_run": pick("ما اتعملش", "not run")}.get(ev.get("scan"), pick("غير معروف", "unknown"))
            # REV-047: the scan's reach comes from the evidence (ai.explain.scan_scope_text), never assumed here.
            scope = pick(ev.get("scan_scope_ar", ""), ev.get("scan_scope", "")) if ev.get("scan") != "not_run" else ""
            self.note_lbl.setText(pick(f"البيانات المستخدمة: {source}، بتاريخ {ev.get('recorded_at')}. الأكواد: {codes}، "
                                       f"والفحص {scan}.",
                                       f"Data used: {source}, recorded {ev.get('recorded_at')}. Codes: {codes}; scan "
                                       f"{scan}.")
                                  + (" " + scope if scope else "")
                                  + (pick(f" ومعاها نتيجة {len(ev['guided_tests'])} من اختبارات العربية واقفة.",
                                          f" With {len(ev['guided_tests'])} parked test result(s).")
                                     if ev.get("guided_tests") else ""))
        elif ev.get("excluded"):
            self.note_lbl.setText(pick("الجلسة المفتوحة بيانات تجريبية، فما استخدمناهاش كأنها عربيتك.",
                                       "The open session is demo data, so it was not used as your car."))
        else:
            self.note_lbl.setText(pick("الرد ده من غير بيانات من العربية.", "This reply uses no data from the car."))
