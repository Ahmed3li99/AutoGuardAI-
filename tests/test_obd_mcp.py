"""Tests of the read-only OBD MCP service (tools/obd_mcp). They use mocks and the simulated adapter,
so they prove the program path only, NOT compatibility with a real adapter or car (AGENTS.md rule 8)."""
import json
from types import SimpleNamespace

import pytest

from core.data_sources.base import DataSourceError
from core.data_sources.files import RecordedFileSource
from core.data_sources.obd_optional import READ_ONLY_PIDS
from tools.obd_mcp.service import MAX_RECORD_S, LiveObdService, mask_vin

FULL_VIN = "KNDPM3AC1M7123456"


class Resp:
    def __init__(self, value):
        self.value, self.messages = value, []

    def is_null(self):
        return self.value is None


class FakeConn:
    def __init__(self):
        self.queries = []

    def is_connected(self):
        return True

    def status(self):
        return "Car Connected"

    def port_name(self):
        return "COM5"

    def protocol_name(self):
        return "ISO 15765-4 (CAN 11/500)"

    def supports(self, cmd):
        return cmd.name in {"RPM", "COOLANT_TEMP", "VIN", "GET_DTC", "STATUS"}

    def query(self, cmd):
        self.queries.append(cmd.name)
        return Resp({"RPM": 800.0, "COOLANT_TEMP": 88.0, "VIN": FULL_VIN.encode(),
                     "GET_DTC": [("P0300", "Random misfire")],
                     "STATUS": SimpleNamespace(MIL=True)}.get(cmd.name))

    def close(self):
        pass


@pytest.fixture
def fake():
    conn = FakeConn()
    names = list(READ_ONLY_PIDS) + ["GET_DTC", "GET_CURRENT_DTC", "STATUS", "VIN", "CLEAR_DTC"]
    module = SimpleNamespace(OBD=lambda port=None, fast=False: conn, scan_serial=lambda: ["COM5"],
                             commands=SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names}))
    return conn, module


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.01)


def test_vin_is_never_returned_in_full(fake, tmp_path):
    _, module = fake
    out = LiveObdService(module, out_dir=tmp_path).connect("COM5")
    assert out["vin"] == {"present": True, "length": 17, "manufacturer_code": "KND"}
    assert FULL_VIN not in json.dumps(out)
    assert mask_vin(None) == {"present": False}


def test_dtc_read_never_clears_and_keeps_mil(fake, tmp_path):
    conn, module = fake
    svc = LiveObdService(module, out_dir=tmp_path)
    svc.connect("COM5")
    scan = svc.read_dtcs()
    assert scan["codes"] == ["P0300"] and scan["mil"] is True
    assert scan["pending"]["status"] == "unsupported"
    assert "CLEAR_DTC" not in conn.queries


def test_record_writes_local_files_and_returns_only_summaries(fake, tmp_path):
    conn, module = fake
    clock = Clock()
    svc = LiveObdService(module, clock=clock, sleep=clock.sleep, out_dir=tmp_path)
    svc.connect("COM5")
    out = svc.record(5, label="idle test")
    assert out["rows"] >= 4 and out["signal_coverage"] == {"rpm": 1.0, "coolant_temp_c": 1.0}
    assert out["dtc_scan"] == {"status": "ok", "codes": ["P0300"]}
    assert "values" not in out and FULL_VIN not in json.dumps(out)
    meta = json.loads((tmp_path / out["metadata"].split("/")[-1].split("\\")[-1]).read_text(encoding="utf-8"))
    assert meta["origin"] == "live_obd" and meta["identity"]["vin"] == FULL_VIN   # full VIN stays local
    session = RecordedFileSource(out["csv"]).read_session()                       # the app can open it
    assert {"rpm", "coolant_temp_c"} <= set(session.signals)
    assert "CLEAR_DTC" not in conn.queries


def test_record_limits_and_requires_connection(fake, tmp_path):
    _, module = fake
    svc = LiveObdService(module, out_dir=tmp_path)
    with pytest.raises(DataSourceError, match="Not connected"):
        svc.snapshot()
    svc.connect("COM5")
    with pytest.raises(DataSourceError):
        svc.record(MAX_RECORD_S + 1)


def test_simulated_session_is_labelled_synthetic(tmp_path):
    clock = Clock()
    svc = LiveObdService(clock=clock, sleep=clock.sleep, out_dir=tmp_path)
    assert svc.connect(simulated=True)["simulated"] is True
    snap = svc.snapshot()
    assert snap["origin"] == "simulated" and "rpm" in snap["values"]
    out = svc.record(3)
    assert out["origin"] == "synthetic"
    assert svc.disconnect() == {"disconnected": True}
