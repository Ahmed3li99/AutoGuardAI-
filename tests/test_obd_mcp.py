"""Tests of the read-only OBD MCP service (tools/obd_mcp). They use mocks and the simulated adapter,
so they prove the program path only, NOT compatibility with a real adapter or car (AGENTS.md rule 8)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.data_sources.base import DataSourceError
from core.data_sources.files import OBD_LINK_NOTE, RecordedFileSource, obd_link_problem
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
    assert out["dtc_scan"]["status"] == "ok" and out["dtc_scan"]["codes"] == ["P0300"]
    assert out["dtc_scan"]["mil"] is True and out["dtc_scan"]["pending"]["status"] == "unsupported"
    assert out["dtc_scan"]["scanned_at"] and out["dtc_scan"]["source"] == "obd:COM5"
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


# ---- REV-010: opening a recording from the app keeps its code scan, MIL, time and origin -------------

class PendingConn(FakeConn):
    """A car with no stored code, a pending P0171 and the MIL off."""

    def supports(self, cmd):
        return cmd.name in {"RPM", "COOLANT_TEMP", "VIN", "GET_DTC", "GET_CURRENT_DTC", "STATUS"}

    def query(self, cmd):
        self.queries.append(cmd.name)
        return Resp({"RPM": 800.0, "COOLANT_TEMP": 88.0, "VIN": FULL_VIN.encode(), "GET_DTC": [],
                     "GET_CURRENT_DTC": [("P0171", "System too lean")],
                     "STATUS": SimpleNamespace(MIL=False)}.get(cmd.name))


def _recorded(module, tmp_path, label=""):
    clock = Clock()
    svc = LiveObdService(module, clock=clock, sleep=clock.sleep, out_dir=tmp_path)
    svc.connect("COM5")
    out = svc.record(4, label=label)
    svc.disconnect()
    return Path(out["csv"]), Path(out["metadata"])


def test_opened_recording_keeps_stored_codes_mil_time_and_origin(fake, tmp_path):
    from ai.explain import diagnostic_summary
    _, module = fake
    csv_path, meta_path = _recorded(module, tmp_path)
    saved = json.loads(meta_path.read_text(encoding="utf-8"))["diagnostic_scan"]
    session = RecordedFileSource(csv_path).read_session()
    scan = session.meta.diagnostic_scan
    assert scan == saved and scan["codes"] == ["P0300"] and scan["mil"] is True
    assert scan["scanned_at"] and scan["source"] == "obd:COM5"
    assert session.meta.origin.value == "live_obd"
    assert any(n.startswith(OBD_LINK_NOTE + " linked") for n in session.meta.notes)
    assert any("from a real vehicle" in n for n in session.meta.notes)
    assert "P0300" in diagnostic_summary(session, "en")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert session.meta.time_basis.value == "absolute" == meta["time_basis"]
    assert session.meta.start_timestamp == meta["start_timestamp"] and session.meta.start_timestamp


def test_opened_recording_keeps_pending_code_with_mil_off(tmp_path):
    conn = PendingConn()
    names = list(READ_ONLY_PIDS) + ["GET_DTC", "GET_CURRENT_DTC", "STATUS", "VIN", "CLEAR_DTC"]
    module = SimpleNamespace(OBD=lambda port=None, fast=False: conn, scan_serial=lambda: ["COM5"],
                             commands=SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names}))
    csv_path, _ = _recorded(module, tmp_path)
    scan = RecordedFileSource(csv_path).read_session().meta.diagnostic_scan
    assert scan["status"] == "ok" and scan["codes"] == []
    assert scan["pending"] == {"status": "ok", "codes": ["P0171"]} and scan["mil"] is False
    assert "CLEAR_DTC" not in conn.queries


def test_linked_scan_survives_save_reopen_and_reaches_the_report(fake, tmp_path):
    import pymupdf

    from database.connection import connect
    from database.repositories import Repository
    from reporting.pdf_export import build_pdf_report
    _, module = fake
    csv_path, _ = _recorded(module, tmp_path)
    session = RecordedFileSource(csv_path).read_session()
    repo = Repository(connect(tmp_path / "rev010.sqlite3"))
    sid = repo.save_session(session)
    loaded, _ = repo.load_session(sid)
    assert loaded.meta.diagnostic_scan == session.meta.diagnostic_scan
    assert loaded.meta.origin.value == "live_obd"
    pdf = build_pdf_report(tmp_path / "r.pdf", loaded, None, None, sid, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert "P0300" in text


def test_edited_csv_does_not_borrow_the_recordings_scan(fake, tmp_path):
    from ai.explain import diagnostic_summary
    _, module = fake
    csv_path, _ = _recorded(module, tmp_path)
    csv_path.write_text(csv_path.read_text(encoding="utf-8").replace("800.0", "900.0"), encoding="utf-8")
    session = RecordedFileSource(csv_path).read_session()
    assert session.meta.diagnostic_scan is None and session.meta.origin.value == "recorded"
    assert obd_link_problem(session.meta.notes) == "mismatch"
    assert "does not match" in diagnostic_summary(session, "en")
    assert "لا يطابق" in diagnostic_summary(session, "ar")


def test_missing_or_old_sidecar_leaves_the_scan_unknown_and_says_why(fake, tmp_path):
    from ai.explain import diagnostic_summary
    _, module = fake
    csv_path, meta_path = _recorded(module, tmp_path)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    del meta["recording"]                               # a recording written before this fix
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    old = RecordedFileSource(csv_path).read_session()
    assert old.meta.diagnostic_scan is None and obd_link_problem(old.meta.notes) == "no_identity"
    meta_path.write_text("{not json", encoding="utf-8")
    assert obd_link_problem(RecordedFileSource(csv_path).read_session().meta.notes) == "unreadable"
    meta_path.unlink()
    gone = RecordedFileSource(csv_path).read_session()
    assert gone.meta.diagnostic_scan is None and obd_link_problem(gone.meta.notes) == "missing"
    assert "missing" in diagnostic_summary(gone, "en")


def test_unrelated_json_next_to_a_csv_is_ignored(tmp_path):
    csv_path = tmp_path / "trip.csv"
    csv_path.write_text("t_s,rpm\n0,800\n1,810\n2,820\n", encoding="utf-8")
    (tmp_path / "trip.json").write_text(json.dumps({"diagnostic_scan": {"status": "ok", "codes": ["P0300"]}}),
                                        encoding="utf-8")
    session = RecordedFileSource(csv_path).read_session()
    assert session.meta.diagnostic_scan is None
    assert not any(n.startswith(OBD_LINK_NOTE) for n in session.meta.notes)


def test_simulated_recording_stays_synthetic_even_without_its_sidecar(tmp_path):
    clock = Clock()
    svc = LiveObdService(clock=clock, sleep=clock.sleep, out_dir=tmp_path)
    svc.connect(simulated=True)
    out = svc.record(3)
    linked = RecordedFileSource(out["csv"]).read_session()
    assert linked.meta.origin.value == "synthetic" and linked.meta.diagnostic_scan is not None
    assert linked.meta.time_basis.value == "synthetic_clock" and linked.meta.start_timestamp is None
    Path(out["metadata"]).unlink()
    alone = RecordedFileSource(out["csv"]).read_session()
    assert alone.meta.origin.value == "synthetic"        # the CSV's data_origin column, not the sidecar
    assert alone.meta.time_basis.value == "synthetic_clock"


@pytest.mark.parametrize("bad_codes", [None, "P0300", [123], "__MISSING__"])
def test_corrupt_or_missing_code_list_keeps_mil_and_never_claims_no_codes(tmp_path, bad_codes):
    import pymupdf

    from ai.case_result import build_case_result
    from ai.explain import diagnostic_summary, scan_incomplete
    from database.connection import connect
    from database.repositories import Repository
    from reporting.pdf_export import build_pdf_report

    clock = Clock()
    svc = LiveObdService(clock=clock, sleep=clock.sleep, out_dir=tmp_path)
    svc.connect(simulated=True)
    out = svc.record(3)
    meta_path = Path(out["metadata"])
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if bad_codes == "__MISSING__":
        meta["diagnostic_scan"].pop("codes", None)
    else:
        meta["diagnostic_scan"]["codes"] = bad_codes
    meta["diagnostic_scan"]["mil"] = True
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    session = RecordedFileSource(out["csv"]).read_session()
    assert session.meta.diagnostic_scan["status"] == "corrupt"
    assert session.meta.diagnostic_scan["mil"] is True
    assert scan_incomplete(session.meta.diagnostic_scan)

    en_summary = diagnostic_summary(session, "en")
    ar_summary = diagnostic_summary(session, "ar")
    assert "no stored codes" not in en_summary.lower() and "corrupted" in en_summary.lower()
    assert "لم يُرجع أكوادًا مسجّلة" not in ar_summary and "تالفة" in ar_summary
    assert "MIL: on" in en_summary and "لمبة المحرك: مضاءة" in ar_summary

    case = build_case_result([], None, session, None)
    assert case.completeness["scan"]["state"] == "incomplete"
    assert all(c["kind"] != "mil_without_code" for c in case.conflicts)

    repo = Repository(connect(tmp_path / "rev010_corrupt.sqlite3"))
    sid = repo.save_session(session)
    loaded, _ = repo.load_session(sid)
    assert loaded.meta.diagnostic_scan["status"] == "corrupt"
    assert loaded.meta.diagnostic_scan["mil"] is True
    assert "no stored codes" not in diagnostic_summary(loaded, "en").lower()

    pdf = build_pdf_report(tmp_path / "corrupt.pdf", loaded, None, None, sid, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert "no stored codes" not in text.lower()
    assert "corrupted" in text.lower() and "MIL: on" in text


def test_export_keeps_corrupt_pending_scan_next_to_stored_code(fake, tmp_path):
    import csv
    from reporting.csv_export import export_diagnostic_csv

    csv_path, meta_path = _recorded(fake[1], tmp_path)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["diagnostic_scan"]["pending"] = {"status": "ok", "codes": None}
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    session = RecordedFileSource(csv_path).read_session()
    output = export_diagnostic_csv(session, tmp_path / "export.csv")
    with output.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [(r["kind"], r["kind_status"], r["code"]) for r in rows] == [
        ("stored", "ok", "P0300"), ("pending", "corrupt", ""), ("permanent", "unsupported", "")
    ]


def test_documented_empty_code_list_stays_distinct_from_corrupt(tmp_path):
    from ai.explain import diagnostic_summary, scan_incomplete

    clock = Clock()
    svc = LiveObdService(clock=clock, sleep=clock.sleep, out_dir=tmp_path)
    svc.connect(simulated=True)
    out = svc.record(3)
    meta_path = Path(out["metadata"])
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["diagnostic_scan"]["codes"] = []
    meta["diagnostic_scan"]["pending"] = {"status": "ok", "codes": []}
    meta["diagnostic_scan"]["permanent"] = {"status": "ok", "codes": []}
    meta["diagnostic_scan"]["mil"] = False
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    session = RecordedFileSource(out["csv"]).read_session()
    assert session.meta.diagnostic_scan["status"] == "ok"
    assert not scan_incomplete(session.meta.diagnostic_scan)
    assert "no stored codes" in diagnostic_summary(session, "en").lower()
    assert "لم يُرجع أكوادًا مسجّلة" in diagnostic_summary(session, "ar")


# ---- REV-009: the server is registered in the project and a client discovers its tools -------------

ROOT = Path(__file__).resolve().parents[1]
TOOLS = {"obd_connect", "obd_disconnect", "obd_read_dtcs", "obd_record", "obd_snapshot", "obd_status"}


def test_project_registers_the_obd_server():
    cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["autoguard-obd"]
    assert cfg["type"] == "stdio" and cfg["command"] == ".venv/Scripts/python.exe"
    assert cfg["args"] == ["tools/obd_mcp/server.py"] and (ROOT / cfg["args"][0]).is_file()


def test_a_stdio_client_discovers_the_six_tools_with_the_simulator():
    """Starts the registered script with this interpreter (the .venv path is Windows-only) and lists its
    tools over stdio. Proves discovery by an MCP client, not by Claude Code itself, and no COM port."""
    pytest.importorskip("mcp", reason="requirements-mcp.txt is not installed")
    import asyncio
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    args = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["autoguard-obd"]["args"]

    async def probe():
        params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT))
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            reply = await session.call_tool("obd_connect", {"simulated": True})
            await session.call_tool("obd_disconnect", {})
            return names, reply.content[0].text

    names, text = asyncio.run(asyncio.wait_for(probe(), 60))
    assert names == TOOLS
    assert json.loads(text)["simulated"] is True


def test_setup_script_offers_the_mcp_dependency_step():
    """REV-009: setup.ps1 installed requirements-dev.txt only, so `mcp` was missing and the server
    failed to start under Claude Code on a fresh Windows machine. Keeps the opt-in step in place."""
    script = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    assert "param([switch]$WithObdMcp)" in script
    assert "requirements-mcp.txt" in script
