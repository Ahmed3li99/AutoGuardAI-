"""Guided parked-car tests on the live connection screen (core/guided_tests.py does the judging).

The owner picks a test; each step says what to do, waits for «جاهز، ابدأ» so starting the engine or pressing the
accelerator is not counted, then counts down while the readings come in once a second. The verdict is said in words
(with the numbers it judged by) beside a status word, never colour alone, then what to tell the mechanic and where
the limits come from. In simulation a simulated parked car follows the steps and shows the chosen demo fault."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QVBoxLayout, QWidget

from app import theme
from app.i18n import pick
from app.widgets.common import Card, Pill, button, h2, muted, signal_label, wrap
from core import guided_tests as g

STATUS_WORDS = {"ok": ("سليم", "OK"), "attention": ("محتاج انتباه", "Needs attention"),
                "problem": ("فيه مشكلة", "Problem found"), "unclear": ("مش واضح", "Unclear"),
                "not_supported": ("مش مدعوم", "Not supported")}
STATUS_LEVEL = {"ok": "ok", "attention": "attention", "problem": "warning", "unclear": "none", "not_supported": "none"}
TEST_HINTS = {"charging": ("حوالي دقيقة ونص. بيقيس البطارية والموتور طافي، والدينامو وهو دايِر.",
                           "About 90 seconds: the battery with the engine off, the alternator running."),
              "warmup": ("لحد 15 دقيقة، ويبدأ والموتور بارد. بيشوف الثرموستات والسخونية.",
                         "Up to 15 minutes from a cold engine: thermostat and overheating."),
              "fuel_trim": ("دقيقتين والموتور سخن. بيفرّق بين سحب هوا وضعف البنزين.",
                            "Two minutes with a warm engine: air leak versus weak fuel delivery.")}


def _pair(t: tuple[str, str]) -> str:
    return pick(t[0], t[1])


def _vbox(w: QWidget) -> QVBoxLayout:
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    return lay


class GuidedPanel(Card):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.lay.addWidget(h2(pick("اختبارات والعربية واقفة", "Tests with the car parked")))
        self.lay.addWidget(wrap(pick("البرنامج بيقولك تعمل إيه خطوة بخطوة، وبعدين بيقولك النتيجة وتقول إيه للميكانيكي. "
                                     "كل الخطوات والعربية راكنة وفرامل اليد مشدودة.",
                                     "The program tells you what to do step by step, then the result and what to tell "
                                     "the mechanic. Every step is done parked, with the handbrake on."), 10))
        self.pick_box = QWidget()
        pick_lay = QHBoxLayout(self.pick_box)
        pick_lay.setContentsMargins(0, 0, 0, 0)
        self.test_buttons = {}
        for test in g.TESTS:
            b = button(_pair(g.title(test)), "", lambda _=False, t=test: self.start(t))
            b.setToolTip(_pair(TEST_HINTS[test]))
            b.setAccessibleDescription(_pair(TEST_HINTS[test]))
            self.test_buttons[test] = b
            pick_lay.addWidget(b)
        pick_lay.addStretch()
        self.lay.addWidget(self.pick_box)

        # Simulation only: the simulated parked car (core/data_sources/obd_simulator.py) and the demo fault it shows.
        self.demo = None
        self.demo_box = QWidget()
        demo_lay = QHBoxLayout(self.demo_box)
        demo_lay.setContentsMargins(0, 0, 0, 0)
        demo_lay.addWidget(muted(pick("عطل تجريبي (محاكاة):", "Demo fault (simulation):")))
        self.demo_fault = QComboBox()
        self.demo_fault.setAccessibleName(pick("العطل التجريبي", "Demo fault"))
        from core.data_sources.obd_simulator import PARKED_FAULTS
        for key, names in PARKED_FAULTS.items():
            self.demo_fault.addItem(_pair(names), key)
        self.demo_fault.currentIndexChanged.connect(self._demo_fault_changed)
        demo_lay.addWidget(self.demo_fault)
        demo_lay.addStretch()
        self.demo_box.hide()
        self.lay.addWidget(self.demo_box)

        self.step_lbl = wrap("", 12, True)
        self.progress_lbl = muted("")
        self.values_lbl = muted("")
        step_row = QHBoxLayout()
        self.b_go = button(pick("جاهز، ابدأ", "Ready, start"), "primary", self.begin_step)
        self.b_cancel = button(pick("إلغاء الاختبار", "Cancel the test"), "", lambda: self.cancel())
        step_row.addWidget(self.b_go)
        step_row.addWidget(self.b_cancel)
        step_row.addStretch()
        self.run_box = QWidget()
        run_lay = _vbox(self.run_box)
        run_lay.addWidget(self.step_lbl)
        run_lay.addWidget(self.progress_lbl)
        run_lay.addWidget(self.values_lbl)
        run_lay.addLayout(step_row)
        self.run_box.hide()
        self.lay.addWidget(self.run_box)

        self.result_box = QWidget()
        res_lay = _vbox(self.result_box)
        head = QHBoxLayout()
        self.result_title = wrap("", 11, True)
        self.status = Pill("")
        head.addWidget(self.result_title, 1)
        head.addWidget(self.status)
        res_lay.addLayout(head)
        self.say_lbl = wrap("", 10.5)
        self.tell_lbl = wrap("", 10.5, True)
        self.note_lbl = muted("")
        self.sources_lbl = muted("")
        self.sources_lbl.setOpenExternalLinks(True)
        for w in (self.say_lbl, self.tell_lbl, self.note_lbl, self.sources_lbl):
            res_lay.addWidget(w)
        self.result_box.hide()
        self.lay.addWidget(self.result_box)

        self.run: g.GuidedRun | None = None
        self.waiting = True                    # a step waits for «جاهز، ابدأ» before its samples count
        self.results: dict[str, g.Verdict] = {}

    # ---- simulation -----------------------------------------------------------
    def set_demo(self, car) -> None:
        """The simulated parked car while the simulator is connected; None for a real car."""
        self.demo = car
        self.demo_box.setVisible(car is not None)
        self._demo_fault_changed()

    def _demo_fault_changed(self, _=None) -> None:
        if self.demo is not None:
            self.demo.fault = self.demo_fault.currentData()

    def _demo_step(self, key: str | None) -> None:
        if self.demo is not None:
            self.demo.set_step(key)

    # ---- running ------------------------------------------------------------
    def start(self, test: str) -> None:
        self.run = g.GuidedRun(test)
        self.waiting = True
        self.result_box.hide()
        self.pick_box.setEnabled(False)
        self.demo_box.setEnabled(False)
        self._demo_step("rest")                # the simulated car stands parked, engine off, until a step starts
        self.run_box.show()
        self._show_step(None)

    def begin_step(self) -> None:
        if self.run is not None and self.run.step is not None:
            self.waiting = False
            self._demo_step(self.run.step.key)    # in simulation the "owner" does the step at once
            self._show_step(None)

    def cancel(self, why: tuple[str, str] | None = None) -> None:
        if self.run is None:
            return
        self.run = None
        self.run_box.hide()
        self.pick_box.setEnabled(True)
        self.demo_box.setEnabled(True)
        self._demo_step(None)
        if why:
            self.result_title.setText(pick("الاختبار وقف", "The test stopped"))
            self._set_status("unclear")
            self.say_lbl.setText(_pair(why))
            for w in (self.tell_lbl, self.note_lbl, self.sources_lbl):
                w.setText("")
            self.result_box.show()

    def connection_lost(self) -> None:
        self.cancel(("الاتصال بالعربية اتقطع في نص الاختبار، فمفيش نتيجة. وصّل تاني وأعِد الاختبار.",
                     ("The connection to the car dropped during the test, so there is no result. Reconnect and "
                      "run it again.")))

    def feed(self, t_s: float, values: dict) -> None:
        """One live reading. Counts only while a step is running; the last step ends with the verdict."""
        if self.run is None:
            return
        if self.waiting:
            if self.run.watch(values):         # moving, or too hot: the test ends even before the step starts
                self._show_result(self.run.verdict)
                return
            self._show_values(values)
            return
        index = self.run.index
        self.run.feed(t_s, values)
        if self.run.verdict is not None:
            self._show_result(self.run.verdict)
            return
        if self.run.index != index:            # the next step waits for the owner again
            self.waiting = True
        self._show_step(t_s)
        self._show_values(values)

    # ---- showing ------------------------------------------------------------
    def _show_step(self, t_s: float | None) -> None:
        run = self.run
        if run is None or run.step is None:
            return
        n = len(g.steps(run.test))
        self.step_lbl.setText(_pair(run.step.say))
        if self.waiting:
            left = pick("لما تخلّص، دوس «جاهز، ابدأ».", "When you are ready, press \"Ready, start\".")
        else:
            secs = run.remaining_s(t_s) if t_s is not None else run.step.seconds
            left = pick(f"فاضل {secs} ثانية", f"{secs} s left")
        self.progress_lbl.setText(pick(f"{_pair(g.title(run.test))}: الخطوة {run.index + 1} من {n}. ",
                                       f"{_pair(g.title(run.test))}: step {run.index + 1} of {n}. ") + left)
        self.b_go.setEnabled(self.waiting)

    def _show_values(self, values: dict) -> None:
        if self.run is None or self.run.step is None:
            return
        parts = []
        for k in self.run.step.needs:
            v = values.get(k)
            parts.append(f"{signal_label(k)}: " + (pick("مفيش رد", "no reply") if v is None else f"{v:.1f}"))
        self.values_lbl.setText(" · ".join(parts))

    def _set_status(self, status: str) -> None:
        fg, bg = theme.LEVEL_COLORS[STATUS_LEVEL[status]]
        self.status.set(_pair(STATUS_WORDS[status]), fg, bg)

    def _show_result(self, v: g.Verdict) -> None:
        self.results[v.test] = v
        self.run = None
        self.run_box.hide()
        self.pick_box.setEnabled(True)
        self.demo_box.setEnabled(True)
        self._demo_step(None)
        self.result_title.setText(_pair(g.title(v.test)))
        self._set_status(v.status)
        self.say_lbl.setText(_pair(v.say))
        tell = _pair(v.tell_mechanic)
        self.tell_lbl.setText(pick("قول للميكانيكي: ", "Tell the mechanic: ") + tell if tell else "")
        self.note_lbl.setText(_pair(v.note) if v.status in ("ok", "attention", "problem") else "")
        links = " · ".join(f'<a href="{u}" style="color: {theme.LINK}">{i + 1}</a>' for i, u in enumerate(v.sources))
        self.sources_lbl.setText(pick("المراجع: ", "Sources: ") + links if links else "")
        self.result_box.show()


def verdict_lines(results: dict[str, g.Verdict]) -> list[str]:
    """The finished tests as evidence lines for the mechanic (English, like the rest of its evidence)."""
    return [g.evidence_line(v) for v in results.values()]
