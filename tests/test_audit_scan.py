"""Offline checks of worker cancellation, port ownership and evidence integrity."""
import threading
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

from app.personal.scan_worker import run_reader
from app.personal.uds_client import Elm327Transport, UdsTransportError, UdsClient, SimulatedUdsTransport
from core.data_sources.serial_connection import serial_port_lease


def test_cancel_keeps_gui_responsive_and_waits_for_cleanup(qtbot):
    owner = QWidget()
    qtbot.addWidget(owner)
    transport = Elm327Transport("unused")
    cleaned = threading.Event()
    ticks = []
    def reading():
        assert threading.current_thread() is not threading.main_thread()
        try:
            while True:
                transport.checkpoint()
                time.sleep(.003)
        finally:
            cleaned.set()
    def cancel():
        ticks.append(1)
        QApplication.activeModalWidget().reject()
    QTimer.singleShot(25, cancel)
    with pytest.raises(InterruptedError):
        run_reader(owner, transport, reading)
    assert cleaned.is_set() and ticks and not owner._reader_busy


def test_worker_deadline_without_reply(qtbot):
    owner = QWidget()
    qtbot.addWidget(owner)
    transport = Elm327Transport("unused")
    def reading():
        while True:
            transport.checkpoint()
            time.sleep(.002)
    with pytest.raises(InterruptedError):
        run_reader(owner, transport, reading, timeout=.03)


def test_failed_handshake_releases_port():
    class Disconnected:
        closed = False
        def reset_input_buffer(self):
            raise OSError("cable disconnected")
        def close(self):
            self.closed = True
    port = Disconnected()
    adapter = Elm327Transport("COM500", serial_factory=lambda *a, **kw: port)
    with pytest.raises(OSError):
        adapter.open()
    assert port.closed
    with serial_port_lease("COM500"):
        with pytest.raises(UdsTransportError):
            adapter.open()


def test_vin_trace_redacted():
    trace = []
    with UdsClient(SimulatedUdsTransport(), trace.append) as client:
        client.target("7E0", "7E8")
        client.read_did(0xF190)
    assert trace[-1]["resp_hex"] == "[redacted]"


def test_missing_baseline_cannot_be_clean():
    from app.personal.companion_tools import audit_post_change_dtcs
    assert not audit_post_change_dtcs(SimulatedUdsTransport(), {})["clean"]
