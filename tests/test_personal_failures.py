"""Failure receipts and DTC availability on the offline transport."""
import pytest

from app.personal import coding_executor as executor
from app.personal import session_log
from app.personal.uds_client import SimulatedUdsTransport, UdsClient, UdsTransportError, scan_modules_uds


def timeout(*args):
    raise UdsTransportError("offline injected timeout")


@pytest.mark.parametrize("enabled,broken,status", [(True, False, "ok"), (True, True, "failed"), (False, False, "not_run")])
def test_scan_preserves_availability(monkeypatch, enabled, broken, status):
    if broken:
        monkeypatch.setattr(UdsClient, "read_dtc_info", timeout)
    scan = scan_modules_uds(SimulatedUdsTransport(), include_dtcs=enabled)
    details = scan["module_details"]["IBU"]
    assert details["dtc_status"] == status
    assert details["dtc_count"] == (len(details["dtcs"]) if status == "ok" else None)


def test_late_reset_failure_preserves_readback(tmp_path, monkeypatch):
    sim = SimulatedUdsTransport()
    op = executor.prepare_uds_action(sim, executor.DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=False)
    db = session_log.open_log(tmp_path / "receipt.sqlite")
    try:
        monkeypatch.setattr(UdsClient, "ecu_reset", timeout)
        with pytest.raises(RuntimeError):
            executor.execute_uds_action(sim, op, op.token, log_db=db, perform_ecu_reset=True)
        row = db.execute("SELECT * FROM session_event").fetchone()
        assert (row["write_status"], row["readback_status"], row["readback_value"]) == ("ok", "ok", "01")
        assert "reset" in row["behavior_note"]
    finally:
        db.close()


@pytest.mark.parametrize("lines", [
    ["7E8 05 01 02"],
    ["7E8 10 09 01 02 03 04 05 06"],
    ["7E8 10 09 01 02 03 04 05 06", "7E8 22 07 08 09"],
])
def test_incomplete_or_unordered_read_is_rejected(lines):
    from app.personal.uds_client import parse_elm_can_lines
    with pytest.raises(UdsTransportError):
        parse_elm_can_lines(lines, "7E8")


def test_failed_restore_is_recorded(tmp_path, monkeypatch):
    sim = SimulatedUdsTransport()
    op = executor.prepare_uds_action(sim, executor.DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=False)
    db = session_log.open_log(tmp_path / "receipt.sqlite")
    try:
        executor.execute_uds_action(sim, op, op.token, log_db=db)
        # Restore re-reads the module before writing (REV-039), so the read fault starts
        # only after the restore's write has gone out.
        real_write, real_read, written = UdsClient.write_did, UdsClient.read_did, []

        def write(self, did, data):
            written.append(did)
            return real_write(self, did, data)

        def read(self, did):
            if written:
                raise UdsTransportError("offline injected timeout")
            return real_read(self, did)

        monkeypatch.setattr(UdsClient, "write_did", write)
        monkeypatch.setattr(UdsClient, "read_did", read)
        with pytest.raises(UdsTransportError):
            executor.restore_uds_action(sim, op, log_db=db)
        row = db.execute("SELECT * FROM session_event WHERE action='restore'").fetchone()
        assert (row["write_status"], row["readback_status"], row["readback_value"]) == ("ok", "failed", None)
    finally:
        db.close()


def test_command_ack_has_no_readback(tmp_path):
    sim = SimulatedUdsTransport()
    spec = next(s for s in executor.DEMO_UDS_CAPABILITIES if s.kind == "actuator")
    op = executor.prepare_uds_action(sim, spec, "activate", is_live_hardware=False)
    db = session_log.open_log(tmp_path / "receipt.sqlite")
    try:
        result = executor.execute_uds_action(sim, op, op.token, log_db=db)
        assert not result["readback_ok"]
        executor.restore_uds_action(sim, op, log_db=db)
        rows = db.execute("SELECT write_status, readback_status, readback_value FROM session_event").fetchall()
        assert [tuple(r) for r in rows] == [("ok", "not_run", None)] * 2
    finally:
        db.close()


def test_inventory_export_roundtrip_is_labeled_and_private(qapp, qtbot, monkeypatch, tmp_path):
    import json

    from app.pages import personal_coding
    from app.personal.module_inventory import load_inventory

    widget = personal_coding.UdsCodingWidget()
    qtbot.addWidget(widget)
    assert not widget.export_inventory_btn.isEnabled()
    inv = widget.scan_ecus()
    out = tmp_path / "inventory.json"
    monkeypatch.setattr(personal_coding.QFileDialog, "getSaveFileName", lambda *_: (str(out), "JSON"))
    widget.export_inventory_btn.click()
    parsed = load_inventory(out)
    assert parsed["vehicle"] == {"scan_mode": "uds_simulator"}
    assert len(parsed["modules"]) == len(inv["modules"])
    fields = json.loads(out.read_bytes())["modules"][0]
    assert "software_version" in fields
    assert not any(k in out.read_text() for k in ('"trace"', '"vin_masked"', '"serial_number"'))
