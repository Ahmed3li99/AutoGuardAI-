"""Technical details for specialists: detector status, scores vs threshold, alert evidence (Arabic / English)."""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QPushButton, QSplitter, QTextEdit, QVBoxLayout, QWidget

from ai.approvals import decision_alerts, in_decision
from ai.explain import approval_word, check_note, check_status_word, finding_of, findings
from app import theme
from app.i18n import lang, pick, tr
from app.state import AppState
from app.widgets.common import fill_table, h1, muted, readonly_table, signal_label
from core.schema import TIME_COL

EVIDENCE_MARGIN_S = 90
# Words for the codes the detectors report (T17: Arabic and English, not internal ids). Unknown codes stay as is.
KIND_NAMES = {"heuristic_rule": ("قاعدة", "rule"), "data_consistency": ("فحص اتساق", "consistency check"),
              "ml_anomaly": ("موديل", "model")}


def _word(names: dict, code) -> str:
    return pick(*names[code]) if code in names else ("" if code is None else str(code))


def _severity(code: str) -> str:
    return tr(f"sev_{code}") if code in ("warning", "attention") else str(code)


class AIPage(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1(pick("تفاصيل فنية", "Technical details")))
        top.addStretch()
        self.b_run = QPushButton(tr("analyse"))
        self.b_run.setObjectName("primary")
        self.b_run.clicked.connect(state.run_analysis_async)
        top.addWidget(self.b_run)
        lay.addLayout(top)
        lay.addWidget(muted(pick(
            "الجدول فيه كل فحص اشتغل على الجلسة دي، وهل هو داخل في الحكم. درجات الموديلات بتوصف قراءات غير معتادة؛ "
            "تشخيص عطل ميكانيكي محتاج دليل مستقل.",
            "The table lists the checks run on this session and whether each one shapes the verdict. Model scores "
            "describe unusual readings; a mechanical diagnosis needs independent evidence.")))
        self.status_tbl = readonly_table()
        self.status_tbl.setMaximumHeight(150)
        lay.addWidget(self.status_tbl)

        split = QSplitter(Qt.Vertical)
        self.score_plot = pg.GraphicsLayoutWidget()
        split.addWidget(self.score_plot)
        bottom = QSplitter(Qt.Horizontal)
        abox = QGroupBox(pick("التنبيهات (اختار واحد عشان تشوف دليله)", "Alerts (select one to see its evidence)"))
        al = QVBoxLayout(abox)
        self.alert_tbl = readonly_table()
        self.alert_tbl.itemSelectionChanged.connect(self._show_evidence)
        al.addWidget(self.alert_tbl)
        bottom.addWidget(abox)
        ebox = QGroupBox(pick("الدليل حول التنبيه", "Evidence around the alert"))
        el = QVBoxLayout(ebox)
        self.ev_plot = pg.GraphicsLayoutWidget()
        self.ev_text = QTextEdit()
        self.ev_text.setReadOnly(True)
        self.ev_text.setMaximumHeight(110)
        self.ev_plot.setMinimumHeight(140)               # the evidence is the point of this box; the text scrolls
        self.ev_text.setPlaceholderText(pick("لسه مااخترتش تنبيه.", "No alert selected yet."))
        el.addWidget(self.ev_plot, 1)
        el.addWidget(self.ev_text)
        bottom.addWidget(ebox)
        bottom.setSizes([560, 540])                      # the alerts list wide enough for its columns
        split.addWidget(bottom)
        split.setSizes([260, 420])
        lay.addWidget(split, 1)
        self.busy = QLabel("")
        lay.addWidget(self.busy)

        state.analysis_changed.connect(self.refresh)
        state.session_changed.connect(self.refresh)
        state.busy_changed.connect(self._busy)
        self.refresh()

    def _busy(self, on: bool, msg: str) -> None:
        self.b_run.setEnabled(not on and self.state.session is not None)
        # The window's own status line says how an analysis ended; here only what is running, in words.
        self.busy.setText(tr(msg) if on and msg in ("loading", "analysing") else "")

    def refresh(self) -> None:
        res, s = self.state.result, self.state.session
        self.b_run.setEnabled(s is not None)
        self.score_plot.clear()
        self.ev_plot.clear()
        self.ev_text.clear()
        if res is None:
            note = tr("no_trip") if s is None else pick(f"لسه ماتحللتش — دوس «{tr('analyse')}».",
                                                         f"Not analysed yet — press “{tr('analyse')}”.")
            fill_table(self.status_tbl, pd.DataFrame({pick("ملاحظة", "Note"): [note]}))
            fill_table(self.alert_tbl, pd.DataFrame())
            self._alerts = []
            return
        rows = []
        for det, st in res.detector_status.items():
            approval = approval_word(st.get("approval"), lang())
            rows.append({pick("الفحص", "Check"): det, pick("الحالة", "Status"): check_status_word(st.get("status"), lang()),
                         pick("النوع", "Kind"): _word(KIND_NAMES, st.get("kind", "")),
                         pick("في الحكم", "In verdict"): pick("أيوه", "yes") if in_decision(det, st)
                         else pick(f"لأ ({approval})", f"no ({approval})"),
                         pick("الإصدار", "Version"): st.get("version", ""),
                         pick("الجهاز", "Device"): st.get("device", ""),
                         pick("المعايرة", "Calibration"): st.get("calibration", ""),
                         pick("الوقت [ث]", "Run time [s]"):
                             round(res.timing_s[det], 3) if det in res.timing_s else None,
                         pick("السبب / ملاحظة", "Reason / note"): check_note(st, lang())})
        fill_table(self.status_tbl, pd.DataFrame(rows))

        first = None
        for k, (det, sc) in enumerate(res.scores.items()):
            p = self.score_plot.addPlot(row=k, col=0)
            p.setLabel("left", det)
            p.getAxis("left").enableAutoSIPrefix(False)   # show raw score values, not x0.001
            p.showGrid(x=True, y=True, alpha=0.15)
            y = np.array([np.nan if v is None else v for v in sc.scores], dtype=float)
            p.plot(np.asarray(sc.t_s, float), y, pen=pg.mkPen(theme.PLOT_COLORS[k + 1], width=1), connect="finite")
            if sc.threshold:                              # each limit named on its line, not only coloured
                for level, color, at in (("attention", theme.ATTENTION, 0.08), ("warning", theme.WARNING, 0.22)):
                    line = p.addLine(y=sc.threshold[level], pen=pg.mkPen(color, style=Qt.DashLine))
                    # apart along the line, so two close limits do not print over each other
                    pg.InfLineLabel(line, text=_severity(level), position=at, anchor=(0.5, 1), color=color)
            if first is None:
                first = p
            else:
                p.setXLink(first)
        if first is None:
            self.score_plot.addLabel(pick("مفيش درجات موديلات (الموديلات مش متاحة — شوف الجدول). القواعد اشتغلت.",
                                          "No model scores (models unavailable — see the table). The rules still ran."))

        self._alerts = res.alerts
        if not res.alerts:                               # say it, instead of an empty box
            fill_table(self.alert_tbl, pd.DataFrame({pick("ملاحظة", "Note"): [pick(
                "مفيش تنبيهات في التحليل ده.", "No alerts in this analysis.")]}))
            return
        kept = {id(a) for a in decision_alerts(res)}
        fill_table(self.alert_tbl, pd.DataFrame([{
            pick("الشدة", "Severity"): _severity(a.severity), pick("الفحص", "Check"): a.detector,
            pick("البداية [ث]", "Start [s]"): a.t_start_s, pick("النهاية [ث]", "End [s]"): a.t_end_s,
            pick("في الحكم", "In verdict"):
                pick("أيوه", "yes") if id(a) in kept else pick("لأ (بحثي)", "no (research)"),
            pick("الإشارات", "Signals"): pick("، ", ", ").join(signal_label(x) for x in a.signals), pick("الذروة", "Peak"): a.peak_score,
            pick("الحد", "Threshold"): a.threshold, pick("المصدر", "Origin"): a.origin} for a in res.alerts]),
            float_fmt="{:.4g}")
        for i, a in enumerate(res.alerts):
            item = self.alert_tbl.item(i, 0)             # the severity column, first so it is never cut
            if item:
                item.setForeground(pg.mkColor(theme.SEVERITY_COLORS[a.severity]))

    def _show_evidence(self) -> None:
        rows = self.alert_tbl.selectionModel().selectedRows()
        s = self.state.session
        if not rows or s is None or not getattr(self, "_alerts", None):
            return
        a = self._alerts[rows[0].row()]
        df = s.data
        lo, hi = a.t_start_s - EVIDENCE_MARGIN_S, a.t_end_s + EVIDENCE_MARGIN_S
        w = df[(df[TIME_COL] >= lo) & (df[TIME_COL] <= hi)]
        self.ev_plot.clear()
        first = None
        for k, sig in enumerate([x for x in a.signals if x in w][:3]):
            p = self.ev_plot.addPlot(row=k, col=0)
            p.setLabel("left", signal_label(sig))
            p.plot(w[TIME_COL].to_numpy(float), w[sig].to_numpy(float),
                   pen=pg.mkPen(theme.PLOT_COLORS[k], width=1.3), connect="finite")
            reg = pg.LinearRegionItem((a.t_start_s, a.t_end_s + 1), movable=False,
                                      brush=pg.mkBrush(theme.SEVERITY_COLORS[a.severity] + "40"))
            p.addItem(reg)
            if first is None:
                first = p
            else:
                p.setXLink(first)
        vals = pick("، ", ", ").join(f"{signal_label(k)}: {v:g}" if isinstance(v, (int, float)) else
                                     f"{signal_label(k)}: {v}" for k, v in a.values.items())
        model, origin = pick("الموديل", "model"), pick("المصدر", "origin")
        peak = pick("القيم عند الذروة", "Values at peak")
        # The check writes its own text in English. In Arabic the finding it belongs to says the same in
        # Arabic, and the check's text stays below it, marked, for the specialist.
        explanation = html.escape(a.explanation)
        found = finding_of(a, findings(self.state.result, s)) if lang() == "ar" else None
        if found is not None:
            words = found.text("ar")
            arabic = " ".join(html.escape(words[k]) for k in ("what", "meaning") if words.get(k))
            explanation = (f"الملاحظة اللي التنبيه ده جزء منها: {arabic}<br><span style='color:{theme.MUTED}'>"
                           f"نص الفحص زي ما هو (بالإنجليزي): <span dir='ltr'>{explanation}</span></span>")
        elif lang() == "ar":          # not part of a finding (e.g. a research model): only the check's own text
            explanation = (f"<span style='color:{theme.MUTED}'>نص الفحص زي ما هو (بالإنجليزي): </span>"
                           f"<span dir='ltr'>{explanation}</span>")
        self.ev_text.setHtml(f"<b>{_severity(a.severity)}</b> · {a.detector} ({_word(KIND_NAMES, a.detector_kind)}) · {model} "
                             f"{a.model_version} · {origin}: {a.origin}<br>{explanation}<br>"
                             f"<span style='color:{theme.MUTED}'>{peak}: {vals}</span>")
        if self.state.engine:
            self.state.seek(max(0.0, a.t_start_s - self.state.engine.start_s))
