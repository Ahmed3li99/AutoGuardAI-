"""Adapter discovery and read-only snapshots exercised without opening serial hardware."""
from threading import Event
from types import SimpleNamespace

import pytest

from core.data_sources.base import DataSourceError
from core.data_sources.obd_optional import OBDDataSource
from core.data_sources.serial_connection import SerialConnectionError, serial_port_candidates, serial_port_lease


def test_serial_candidates_classify_transport_without_opening(monkeypatch):
    from serial.tools import list_ports
    from serial.tools.list_ports_common import ListPortInfo

    bluetooth = ListPortInfo("COM5")
    bluetooth.hwid = "BTHENUM\\paired"
    usb = ListPortInfo("COM12")
    usb.vid = 0x1234
    unknown = ListPortInfo("COM1")
    monkeypatch.setattr(list_ports, "comports", lambda: [unknown, usb, bluetooth])

    assert [(c.port, c.transport) for c in serial_port_candidates()] == [
        ("COM5", "bluetooth"), ("COM12", "usb"), ("COM1", "unknown")]
    with serial_port_lease(r"\\.\com12") as port:
        assert port == "COM12"
        with pytest.raises(SerialConnectionError, match="already in use"):
            with serial_port_lease("COM12"):
                pytest.fail("A second operation opened the same port")


class TestAdapter:
    __test__ = False

    def __init__(self):
        self.closed = Event()

    def is_connected(self):
        return not self.closed.is_set()

    def close(self):
        self.closed.set()

    def supports(self, command):
        return True

    def protocol_id(self):
        return "6"


def test_timeout_releases_when_initialization_finishes_and_failover_works():
    release_init, initialized = Event(), Event()
    slow, fast = TestAdapter(), TestAdapter()

    def initialize(port, fast=False):
        if port == "COM111":
            initialized.set()
            assert release_init.wait(4)
            return slow
        return selected

    selected = fast
    module = SimpleNamespace(OBD=initialize, commands=SimpleNamespace(), scan_serial=lambda: ["COM111", "COM112"])
    source = OBDDataSource(enabled=True, obd_module=module, connection_timeout_s=0.5, max_retries=0)
    try:
        source.open()
        assert initialized.is_set() and source.connected_port == "COM112"
        assert any("COM111" in error and "timed out" in error for error in source.errors)
        with pytest.raises(SerialConnectionError):
            with serial_port_lease("com111"):
                pytest.fail("The adapter was still initializing")
    finally:
        source.close()
        release_init.set()
        assert slow.closed.wait(2)
    assert fast.closed.is_set()


def test_native_rejects_adapter_without_valid_pid_map_and_records_each_mode(monkeypatch):
    import obd

    class Adapter(TestAdapter):
        attempted = []

        def __init__(self, port, *, fast, timeout):
            super().__init__()
            self.port = port
            self.attempted.append(self)
            assert not fast and 0 < timeout < 1

        def query(self, command, *, force):
            assert force
            frames = {
                b"0100": [(0x7E8, b"\x41\x00\x00\x00\x00\x00" if self.port == "COM115" else b"\x41\x00")],
                b"03": [(0x7E8, b"\x43\x01\x01\x18"), (0x7E9, b"\x43\x01\x01")],
                b"07": [(0x7E8, b"\x47\x00")],
                b"0A": [(0x7E8, b"\x7F\x0A\x11")],
                b"0101": [(0x7E8, b"\x41\x01\x00")],
            }[command.command]
            return SimpleNamespace(messages=[SimpleNamespace(
                tx_id=tx_id, ecu=obd.ECU.ENGINE if tx_id == 0x7E8 else obd.ECU.TRANSMISSION,
                data=data, frames=[SimpleNamespace(raw=f"{tx_id:X} {data.hex().upper()}")],
            ) for tx_id, data in frames])

    monkeypatch.setattr(obd, "OBD", Adapter)
    monkeypatch.setattr("core.data_sources.obd_optional.discover_serial_ports", lambda: ("COM114", "COM115"))
    source = OBDDataSource(enabled=True, obd_module=obd)
    try:
        source.open()
        assert source.connected_port == "COM115" and Adapter.attempted[0].closed.is_set()
        source.read_dtcs()
        scan = source.diagnostic_scan
        assert scan["status"] == "partial" and scan["codes"] == ["P0118"]
        assert scan["details"][0]["tx_id"] == 0x7E8
        assert scan["source"] == "obd:COM115"
        assert scan["pending"] == {"status": "ok", "codes": []}
        assert scan["permanent"] == {"status": "unsupported", "codes": []}
        assert scan["mil_status"] == "corrupt" and scan["mil"] is None
        assert scan["requests"]["stored"]["replies"][1]["frames"] == ["7E9 430101"]
    finally:
        source.close()


def test_failed_native_initialization_closes_even_when_constructor_raises(monkeypatch):
    import obd

    closed = Event()

    class Adapter:
        def __init__(self, port, **kwargs):
            raise OSError("serial initialization failed")

        def close(self):
            closed.set()

    monkeypatch.setattr(obd, "OBD", Adapter)
    source = OBDDataSource("COM116", enabled=True, obd_module=obd, max_retries=0)
    with pytest.raises(DataSourceError, match="serial initialization failed"):
        source.open()
    assert closed.is_set()
    with serial_port_lease("COM116"):
        pass
