"""Live OBD-II connection (auto-detect adapter, identify car, live values, record & analyse)."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, QRunnable, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout,
                               QWidget)

from ai.explain import counter_lines
from app import theme
from app.i18n import lang, pick, tr
from app.state import AppState
from app.widgets.common import Card, Pill, ValueCard, button, fit_to_screen, h2, muted, signal_label, wrap
from core.data_sources.base import DataSourceError, Reading
from core.data_sources.obd_optional import OBDDataSource, load_obd_module
from core.data_sources.serial_connection import SerialConnectionError, serial_port_candidates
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
        self.source.request_stop()

    def run(self) -> None:
        try:
            self.source.open()
            if self._stop.is_set():
                return
            info = self.source.identify()
            if self._stop.is_set():
                return
            info["signals"] = self.source.supported_signals()
            self.source.read_dtcs()
            if self._stop.is_set():
                return
            info["diagnostic_scan"] = self.source.diagnostic_scan
            info["vehicle_counters"] = self.source.read_counters()          # T8b, once per connection
            if self._stop.is_set():
                return
            self.sig.connected.emit(info)
            while not self._stop.is_set():
                t0 = time.monotonic()
                self.sig.reading.emit(self.source.poll_once())
                self._stop.wait(max(0.0, self.period - (time.monotonic() - t0)))
        except DataSourceError as e:
            if not self._stop.is_set():
                self.sig.failed.emit(str(e))
        except Exception as e:  # serial/driver errors are platform specific
            if not self._stop.is_set():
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
        fit_to_screen(self, 980, 720)
        self.worker: _LiveWorker | None = None
        self.source: OBDDataSource | None = None
        self.recording = False
        self._save_after_stop = False
        self._supported: set[str] | None = None    # unknown until the car answers
        self._live_on = False                      # the car answered and the connection is still open
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(12)
        # The content scrolls; the record and close row below stays pinned, so on a small or scaled screen the
        # buttons that end a recording are always reachable.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        outer.addWidget(scroll, 1)

        intro = Card()
        intro.lay.addWidget(h2(tr("live_title")))
        intro.lay.addWidget(wrap(tr("live_steps"), 10.5))
        intro.lay.addWidget(wrap(tr("live_safety"), 10, True, theme.WARNING))
        intro.lay.addWidget(wrap(tr("live_untested"), 9.5, False, theme.MUTED))
        port_row = QHBoxLayout()
        port_label = muted(pick("منفذ المحوّل", "Adapter port"))
        self.ports = QComboBox()
        port_label.setBuddy(self.ports)
        self.ports.setAccessibleName(port_label.text())
        self.refresh_ports = button(pick("تحديث المنافذ", "Refresh ports"), "", self._refresh_ports)
        port_row.addWidget(port_label)
        port_row.addWidget(self.ports, 1)
        port_row.addWidget(self.refresh_ports)
        intro.lay.addLayout(port_row)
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
        # Guided tests with the car parked (owner, 5 Dec 2026): shown once the car answers.
        from app.pages.guided_panel import GuidedPanel
        self.guided = GuidedPanel()
        self.guided.hide()
        lay.addWidget(self.guided)
        lay.addStretch()

        rec = QHBoxLayout()
        self.b_rec = button(tr("record"), "primary", self.toggle_record)
        self.b_rec.hide()                    # no recording control before a car is connected (check 6)
        # The mechanic reads what this open connection has read so far, without stopping it (owner, 4 Dec 2026).
        self.b_mechanic = button(pick("اسأل الميكانيكي", "Ask the mechanic"), "", self.ask_mechanic)
        self.b_mechanic.hide()
        self.rec_lbl = muted("")
        self.b_close = button(tr("close"), "", self.close)
        rec.addWidget(self.b_rec)
        rec.addWidget(self.b_mechanic)
        rec.addWidget(self.rec_lbl, 1)
        rec.addWidget(self.b_close)
        outer.addLayout(rec)
        self._refresh_ports()

    def _refresh_ports(self) -> None:
        previous = self.ports.currentData()
        self.ports.clear()
        self.ports.addItem(pick("اكتشاف تلقائي", "Automatic detection"), None)
        try:
            candidates = serial_port_candidates()
        except SerialConnectionError as exc:
            self._fail(str(exc))
            return
        transport_names = {"usb": "USB", "bluetooth": pick("بلوتوث", "Bluetooth")}
        for candidate in candidates:
            label = f"{candidate.port} — {candidate.description}"
            if candidate.transport in transport_names:
                label += f" ({transport_names[candidate.transport]})"
            self.ports.addItem(label, candidate.port)
        self.ports.setCurrentIndex(max(0, self.ports.findData(previous)))

    # ---- connection -------------------------------------------------------
    def start(self, simulated: bool) -> None:
        if self.worker is not None:
            return
        if simulated:
            from core.data_sources.obd_simulator import ParkedCar, simulated_obd_module
            parked = ParkedCar()                   # stands in for a parked car during the guided tests
            mod = simulated_obd_module(speedup=1.0, parked=parked)
            self.guided.set_demo(parked)
        else:
            mod = load_obd_module()
            if mod is None:
                self._fail(tr("obd_missing"))
                return
            self.guided.set_demo(None)
        port = None if simulated else self.ports.currentData()
        self.source = OBDDataSource(port, enabled=True, obd_module=mod, simulated=simulated)
        self.worker = _LiveWorker(self.source)
        self.worker.sig.connected.connect(self._connected)
        self.worker.sig.reading.connect(self._reading)
        self.worker.sig.failed.connect(self._fail)
        self.worker.sig.stopped.connect(self._stopped)
        self.info.hide()
        self.info_lbl.clear()
        self.error_lbl.hide()
        self._supported = None
        self._live_on = False
        self.cards_box.hide()
        self.status.set(tr("searching"), theme.ATTENTION, theme.ATTENTION_SOFT)
        self.b_connect.setEnabled(False)
        self.b_sim.setEnabled(False)
        self.b_disc.setEnabled(True)
        self.ports.setEnabled(False)
        self.refresh_ports.setEnabled(False)
        self.state.pool.start(self.worker)

    def stop(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.b_disc.setEnabled(False)

    def _connected(self, info: dict) -> None:
        sim = self.source is not None and self.source.simulated
        self.status.set(tr("connected") + (pick(" (محاكاة)", " (simulated)") if sim else ""), theme.OK, theme.OK_SOFT)
        sigs = pick("، ", ", ").join(signal_label(s) for s in info["signals"])
        scan = info.get("diagnostic_scan") or {}

        def code_text(kind: str) -> str:
            result = scan if kind == "stored" else (scan.get(kind) or {})
            codes = ", ".join(result.get("codes", []))
            state = result.get("status")
            if state == "ok":
                if kind == "stored" and not codes:
                    return pick("لم يُبلغ الفحص عن أكواد مخزنة.", "The scan reported no stored codes.")
                return codes or pick("لا توجد", "None")
            status = {
                "failed": pick("فشل الفحص", "Scan failed"),
                "corrupt": pick("رد غير مكتمل", "Incomplete reply"),
                "partial": pick("نتيجة جزئية", "Partial scan"),
                "unsupported": pick("الفحص غير مدعوم", "Scan unsupported"),
                "not_run": pick("لم يُجرَ الفحص لعدم وجود اتصال", "Scan not run: no connection"),
            }.get(state, pick("لم يُجرَ الفحص", "Scan not performed"))
            return f"{codes} ({status})" if codes else status

        mil_txt = {
            True: pick("مضاءة", "On"),
            False: pick("مطفأة", "Off"),
        }.get(scan.get("mil"), pick("غير معروفة", "Unknown"))
        lines = [pick("المنفذ: ", "Port: ") + str(info.get("port") or "-"),
                 pick("البروتوكول: ", "Protocol: ") + str(info.get("protocol") or "-"),
                 pick("رقم الشاسيه (VIN): ", "VIN: ") + (info.get("vin") or pick("العربية مابتبعتوش", "not reported by the car")),
                 tr("supported_signals") + " " + (sigs or "-"),
                 pick("أكواد الأعطال: ", "Stored trouble codes: ") + code_text("stored"),
                 pick("أكواد معلّقة: ", "Pending codes: ") + code_text("pending"),
                 pick("أكواد دائمة: ", "Permanent codes: ") + code_text("permanent"),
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
        self._live_on = True
        self.b_mechanic.show()
        self.b_mechanic.setEnabled(True)
        self.guided.show()

    def _reading(self, r: Reading) -> None:
        self.guided.feed(r.t_s, r.values)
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
        if self.worker is None:
            self.b_connect.setEnabled(True)
            self.b_sim.setEnabled(True)

    def _stopped(self) -> None:
        self.worker = None
        self._live_on = False
        self.b_mechanic.hide()
        self.guided.connection_lost()
        if self.recording:
            self.recording = False
            self._save_after_stop = True  # Preserve partial recordings after a lost connection.
            self.b_rec.setText(tr("record"))
        self.b_connect.setEnabled(True)
        self.b_sim.setEnabled(True)
        self.b_disc.setEnabled(False)
        self.ports.setEnabled(True)
        self.refresh_ports.setEnabled(True)
        self.b_rec.hide()
        for s, c in self.cards.items():
            if self._supported and s in self._supported:      # the last value is no longer live
                c.update_value(None, True, theme.MUTED, pick("مش متصل", "Not connected"))
        if self.status.text().startswith(tr("connected")) or self.status.text() == tr("searching"):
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

    # ---- the mechanic on the open connection ------------------------------
    def live_snapshot(self):
        """What the open connection has read so far, or None when no car is connected."""
        if not self._live_on or self.source is None or not hasattr(self.source, "live_snapshot"):
            return None
        session = self.source.live_snapshot()
        # The parked tests finished on this connection go to the mechanic with the readings. The snapshot is never
        # saved, so these lines never reach a stored session.
        from app.pages.guided_panel import verdict_lines
        session.meta.notes.extend(verdict_lines(self.guided.results))
        return session

    def mechanic_page(self):
        from app.pages.mechanic_page import MechanicPage
        return MechanicPage(self.state, live=self.live_snapshot)

    def ask_mechanic(self) -> None:
        """The mechanic over this screen: each question takes the readings so far; the connection keeps going."""
        from PySide6.QtCore import Qt
        dialog = QDialog(self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.setWindowTitle(pick("اسأل الميكانيكي", "Ask the mechanic"))
        fit_to_screen(dialog, 900, 720)
        lay = QVBoxLayout(dialog)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(self.mechanic_page(), 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr("close"), "", dialog.close))
        lay.addLayout(row)
        dialog.exec()

    # ---- recording ---------------------------------------------------------
    def toggle_record(self) -> None:
        if not self.source:
            return
        if not self.recording:
            self.source.begin_recording()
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
