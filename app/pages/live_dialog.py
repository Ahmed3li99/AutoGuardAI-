"""Live OBD-II connection (auto-detect adapter, identify car, live values, record & analyse)."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, QRunnable, Signal
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ai.explain import counter_lines
from app import theme
from app.i18n import lang, pick, tr
from app.state import AppState
from app.widgets.common import Card, Pill, ValueCard, button, h2, muted, signal_label, wrap
from core.data_sources.base import DataSourceError, Reading
from core.data_sources.obd_optional import OBDDataSource, load_obd_module
from core.validation.quality import build_quality_report

MIN_SAMPLES = 5        # fewer readings than this are kept for their code scan only, never analysed (REV-028)
LIVE_CARDS = ["speed_kmh", "rpm", "coolant_temp_c", "control_module_voltage", "engine_load_pct", "throttle_pct"]


class _Signals(QObject):
    connected = Signal(dict)
    reading = Signal(object)
    failed = Signal(str)
    stopped = Signal()


class _LiveWorker(QRunnable):
    """Connects (can take several seconds while python-OBD scans ports) and then
    polls about once per second until stopped. Runs off the GUI thread."""

    def __init__(self, source: OBDDataSource, period_s: float = 1.0):
        super().__init__()
        self.source, self.period = source, period_s
        self.sig = _Signals()
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        try:
            self.source.open()
            info = self.source.identify()
            info["signals"] = self.source.supported_signals()
            self.source.read_dtcs()
            info["diagnostic_scan"] = self.source.diagnostic_scan
            info["vehicle_counters"] = self.source.read_counters()          # T8b, once per connection
            self.sig.connected.emit(info)
            while not self._stop.is_set():
                t0 = time.monotonic()
                self.sig.reading.emit(self.source.poll_once())
                self._stop.wait(max(0.0, self.period - (time.monotonic() - t0)))
        except DataSourceError as e:
            self.sig.failed.emit(str(e))
        except Exception as e:  # serial/driver errors are platform specific
            self.sig.failed.emit(f"{type(e).__name__}: {e}")
        finally:
            self.source.close()
            self.sig.stopped.emit()


class _RecordedLive:
    """Wraps what was recorded so it can go through the normal load/analyse path."""

    def __init__(self, source: OBDDataSource):
        self.src = source
        self.quality = None

    def read_session(self):
        s = self.src.read_session()
        s.data = s.data.sort_values("t_s").reset_index(drop=True)
        if len(s.data) < MIN_SAMPLES:
            s.meta.notes.append(f"Recording too short for sensor analysis ({len(s.data)} readings): "
                                "only the diagnostic scan is kept.")
        self.quality = build_quality_report(s, len(s.data), {}, {}, 0, [])
        return s


class LiveDialog(QDialog):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.setWindowTitle(tr("live_title"))
        self.resize(980, 720)
        self.worker: _LiveWorker | None = None
        self.source: OBDDataSource | None = None
        self.recording = False
        self._save_after_stop = False
        self._supported: set[str] | None = None    # unknown until the car answers
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        intro = Card()
        intro.lay.addWidget(h2(tr("live_title")))
        intro.lay.addWidget(wrap(tr("live_steps"), 10.5))
        intro.lay.addWidget(wrap(tr("live_safety"), 10, True, theme.WARNING))
        intro.lay.addWidget(wrap(tr("live_untested"), 9.5, False, theme.MUTED))
        row = QHBoxLayout()
        self.b_connect = button(tr("connect"), "primary", lambda: self.start(simulated=False))
        self.b_sim = button(tr("simulate"), "", lambda: self.start(simulated=True))
        self.b_disc = button(tr("disconnect"), "", self.stop)
        self.b_disc.setEnabled(False)
        self.status = Pill(tr("not_connected"), theme.MUTED, theme.NEUTRAL_SOFT)
        for w in (self.b_connect, self.b_sim, self.b_disc):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(self.status)
        intro.lay.addLayout(row)
        lay.addWidget(intro)

        self.info = Card()
        self.info_lbl = wrap("", 10.5)
        self.info.lay.addWidget(self.info_lbl)
        self.error_lbl = wrap("", 10.5, True, theme.WARNING)   # beside the scan result, never over it
        self.error_lbl.hide()
        self.info.lay.addWidget(self.error_lbl)
        self.info.hide()
        lay.addWidget(self.info)

        # Hidden until the car answers: before that no reading is known to be supported or not (check 5).
        self.cards_box = QWidget()
        grid = QGridLayout(self.cards_box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        self.cards = {s: ValueCard(s) for s in LIVE_CARDS}
        for i, s in enumerate(LIVE_CARDS):
            grid.addWidget(self.cards[s], i // 3, i % 3)
        self.cards_box.hide()
        lay.addWidget(self.cards_box)
        lay.addStretch()

        rec = QHBoxLayout()
        self.b_rec = button(tr("record"), "primary", self.toggle_record)
        self.b_rec.hide()                    # no recording control before a car is connected (check 6)
        self.rec_lbl = muted("")
        self.b_close = button(tr("close"), "", self.close)
        rec.addWidget(self.b_rec)
        rec.addWidget(self.rec_lbl, 1)
        rec.addWidget(self.b_close)
        lay.addLayout(rec)

    # ---- connection -------------------------------------------------------
    def start(self, simulated: bool) -> None:
        if simulated:
            from core.data_sources.obd_simulator import simulated_obd_module
            mod = simulated_obd_module(speedup=1.0)
        else:
            mod = load_obd_module()
            if mod is None:
                self._fail(tr("obd_missing"))
                return
        self.source = OBDDataSource(None, enabled=True, obd_module=mod, simulated=simulated)
        self.worker = _LiveWorker(self.source)
        self.worker.sig.connected.connect(self._connected)
        self.worker.sig.reading.connect(self._reading)
        self.worker.sig.failed.connect(self._fail)
        self.worker.sig.stopped.connect(self._stopped)
        self.info.hide()
        self.info_lbl.clear()
        self.error_lbl.hide()
        self.status.set(tr("searching"), theme.ATTENTION, theme.ATTENTION_SOFT)
        self.b_connect.setEnabled(False)
        self.b_sim.setEnabled(False)
        self.b_disc.setEnabled(True)
        self.state.pool.start(self.worker)

    def stop(self) -> None:
        if self.worker:
            self.worker.stop()

    def _connected(self, info: dict) -> None:
        sim = self.source is not None and self.source.simulated
        self.status.set(tr("connected") + (pick(" (محاكاة)", " (simulated)") if sim else ""), theme.OK, theme.OK_SOFT)
        sigs = pick("، ", ", ").join(signal_label(s) for s in info["signals"])
        scan = info.get("diagnostic_scan") or {}
        if scan.get("status") == "ok":
            codes = ", ".join(scan["codes"])
            dtc_txt = codes or pick("لم يُبلغ الفحص عن أكواد مخزنة.", "The scan reported no stored codes.")
        else:
            dtc_txt = {
                "failed": pick("فشل الفحص", "Scan failed"),
                "unsupported": pick("الفحص غير مدعوم", "Scan unsupported"),
                "not_run": pick("لم يُجرَ الفحص لعدم وجود اتصال", "Scan not run: no connection"),
            }.get(scan.get("status"), pick("لم يُجرَ الفحص", "Scan not performed"))
        pending = scan.get("pending") or {}
        if pending.get("status") == "ok":
            pending_txt = ", ".join(pending.get("codes", [])) or pick("لا توجد", "None")
        else:
            pending_txt = pick("غير متاح", "Not available")
        mil_txt = {
            True: pick("مضاءة", "On"),
            False: pick("مطفأة", "Off"),
        }.get(scan.get("mil"), pick("غير معروفة", "Unknown"))
        lines = [pick("المنفذ: ", "Port: ") + str(info.get("port") or "-"),
                 pick("البروتوكول: ", "Protocol: ") + str(info.get("protocol") or "-"),
                 pick("رقم الشاسيه (VIN): ", "VIN: ") + (info.get("vin") or pick("العربية مابتبعتوش", "not reported by the car")),
                 tr("supported_signals") + " " + (sigs or "-"),
                 pick("أكواد الأعطال: ", "Stored trouble codes: ") + dtc_txt,
                 pick("أكواد معلّقة: ", "Pending codes: ") + pending_txt,
                 pick("لمبة الأعطال (MIL): ", "Malfunction indicator lamp (MIL): ") + mil_txt,
                 *counter_lines(info.get("vehicle_counters"), lang())]
        self.info_lbl.setText("\n".join(lines))
        self.error_lbl.hide()
        self.info.show()
        self._supported = set(info["signals"])
        for s, c in self.cards.items():
            c.update_value(None, s in self._supported)
        self.cards_box.show()
        self.b_rec.show()
        self.b_rec.setEnabled(True)

    def _reading(self, r: Reading) -> None:
        for s, c in self.cards.items():
            if s in r.values:
                c.update_value(r.values[s])
            elif self._supported and s in self._supported:   # no reply this second: not the old value
                c.update_value(None, True, theme.MUTED, pick("مفيش رد", "No reply"))
        if self.recording and self.source:
            self.rec_lbl.setText(tr("recording", n=len(self.source.recorded)))

    def _fail(self, msg: str) -> None:
        self.status.set(tr("error"), theme.WARNING, theme.WARNING_SOFT)
        self.error_lbl.setText(f"{tr('error')}: {msg}")
        self.error_lbl.show()
        self.info.show()
        self.b_connect.setEnabled(True)
        self.b_sim.setEnabled(True)

    def _stopped(self) -> None:
        if self.recording:
            self.recording = False
            self._save_after_stop = True  # Preserve partial recordings after a lost connection.
            self.b_rec.setText(tr("record"))
        self.b_connect.setEnabled(True)
        self.b_sim.setEnabled(True)
        self.b_disc.setEnabled(False)
        self.b_rec.hide()
        for s, c in self.cards.items():
            if self._supported and s in self._supported:      # the last value is no longer live
                c.update_value(None, True, theme.MUTED, pick("مش متصل", "Not connected"))
        if self.status.text().startswith(tr("connected")):
            self.status.set(tr("not_connected"), theme.MUTED, theme.NEUTRAL_SOFT)
        if self._save_after_stop and self.source is not None:
            self._save_after_stop = False
            short = len(self.source.recorded) < MIN_SAMPLES
            if short and not getattr(self.source, "diagnostic_scan", None):
                self.rec_lbl.setText(pick("التسجيل قصير جداً.", "Recording too short."))
                return
            # REV-028: a short recording still keeps the code scan that was completed at connection time;
            # its few readings are saved but not analysed.
            if short:
                self.state.load_source_async(_RecordedLive(self.source), then_analyse=False)
            else:
                self.state.load_source_async(_RecordedLive(self.source))
            self.accept()
            if self.parent() is not None:
                self.parent().navigate("results")

    # ---- recording ---------------------------------------------------------
    def toggle_record(self) -> None:
        if not self.source:
            return
        if not self.recording:
            self.source.recorded.clear()
            self.recording = True
            self.b_rec.setText(tr("stop_record"))
            self.rec_lbl.setText(tr("recording", n=0))
            return
        self.recording = False
        self.b_rec.setText(tr("record"))
        self._save_after_stop = True
        self.b_rec.setEnabled(False)
        self.stop()

    def closeEvent(self, e):  # noqa: N802
        if self.recording:
            self.toggle_record()
            e.ignore()
            return
        if self._save_after_stop:
            e.ignore()
            return
        self.stop()
        super().closeEvent(e)

    def reject(self):
        if self.recording:
            self.toggle_record()
            return
        if self._save_after_stop:
            return
        self.stop()
        super().reject()
