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
M3_DIR = ROOT / "models/complaint_system_m3"
ENCODER_DIR = ROOT / "models/embeddings/bge-m3"
TFIDF_DIR = ROOT / "models/complaint_system"
_MODELS = None
_MODELS_LOCK = threading.Lock()


def default_ask(complaint: str, session, vehicle: dict | None = None):
    """Load the local models once, then ask. Raises FileNotFoundError when they are not on this machine."""
    global _MODELS
    from ai.complaint import AveragedComplaintModel, ComplaintModel, EmbeddingComplaintModel
    from ai.mechanic import ask_mechanic
    with _MODELS_LOCK:
        if _MODELS is None:
            needed = (M3_DIR / "classifier.joblib", M3_DIR / "case_vectors.npy", M3_DIR / "cases.jsonl",
                      ENCODER_DIR / "pytorch_model.bin", TFIDF_DIR / "model.joblib")
            if not all(p.exists() for p in needed):     # the index and BGE-M3 are local files, not in git
                raise FileNotFoundError("local models not downloaded")
            _MODELS = AveragedComplaintModel(EmbeddingComplaintModel(M3_DIR, ENCODER_DIR),
                                             ComplaintModel.load(TFIDF_DIR))
            # REV-057: a knowledge table reaches the owner only when it is approved with its exact fingerprint
            # (datasets/knowledge_approvals.json); today all of them are research, so none is loaded here.
            from ai.knowledge import PATTERNS, WARNING_LIGHTS, PatternIndex, WarningLightIndex, knowledge_approved
            from ai.mechanic import OWNER_CHECKS, owner_checks
            encoder = _MODELS.embedding.encoder

            def encode(texts):
                return encoder.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)
            _MODELS.patterns = PatternIndex.load(encode) if knowledge_approved(PATTERNS) else None
            _MODELS.lights = WarningLightIndex.load(encode) if knowledge_approved(WARNING_LIGHTS) else None
            _MODELS.owner_checks = owner_checks() if knowledge_approved(OWNER_CHECKS) else None
    return ask_mechanic(complaint, _MODELS, session=session, vehicle=vehicle)


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _AskJob(QRunnable):
    def __init__(self, ask, complaint, session, vehicle=None):
        super().__init__()
        self.ask, self.complaint, self.session, self.vehicle = ask, complaint, session, vehicle
        self.sig = _Signals()

    def run(self) -> None:
        try:
            self.sig.done.emit(self.ask(self.complaint, self.session, vehicle=self.vehicle))
        except FileNotFoundError:
            self.sig.failed.emit(pick("الموديلات المحلية مش متنزلة على الجهاز ده، فالمساعد مش متاح هنا.",
                                      "The local models are not on this computer, so the assistant is unavailable."))
        except Exception as exc:  # the reply is optional; the page must say what failed, never freeze
            self.sig.failed.emit(pick(f"حصلت مشكلة وإحنا بنجهّز الرد: {type(exc).__name__}",
                                      f"Something failed while preparing the reply: {type(exc).__name__}"))


class MechanicPage(QWidget):
    def __init__(self, state: AppState, ask=None, parent=None):
        super().__init__(parent)
        self.state, self.ask = state, ask or default_ask
        self._job: _AskJob | None = None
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
                                "and whether a warning light is on."), 10.5))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(pick("مثال: الحرارة بتعلى لما بقف في الزحمة والمروحة مش بتشتغل",
                                          "Example: the temperature rises in traffic and the fan does not run"))
        self.text.setAccessibleName(pick("وصف المشكلة", "Problem description"))
        self.text.setFixedHeight(96)
        lay.addWidget(self.text)
        row = QHBoxLayout()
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
        self.reply_lbl = wrap("", 11)
        self.reply_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.systems_lbl = muted("")
        self.cases_lbl = wrap("", 10)
        self.cases_lbl.setOpenExternalLinks(True)
        self.note_lbl = wrap("", 9.5, False, theme.MUTED)
        for w in (self.answer_title, self.reply_lbl, self.systems_lbl, self.cases_lbl, self.note_lbl):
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
        session = self.state.session if self.use_session.isChecked() else None
        self._job = _AskJob(self.ask, complaint, session, self._vehicle())
        self._job.sig.done.connect(self._show)
        self._job.sig.failed.connect(self._fail)
        QThreadPool.globalInstance().start(self._job)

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
        self.reply_lbl.setText(message)
        self.systems_lbl.setText("")
        self.cases_lbl.setText("")
        self.note_lbl.setText("")

    def _show(self, ans) -> None:
        from ai.complaint import SYSTEMS
        self._finish()
        self.answer.show()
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
        cases = "<br>".join(f'<a href="{html.escape(c["link"])}">{html.escape(c["title"])}</a>' for c in ans.similar)
        self.cases_lbl.setText(pick("حالات حقيقية لعربيات تانية (معلومة عامة): ",
                                    "Real cases from other cars (general information): ") + "<br>" + cases)
        ev = ans.evidence
        if ev.get("connected"):
            codes = ", ".join(c["code"] for c in ev.get("codes", [])) or pick("مفيش", "none")
            live = ev.get("origin") == "live_obd"
            source = (pick("تسجيل سابق من المحوّل بتاعك", "a past recording from your adapter") if live
                      else pick("ملف مستورد، ومش متأكدين إنه عربيتك", "an imported file, not confirmed as your car"))
            self.note_lbl.setText(pick(f"البيانات المستخدمة: {source}، بتاريخ {ev.get('recorded_at')}. الأكواد: {codes}، "
                                       f"والفحص {ev['scan']}، وده بيغطي المحرك والفتيس بس.",
                                       f"Data used: {source}, recorded {ev.get('recorded_at')}. Codes: {codes}; scan "
                                       f"{ev['scan']}, covering engine and transmission only."))
        elif ev.get("excluded"):
            self.note_lbl.setText(pick("الجلسة المفتوحة بيانات تجريبية، فما استخدمناهاش كأنها عربيتك.",
                                       "The open session is demo data, so it was not used as your car."))
        else:
            self.note_lbl.setText(pick("الرد ده من غير بيانات من العربية.", "This reply uses no data from the car."))
