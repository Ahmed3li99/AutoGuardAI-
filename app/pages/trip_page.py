"""Trip: replay with big value cards and charts; findings shaded on the charts."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSlider,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ai.explain import display_name, mmss
from app import icons, theme
from app.i18n import lang, pick, tr
from app.state import AppState
from app.widgets.common import Card, Pill, ValueCard, button, h1, muted, signal_label
from core.playback.replay import ALLOWED_SPEEDS
from core.schema import CANONICAL_FIELDS, PRIMARY_SIGNALS, TIME_COL, TimeBasis

MAX_POINTS = 3600
CARD_SIGNALS = ["speed_kmh", "rpm", "coolant_temp_c", "control_module_voltage"]
DEFAULT_PLOTS = CARD_SIGNALS                    # the charted signals start as the four cards (one list)


class TripPage(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.views = QStackedLayout(self)
        empty = QWidget()
        message = QVBoxLayout(empty)
        message.setContentsMargins(36, 28, 36, 28)
        message.addWidget(h1(pick("عرض القراءات", "Telemetry replay")))
        message.addWidget(muted(pick("افتح جلسة من الرئيسية لعرض القراءات على خط الزمن.",
                                     "Open a session from Home to replay its readings.")))
        actions = QHBoxLayout()
        actions.addWidget(button(tr("nav_home"), "primary", lambda: self.window().navigate("home")))
        actions.addStretch()
        message.addLayout(actions)
        message.addStretch()
        self.views.addWidget(empty)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        replay = QWidget()
        scroll.setWidget(replay)
        self.views.addWidget(scroll)
        lay = QVBoxLayout(replay)
        lay.setContentsMargins(28, 18, 28, 18)
        lay.setSpacing(12)

        top = QHBoxLayout()
        self.title = QLabel(tr("no_trip"))
        self.title.setObjectName("h2")
        self.title.setWordWrap(True)
        top.addWidget(self.title, 1)
        self.origin = Pill("")
        top.addWidget(self.origin)
        lay.addLayout(top)

        self.card_grid = QGridLayout()
        self.card_grid.setSpacing(12)
        self.cards = {s: ValueCard(s) for s in CARD_SIGNALS}
        lay.addLayout(self.card_grid)

        ctl = Card(margins=12)
        row = QHBoxLayout()
        self.b_play = button(tr("play"), "primary", self._play)
        self.b_pause = button(tr("pause"), "", state.pause)
        self.b_stop = button(tr("stop"), "", state.stop_replay)
        self.b_play.setIcon(icons.icon("play", theme.ON_PRIMARY, size=16))
        self.b_pause.setIcon(icons.icon("pause", theme.TEXT, size=16))
        self.b_stop.setIcon(icons.icon("stop", theme.TEXT, size=16))
        self.speed = QComboBox()
        for s in ALLOWED_SPEEDS:
            self.speed.addItem(f"{s:g}×", s)
        self.speed.setCurrentIndex(ALLOWED_SPEEDS.index(state.replay_speed))   # kept across rebuilds (REV-021)
        self.speed.currentIndexChanged.connect(lambda _: state.set_speed(self.speed.currentData()))
        for w in (self.b_play, self.b_pause, self.b_stop, QLabel(tr("speed")), self.speed):
            row.addWidget(w)
        row.addStretch()
        ctl.lay.addLayout(row)
        row = QHBoxLayout()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setLayoutDirection(Qt.LeftToRight)   # time runs left to right, like the charts (T17)
        self.slider.valueChanged.connect(self._seek)     # mouse and keyboard; ticks set it with signals blocked
        row.addWidget(self.slider, 1)
        self.time_lbl = QLabel("\u200e00:00 / 00:00")
        self.time_lbl.setStyleSheet("font-size:12pt; font-weight:600; background:transparent")
        row.addWidget(self.time_lbl)
        ctl.lay.addLayout(row)
        self.note = muted(tr("replay_note"))
        ctl.lay.addWidget(self.note)
        lay.addWidget(ctl)

        chart = Card(margins=10)
        chart.lay.addWidget(muted(tr("signals_to_show")))
        self.signal_grid = QGridLayout()
        self.checks: dict[str, QCheckBox] = {}
        for s in PRIMARY_SIGNALS:
            cb = QCheckBox(signal_label(s))
            cb.setChecked(s in self._chosen())
            cb.toggled.connect(lambda _=False: self._choice_changed())
            self.checks[s] = cb
        chart.lay.addLayout(self.signal_grid)
        self.chart_note = muted("")                      # why the chart is empty, when it is (T17, check 7)
        self.chart_note.hide()
        chart.lay.addWidget(self.chart_note)
        self.glw = pg.GraphicsLayoutWidget()
        self.glw.setMinimumHeight(320)
        self.glw.setBackground(theme.CARD)
        chart.lay.addWidget(self.glw, 1)
        lay.addWidget(chart, 1)
        self._grid_columns = 0
        self._fit_grids()

        self.curves: dict[str, pg.PlotDataItem] = {}
        self.plots: list[pg.PlotItem] = []
        self.region_labels: list[str] = []
        self._focus: tuple[float, float] | None = None
        state.session_changed.connect(self._on_session)
        state.analysis_changed.connect(self._rebuild_plots)
        state.replay_tick.connect(self._on_tick)
        state.replay_state_changed.connect(self._on_state)
        state.focus_time.connect(self._on_focus)
        self._on_session()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_grids()

    def _fit_grids(self) -> None:
        card_width = sum(max(card.minimumWidth(), card.minimumSizeHint().width()) for card in self.cards.values())
        signals = list(self.checks.values())
        signal_width = max(sum(cb.sizeHint().width() for cb in signals[i:i + 4])
                           for i in range(0, len(signals), 4))
        columns = 4 if self.width() >= max(card_width, signal_width) + 104 else 2
        if columns == self._grid_columns:
            return
        self._grid_columns = columns
        for grid, items in ((self.card_grid, self.cards.values()), (self.signal_grid, signals)):
            for i, widget in enumerate(items):
                grid.removeWidget(widget)
                grid.addWidget(widget, i // columns, i % columns)

    # ---- session ----------------------------------------------------------
    def _on_session(self) -> None:
        s = self.state.session
        self._focus = None
        self.views.setCurrentIndex(int(s is not None))
        if s is None:
            self.title.setText(tr("no_trip"))
            self.origin.set("", theme.MUTED, "transparent")
            self._rebuild_plots()
            return
        self.title.setText(display_name(s.meta.source_name, lang()))
        o = s.meta.origin.value
        soft = {"recorded": theme.PRIMARY_SOFT, "synthetic": theme.SYNTHETIC_SOFT, "live_obd": theme.OK_SOFT}[o]
        self.origin.set(tr("origin_" + o), theme.ORIGIN_COLORS[o], soft)
        tb = {TimeBasis.RELATIVE_RECORDED: "time_basis_relative", TimeBasis.SYNTHETIC_CLOCK: "time_basis_synthetic",
              TimeBasis.ABSOLUTE: "time_basis_absolute"}[s.meta.time_basis]
        self.note.setText(tr("replay_note") + "  ·  " + pick("محور الوقت: ", "Time axis: ") + tr(tb))
        chosen = self._chosen()
        for sig, cb in self.checks.items():          # the state's choice, limited to what this trip has
            cb.blockSignals(True)
            cb.setEnabled(sig in s.signals)
            cb.setChecked(sig in s.signals and sig in chosen)
            cb.blockSignals(False)
        self.state.set_speed(self.speed.currentData())
        self._rebuild_plots()

    def _chosen(self) -> list[str]:
        return self.state.plot_signals if self.state.plot_signals is not None else DEFAULT_PLOTS

    def _choice_changed(self) -> None:
        self.state.plot_signals = [sig for sig, cb in self.checks.items() if cb.isChecked()]
        self._rebuild_plots()

    def _selected(self) -> list[str]:
        s = self.state.session
        return [sig for sig, cb in self.checks.items() if cb.isChecked() and s and sig in s.signals][:5]

    def _rebuild_plots(self) -> None:
        self.glw.clear()
        self.curves.clear()
        self.plots = []
        self.region_labels = []
        s = self.state.session
        if s is None:
            self.chart_note.hide()
            return
        if not self._selected():
            charted = any(sig in s.signals for sig in self.checks)
            self.chart_note.setText(pick("اختار إشارة واحدة على الأقل عشان تظهر على الرسم.",
                                         "Select at least one signal to chart.") if charted else
                                    pick("الرحلة دي مفيهاش أي إشارة من اللي بتترسم.",
                                         "This trip has no signal that can be charted."))
        self.chart_note.setVisible(not self._selected())
        first = None
        for k, sig in enumerate(self._selected()):
            p = self.glw.addPlot(row=k, col=0)
            p.setLabel("left", f"{signal_label(sig)} [{CANONICAL_FIELDS[sig].unit}]")
            p.getAxis("left").enableAutoSIPrefix(False)
            p.showGrid(x=True, y=True, alpha=0.12)
            p.setMenuEnabled(False)
            p.getAxis("bottom").setStyle(showValues=k == len(self._selected()) - 1)
            if first is None:
                first = p
            else:
                p.setXLink(first)
            col = theme.PLOT_COLORS[k % len(theme.PLOT_COLORS)]
            self.curves[sig] = p.plot(pen=pg.mkPen(col, width=1.8))
            for f in self.state.findings:
                if f.confidence == "low":
                    continue
                reg = pg.LinearRegionItem((f.t_start_s, f.t_end_s + 1), movable=False,
                                          brush=pg.mkBrush(theme.SEVERITY_COLORS[f.severity] + "33"),
                                          pen=pg.mkPen(None))
                reg.setZValue(-10)
                p.addItem(reg, ignoreBounds=True)        # the data, not the shading, sets the zoom
                if k == 0:                               # the window is named, not only coloured (check 4)
                    text = tr("sev_" + f.severity)
                    pg.InfLineLabel(reg.lines[0], text=text, position=0.92, movable=False,
                                    color=theme.SEVERITY_COLORS[f.severity])
                    self.region_labels.append(text)
            self.plots.append(p)
        if self.plots:
            self.plots[-1].setLabel("bottom", pick("الوقت (ثانية)", "time (s)"))
        self._on_tick()
        if self._focus and first is not None:
            first.setXRange(*self._focus, padding=0)

    # ---- replay -------------------------------------------------------------
    def _release_focus(self) -> None:
        """Leave a 'show on chart' window: the charts follow the playhead again."""
        self._focus = None
        for p in self.plots:
            p.enableAutoRange()

    def _play(self) -> None:
        self._release_focus()
        self.state.play()

    def _seek(self, v: int) -> None:
        e = self.state.engine
        if e:
            self._release_focus()
            self.state.seek(e.duration_s * v / 1000.0)

    def _on_state(self, st: str) -> None:
        self.b_play.setText(tr("resume") if st == "paused" else tr("play"))
        if st in ("playing", "stopped") and self._focus is not None:
            self._release_focus()

    def _on_focus(self, t0: float, t1: float) -> None:
        e = self.state.engine
        if e is None:
            return
        self.state.pause()
        lo, hi = max(e.start_s, t0 - 120), t1 + 120
        self.state.seek(min(hi, e.start_s + e.duration_s) - e.start_s)
        self._focus = (lo, hi)
        self._rebuild_plots()

    def _on_tick(self) -> None:
        e, s = self.state.engine, self.state.session
        if e is None or s is None:
            for c in self.cards.values():
                c.update_value(None, available=False)
            self.time_lbl.setText("\u200e00:00 / 00:00")
            return
        hist = e.history(MAX_POINTS)
        t = hist[TIME_COL].to_numpy(dtype=float)
        for sig, curve in self.curves.items():
            curve.setData(t, hist[sig].to_numpy(dtype=float) if sig in hist else np.array([]), connect="finite")
        row = e.current_row()
        active = {f.signal: f.severity for f in self.state.findings
                  if f.confidence != "low" and row is not None and f.t_start_s <= row[TIME_COL] <= f.t_end_s + 1}
        for sig, card in self.cards.items():
            avail = sig in s.signals
            val = None if row is None or not avail else float(row[sig])
            sev = active.get(sig)
            card.update_value(val, avail, theme.SEVERITY_COLORS.get(sev), tr("sev_" + sev) if sev else "")
        self.slider.blockSignals(True)
        self.slider.setValue(int(1000 * e.elapsed_s / e.duration_s) if e.duration_s else 0)
        self.slider.blockSignals(False)
        self.time_lbl.setText(f"\u200e{mmss(e.elapsed_s)} / {mmss(e.duration_s)}")
