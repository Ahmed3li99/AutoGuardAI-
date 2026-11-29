"""Results: verdict, trip summary and plain-language findings."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ai.case_result import axis_lines, build_case_result, conflict_lines
from ai.explain import (
    Finding,
    counters_summary,
    coverage,
    coverage_summary,
    diagnostic_summary,
    display_name,
    mmss,
    trip_summary,
)
from app import icons, theme
from app.i18n import lang, pick, tr
from app.state import AppState
from app.widgets.common import Card, Pill, button, h2, hline, muted, wrap

LEVEL_ICON = {"ok": "check", "attention": "info", "warning": "alert", "none": "info"}
COVERED_BY_AXES = {"checks", "valid_data", "duration"}   # stated by the four result lines (check 9)


def _disclosure(shown: bool) -> str:
    """Words, not arrow glyphs (the UI font has none): what pressing the link will do."""
    return pick(" — اخفي", " — hide") if shown else pick(" — اعرض", " — show")


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def titled(text: str) -> QHBoxLayout:
    """Section heading. Text only: the former icon tiles were decoration (T17, check 9)."""
    row = QHBoxLayout()
    row.addWidget(h2(text), 1)
    return row


class FindingCard(Card):
    def __init__(self, f: Finding, on_show):
        super().__init__()
        t = f.text(lang())
        color = theme.SEVERITY_COLORS[f.severity]
        side = "left" if lang() == "en" else "right"
        self.setStyleSheet(f"QFrame#card {{ border-{side}: 5px solid {color}; }}")
        head = QHBoxLayout()
        head.addWidget(wrap(t["title"], 13, True), 1)
        sev_bg = theme.WARNING_SOFT if f.severity == "warning" else theme.ATTENTION_SOFT
        head.addWidget(Pill(tr("sev_" + f.severity), color, sev_bg))
        conf_col = {"high": theme.OK, "medium": theme.PRIMARY, "low": theme.MUTED}[f.confidence]
        head.addWidget(Pill(tr("conf_" + f.confidence), conf_col, theme.NEUTRAL_SOFT))
        head.addWidget(Pill(f"{mmss(f.t_start_s)}–{mmss(f.t_end_s)}", theme.MUTED, theme.NEUTRAL_SOFT))
        self.lay.addLayout(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        r = 0
        for key in ("what", "normal", "meaning", "action", "evidence"):
            if not t.get(key):
                continue
            lab = QLabel(tr(key))                     # the label names the row; no decorative icon
            lab.setStyleSheet(f"color:{theme.MUTED}; font-weight:600; background:transparent")
            lab.setMinimumWidth(120)
            grid.addWidget(lab, r, 0, Qt.AlignTop)
            grid.addWidget(wrap(t[key], 10.5, key == "action"), r, 1)
            r += 1
        grid.setColumnStretch(1, 1)
        self.lay.addLayout(grid)
        b = button(tr("show_chart"), "link", lambda: on_show(f))
        b.setIcon(icons.icon("trip", theme.PRIMARY, size=16))
        self.lay.addWidget(b, 0, Qt.AlignLeft if lang() == "en" else Qt.AlignRight)


class ResultsPage(QWidget):
    def __init__(self, state: AppState, open_tech):
        super().__init__()
        self.state = state
        self.open_tech = open_tech
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll)
        self._show_low = False
        self._show_methods = False
        self._focus_after: str | None = None
        self._toggles: dict = {}
        state.analysis_changed.connect(self.rebuild)
        state.session_changed.connect(self.rebuild)
        state.busy_changed.connect(self._busy)
        self._busy_msg = ""
        self.rebuild()

    def _busy(self, on: bool, msg: str) -> None:
        """Only loading and analysing concern this screen; messages from other screens leave it as it is."""
        shown = msg if on and msg in ("loading", "analysing") else ""
        if shown == self._busy_msg:
            return
        self._busy_msg = shown
        self.rebuild()

    def rebuild(self) -> None:
        """Rebuild the content and keep the reader's place: the scroll position and, after a toggle, the focus."""
        bar = self.scroll.verticalScrollBar()
        kept = bar.value()
        self._build()
        # tied to the page: if it is deleted before the next event loop, the call is dropped (REV-023)
        QTimer.singleShot(0, self, lambda: bar.setValue(min(kept, bar.maximum())))
        focus = self._toggles.get(self._focus_after)
        self._focus_after = None
        if focus is not None:
            focus.setFocus(Qt.TabFocusReason)

    def _build(self) -> None:
        self._toggles: dict = {}
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 24, 36, 28)
        lay.setSpacing(16)
        s, res = self.state.session, self.state.result

        if self._busy_msg:
            c = Card()
            c.lay.addWidget(wrap(tr(self._busy_msg) if self._busy_msg in ("loading", "analysing")
                                 else self._busy_msg, 15, True))
            c.lay.addWidget(muted(pick("أول تحليل ممكن ياخد شوية عشان الموديلات بتتحمّل.",
                                       "The first analysis can take a moment while models load.")))
            lay.addWidget(c)
        if s is None:
            if not self._busy_msg:
                c = Card()
                c.lay.addWidget(wrap(tr("no_trip"), 15, True))
                c.lay.addWidget(muted(pick("افتح رحلة من الرئيسية لعرض النتائج.",
                                           "Open a trip from Home to see its results.")))
                c.lay.addWidget(button(tr("nav_home"), "primary", lambda: self.window().navigate("home")),
                                0, Qt.AlignLeft if lang() == "en" else Qt.AlignRight)
                lay.addWidget(c)
            lay.addStretch()
            self.scroll.setWidget(body)
            return

        # ---- verdict banner: the one case result (T13) -------------------
        case = build_case_result(self.state.findings, res, s, self.state.quality)
        v = {**case.headline, "level": case.level}
        fg, bg = theme.LEVEL_COLORS[v["level"]]
        banner = Card()
        banner.setStyleSheet(f"QFrame#card {{ background:{bg}; border:1px solid {rgba(fg, 0.35)}; }}")
        row = QHBoxLayout()
        row.setSpacing(18)
        row.addWidget(icons.tile(LEVEL_ICON[v["level"]], fg, theme.CARD, 64, 16), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.addWidget(wrap(pick(v["ar"], v["en"]), 19, True, fg))
        col.addWidget(wrap(pick(v["ar_sub"], v["en_sub"]), 11, False, theme.TEXT))
        origin_txt = tr("origin_" + s.meta.origin.value)
        col.addWidget(wrap(f"{origin_txt} · {display_name(s.meta.source_name, lang())}", 9.5, False, theme.MUTED))
        row.addLayout(col, 1)
        btns = QVBoxLayout()
        if res is None:
            btns.addWidget(button(tr("analyse"), "primary", self.state.run_analysis_async))
        else:
            btns.addWidget(button(tr("reanalyse"), "", self.state.run_analysis_async))
        row.addLayout(btns)
        banner.lay.addLayout(row)
        tools = QHBoxLayout()
        tools.addWidget(button(tr("tech_details"), "link", self.open_tech))
        tools.addStretch()
        banner.lay.addLayout(tools)
        lay.addWidget(banner)

        evidence = Card()
        evidence.lay.addLayout(titled(pick("أدلة فحص الأكواد", "Diagnostic code evidence")))
        evidence_text = wrap(diagnostic_summary(s, lang()), 10.5)
        evidence_text.setTextFormat(Qt.PlainText)
        evidence.lay.addWidget(evidence_text)
        if s.meta.vehicle_counters:                       # T8b: only sessions read over a live connection
            evidence.lay.addLayout(titled(pick("عدادات العربية", "Vehicle counters")))
            counters_text = wrap(counters_summary(s, lang()), 10.5)
            counters_text.setTextFormat(Qt.PlainText)
            evidence.lay.addWidget(counters_text)
        lay.addWidget(evidence)

        # ---- how reliable is this result: the four lines of the case result (T13), each fact once ----
        cov = Card()
        cov.lay.addLayout(titled(pick("النتيجة دي موثوقة لأي درجة؟", "How reliable is this result?")))
        axes = QGridLayout()
        axes.setHorizontalSpacing(14)
        for i, (label, value) in enumerate(axis_lines(case, lang())):
            lab = QLabel(label)
            lab.setStyleSheet(f"color:{theme.MUTED}; font-weight:600; background:transparent")
            axes.addWidget(lab, i, 0, Qt.AlignTop)
            val = wrap(value, 10.5)
            val.setTextFormat(Qt.PlainText)
            axes.addWidget(val, i, 1)
        axes.setColumnStretch(1, 1)
        cov.lay.addLayout(axes)
        conflicts = conflict_lines(case, lang())
        if conflicts:                              # kept with their impact, never averaged away
            cov.lay.addWidget(hline())
            cov.lay.addWidget(wrap(pick("تعارض في الأدلة", "Conflicting evidence"), 11, True, theme.ATTENTION))
            for line in conflicts:
                conflict = wrap(line, 10.5)
                conflict.setTextFormat(Qt.PlainText)
                cov.lay.addWidget(conflict)
        cov.lay.addWidget(hline())
        cg = QGridLayout()                         # supporting details the four lines do not already state
        cg.setHorizontalSpacing(14)
        rows = [c for c in coverage(res, s, self.state.quality) if c["key"] not in COVERED_BY_AXES]
        for i, c in enumerate(rows):
            mark = {True: ("check", theme.OK), False: ("alert", theme.ATTENTION), None: ("info", theme.MUTED)}[c["ok"]]
            m = QLabel()
            m.setObjectName("markIcon")            # a state mark next to its text, not decoration
            m.setPixmap(icons.pixmap(mark[0], mark[1], 18, 2.0))
            m.setStyleSheet("background:transparent")
            cg.addWidget(m, i, 0, Qt.AlignTop)
            lab = QLabel(pick(c["ar"], c["en"]))
            lab.setStyleSheet(f"color:{theme.MUTED}; font-weight:600; background:transparent")
            cg.addWidget(lab, i, 1, Qt.AlignTop)
            val = wrap(pick(c["value_ar"], c["value_en"]), 10.5)
            # a number-only value ("8 of 8") must still start next to its label in Arabic
            val.setAlignment(Qt.AlignLeading | Qt.AlignVCenter)   # logical start: Qt mirrors it in Arabic
            cg.addWidget(val, i, 2)
        cg.setColumnStretch(2, 1)
        cov.lay.addLayout(cg)
        cov.lay.addWidget(muted(pick("تغطية القراءات", "Reading coverage")))     # T8
        reading_cov = wrap(coverage_summary(s, lang()), 10.5)
        reading_cov.setTextFormat(Qt.PlainText)
        cov.lay.addWidget(reading_cov)
        cov.lay.addWidget(wrap(pick("إصدار النتيجة: ", "Result version: ") + case.version, 9, False, theme.MUTED))
        lay.addWidget(cov)

        # ---- trip summary ------------------------------------------------
        summ = Card()
        summ.lay.addLayout(titled(tr("trip_summary")))
        g = QGridLayout()
        for i, (ar, en, val) in enumerate(trip_summary(s, lang())):
            box = QVBoxLayout()
            box.addWidget(muted(pick(ar, en)))
            box.addWidget(wrap(val, 15, True))
            g.addLayout(box, i // 4, i % 4)
        summ.lay.addLayout(g)
        lay.addWidget(summ)

        # ---- findings -------------------------------------------------------
        if res is not None:
            main = [f for f in self.state.findings if f.confidence != "low" and f.category == "car"]
            data = [f for f in self.state.findings if f.confidence != "low" and f.category == "data"]
            low = [f for f in self.state.findings if f.confidence == "low"]
            lay.addLayout(titled(tr("findings")))
            if not main:
                c = Card()
                c.lay.addWidget(wrap((tr("no_findings") if not data else pick(
                    "مفيش ملاحظات على العربية نفسها.", "No findings about the car itself.")), 12))
                lay.addWidget(c)
            for f in main:
                lay.addWidget(FindingCard(f, self._show))
            if data:
                lay.addLayout(titled(pick("ملاحظات على القراءات", "Reading quality")))
                lay.addWidget(muted(pick(
                    "هنا الأوقات اللي الحساسات قالت فيها حاجات متناقضة أو مستحيلة فيزيائياً. البرنامج بيراجع الداتا "
                    "نفسها قبل ما يحكم على العربية.",
                    "Times when sensors disagreed or reported physically impossible values. The app checks the data "
                    "itself before judging the car.")))
                for f in data:
                    lay.addWidget(FindingCard(f, self._show))
            if low:
                tog = button(tr("less_important", n=len(low)) + _disclosure(self._show_low), "link",
                             self._toggle_low)
                self._toggles["low"] = tog
                lay.addWidget(tog, 0, Qt.AlignLeft if lang() == "en" else Qt.AlignRight)
                if self._show_low:
                    for f in low:
                        lay.addWidget(FindingCard(f, self._show))

        # ---- how it works + disclaimer --------------------------------------
        how = Card()
        self._toggles["methods"] = button(tr("how_it_works") + _disclosure(self._show_methods),
                                          "link", self._toggle_methods)
        how.lay.addWidget(self._toggles["methods"], 0, Qt.AlignLeft if lang() == "en" else Qt.AlignRight)
        if self._show_methods:
            for k in ("how_rules", "how_consistency"):
                how.lay.addWidget(wrap("• " + tr(k), 10.5))
            how.lay.addWidget(wrap(tr("how_models_research"), 10.5, False, theme.MUTED))
            how.lay.addWidget(hline())
        how.lay.addWidget(wrap(tr("disclaimer"), 9.5, False, theme.MUTED))
        lay.addWidget(how)
        lay.addStretch()
        self.scroll.setWidget(body)

    def _toggle_methods(self) -> None:
        self._show_methods = not self._show_methods
        self._focus_after = "methods"
        self.rebuild()

    def _toggle_low(self) -> None:
        self._show_low = not self._show_low
        self._focus_after = "low"
        self.rebuild()

    def _show(self, f: Finding) -> None:
        self.state.focus_time.emit(f.t_start_s, f.t_end_s)
        self.window().navigate("trip")  # type: ignore[attr-defined]
