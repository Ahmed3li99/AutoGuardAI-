"""Isolated verification tests for REV-039, REV-040, and REV-045 (MSG-012)."""
from __future__ import annotations

import json

import pytest

from app.i18n import lang, set_lang
from app.pages.personal_coding import CodingPage
from app.personal.catalog import discover
from app.personal.coding_executor import matching_capabilities, prepare_uds_action
from app.personal.coding_packs import export_pack_template, install_coding_pack, parse_coding_pack
from app.personal.uds_client import Elm327Transport, SimulatedUdsTransport, UdsTransportError
from app.state import AppState
from database.connection import connect
from database.repositories import Repository


class _RecordingSerial:
    """Mock pyserial port recording every TX command/UDS payload sent to it."""

    instances: list[_RecordingSerial] = []

    def __init__(self, port: str, baudrate: int = 38400, timeout: float = 1.5):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.commands: list[str] = []
        self._buf = b""
        self._tx = "7E0"
        _RecordingSerial.instances.append(self)

    def reset_input_buffer(self) -> None:
        pass

    def write(self, data: bytes) -> int:
        cmd = data.decode("ascii").strip().upper()
        self.commands.append(cmd)
        if cmd.startswith("ATSH "):
            self._tx = cmd.split()[1]
            self._buf = b"OK\r\n>"
        elif cmd == "ATI":
            self._buf = b"ELM327 v1.5\r\n>"
        elif cmd.startswith("AT") or cmd == "STI":
            self._buf = b"12.5V\r\n>" if cmd == "ATRV" else b"OK\r\n>"
        elif cmd == "22F195" and self._tx == "7E0":
            self._buf = b"7E8 06 62 F1 95 56 31 30\r\n>"
        else:
            self._buf = b"NO DATA\r\n>"
        return len(data)

    def read(self, n: int = 256) -> bytes:
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def close(self) -> None:
        pass


def test_rev045_sportage_fog_documents_operation_and_keeps_coding_unconfirmed(qapp, tmp_path, qtbot):
    """REV-045: Sportage 2021 Kuwait fog lights must not claim hardware_only / stalk-only certainty."""
    res = discover({"make": "Kia", "model": "Sportage", "year": 2021, "market": "Kuwait"})
    fog = next(e for e in res["manual_options_to_check"] if e["id"] == "fog_switch")

    assert fog["category"] != "hardware_only"
    assert "فقط" not in fog["owner_action"]
    assert "only" not in fog["owner_action_en"].lower()
    assert "ذراع" in fog["owner_action"]
    assert "if equipped" in fog["owner_action_en"].lower()
    assert "غير مؤكد" in fog["owner_action"]
    assert "unconfirmed" in fog["owner_action_en"].lower()

    prev = lang()
    set_lang("ar")
    try:
        st = AppState(Repository(connect(tmp_path / "app.db")))
        page = CodingPage(st)
        qtbot.addWidget(page)
        for k, v in dict(make="Kia", model="Sportage", year="2021", market="Kuwait").items():
            page.fields[k].setText(v)
        page.search.click()
        html = page.result.toHtml()
        assert "غير مؤكد" in html
        assert "hardware_only" not in html
        assert "بمفتاح ذراع الإضاءة فقط" not in html
    finally:
        set_lang(prev)


def test_rev039_port_switch_invalidates_and_two_mock_transports_isolate(qapp, tmp_path, qtbot, isolated_home, monkeypatch):
    """REV-039: Changing connection invalidates inventory/preview/restore and a second mock port gets zero writes."""
    _RecordingSerial.instances.clear()
    monkeypatch.setattr("app.pages.personal_coding.list_serial_ports", lambda: ["COM10", "COM11"])
    monkeypatch.setattr(
        "app.pages.personal_coding.Elm327Transport",
        lambda port, **kw: Elm327Transport(port, serial_factory=_RecordingSerial),
    )

    st = AppState(Repository(connect(tmp_path / "app.db")))
    page = CodingPage(st)
    qtbot.addWidget(page)
    uds = page.uds_widget

    # Execute and arm restore on simulator (Port A)
    assert uds.scan_ecus() is not None
    assert uds.prepare_action() is not None
    res = uds.confirm_action()
    assert res is not None and res["readback_ok"] is True
    assert uds.restore_btn.isEnabled() is True

    # Switch to COM10 (Transport B): state & restore must be cleared and writes disabled
    com10_idx = uds.port_box.findData("COM10")
    assert com10_idx >= 1
    uds.port_box.setCurrentIndex(com10_idx)
    assert uds._last_inventory is None
    assert uds._prepared is None
    assert uds._last_executed is None
    assert uds.apply_btn.isEnabled() is False
    assert uds.restore_btn.isEnabled() is False
    assert uds.prepare_btn.isEnabled() is False
    assert uds.restore_action() is None

    # Switch to COM11 (Transport C) and attempt read scan only; verify zero write/reset frames reach either mock serial
    com11_idx = uds.port_box.findData("COM11")
    uds.port_box.setCurrentIndex(com11_idx)
    inv_live = uds.scan_ecus()
    assert inv_live is not None
    assert uds.cap_box.count() == 0

    for ser in _RecordingSerial.instances:
        non_at = [c for c in ser.commands if not c.startswith(("AT", "STI"))]
        assert all(c.startswith(("22", "19")) for c in non_at), f"Unexpected non-read frame on {ser.port}: {non_at}"

    # Direct transport guard: Elm327Transport rejects 0x2E/0x10/0x27/0x11 on second mock port
    t2 = Elm327Transport("COM11", serial_factory=_RecordingSerial)
    t2.open()
    try:
        for sid_payload in (b"\x10\x03", b"\x27\x01", b"\x2e\xf1\x95abc", b"\x11\x02"):
            with pytest.raises(UdsTransportError):
                t2.transceive(sid_payload)
    finally:
        t2.close()
    com11_sers = [s for s in _RecordingSerial.instances if s.port == "COM11"]
    assert com11_sers
    for s in com11_sers:
        assert not any(c.startswith(("2E", "10", "27", "11", "31", "2F")) for c in s.commands)


def test_rev040_template_and_imported_packs_stay_simulator_only_and_reject_mismatched(tmp_path):
    """REV-040: Exported templates, claimed hardware_verified packs, unknown packs, and mismatched vehicles never allow live writes."""
    # 1. Exported template defaults to simulation_only=True & hardware_verified=False
    tpl_path = export_pack_template(tmp_path / "tpl.json")
    tpl_raw = json.loads(tpl_path.read_text(encoding="utf-8"))
    cap_tpl = tpl_raw["capabilities"][0]
    assert cap_tpl["hardware_verified"] is False
    assert cap_tpl["simulation_only"] is True
    _, tpl_specs = parse_coding_pack(tpl_raw)
    assert tpl_specs[0].simulation_only is True

    # 2. Even if an imported JSON claims hardware_verified=True & simulation_only=False & wildcard '*',
    #    parse_coding_pack forces simulation_only=True and live preparation rejects it.
    forged_pack = tmp_path / "forged.json"
    forged_pack.write_text(json.dumps({
        "schema": "autoguard_coding_pack_v1",
        "name": "Forged Live Claim",
        "source": "unverified-claim",
        "license": "MIT",
        "capabilities": [{
            "id": "forged_bcm_write",
            "kind": "coding",
            "module_id": "BCM",
            "tx_id": "726",
            "rx_id": "72E",
            "software_version": "*",
            "identifier": "0xDE00",
            "options": {"a": "07 48 00 19"},
            "hardware_verified": True,
            "simulation_only": False,
        }],
    }), encoding="utf-8")
    _, _, installed_specs = install_coding_pack(forged_pack, tmp_path / "packs")
    assert installed_specs[0].simulation_only is True

    with pytest.raises(ValueError):
        prepare_uds_action(SimulatedUdsTransport(), installed_specs[0], "a", is_live_hardware=True)

    # 3. Unknown schema / missing provenance pack is rejected
    unknown_pack = tmp_path / "unknown.json"
    unknown_pack.write_text(json.dumps({"schema": "unknown_v9", "capabilities": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        install_coding_pack(unknown_pack, tmp_path / "packs")

    # 4. Mismatched vehicle/module/software does not match capability pool
    exact_spec = installed_specs[0]
    # Test strict mismatch on non-matching inventory (wrong module/status or wrong SW when explicit)
    other_vehicle_inv = {
        "modules": [
            {"module_id": "ECM", "status": "ok", "software_version": "OTHER-SW-9.9"},
            {"module_id": "BCM", "status": "no_reply", "software_version": None},
        ]
    }
    assert matching_capabilities(other_vehicle_inv, [exact_spec]) == []
    # Explicit SW mismatch against active ECU
    explicit_sw_spec = parse_coding_pack({
        "schema": "autoguard_coding_pack_v1",
        "source": "ref",
        "license": "MIT",
        "capabilities": [{
            "id": "exact_only",
            "module_id": "ECM",
            "tx_id": "7E0",
            "rx_id": "7E8",
            "software_version": "EXPECTED-SW-1.0",
            "identifier": "0xF195",
            "options": {"a": "31"},
        }],
    })[1][0]
    assert matching_capabilities(other_vehicle_inv, [explicit_sw_spec]) == []

    # 5. Live hardware matcher rejects wildcard '*' and simulation_only specs
    assert matching_capabilities(
        {"modules": [{"module_id": "BCM", "status": "ok", "software_version": "REAL-BCM-1.0"}]},
        [exact_spec],
        is_live_hardware=True,
    ) == []


def test_rev039_executor_blocks_swapped_transport_before_sending(tmp_path):
    """REV-039: Direct executor execution/restore on a different transport fails before touching it."""
    from app.personal.coding_executor import DEMO_UDS_CAPABILITIES, execute_uds_action, restore_uds_action

    sim_a = SimulatedUdsTransport()
    sim_b = SimulatedUdsTransport()
    prep = prepare_uds_action(sim_a, DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=False)

    with pytest.raises(ValueError, match="تغيّر الاتصال"):
        execute_uds_action(sim_b, prep, prep.token)
    assert sim_b.ecus[("7A0", "7A8")].dids[0x0101] == b"\x00"

    res = execute_uds_action(sim_a, prep, prep.token)
    assert res["write_status"] == "ok"

    with pytest.raises(ValueError, match="تغيّر الاتصال"):
        restore_uds_action(sim_b, prep)
    assert sim_b.ecus[("7A0", "7A8")].dids[0x0101] == b"\x00"


def test_rev041_interrupted_write_reset_reopen_and_mismatch_ui(qapp, tmp_path, qtbot, isolated_home, monkeypatch):
    """REV-041: Preserve stage receipts across log reopen; flag coding readback mismatch in UI."""
    from app.personal import session_log
    from app.personal.coding_executor import DEMO_UDS_CAPABILITIES, execute_uds_action
    from app.personal.uds_client import UdsClient

    sim = SimulatedUdsTransport()
    db_path = tmp_path / "reopen.sqlite"
    db = session_log.open_log(db_path)
    try:
        # 1. Interrupted write during 0x2E records 'interrupted' (uncertain)
        prep_cmd = prepare_uds_action(sim, DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=False)
        monkeypatch.setattr(UdsClient, "write_did", lambda *a: (_ for _ in ()).throw(UdsTransportError("bus drop")))
        with pytest.raises(RuntimeError):
            execute_uds_action(sim, prep_cmd, prep_cmd.token, log_db=db)
        monkeypatch.undo()
        row_int = db.execute(
            "SELECT write_status, readback_status, readback_value, behavior_note FROM session_event WHERE request_id=?",
            (f"{prep_cmd.token}:apply",),
        ).fetchone()
        # The write's own outcome stays 'interrupted'; the read-back after the drop shows the
        # module still holds its original 00, so the readback differs from the requested 01.
        assert (row_int["write_status"], row_int["readback_status"]) == ("interrupted", "failed")
        assert row_int["readback_value"] == "00"
        assert "command:" in row_int["behavior_note"]

        # 2. Successful write+readback followed by reset failure survives DB close & reopen
        prep_ok = prepare_uds_action(sim, DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=False)
        monkeypatch.setattr(UdsClient, "ecu_reset", lambda *a: (_ for _ in ()).throw(UdsTransportError("reset drop")))
        with pytest.raises(RuntimeError):
            execute_uds_action(sim, prep_ok, prep_ok.token, log_db=db, perform_ecu_reset=True)
        monkeypatch.undo()
    finally:
        db.close()

    reopened = session_log.open_log(db_path)
    try:
        summary = session_log.session_summary(reopened, "uds_session")["features"]["sim_ibu_welcome_coding"]
        assert summary["last_write_status"] == "ok"
        assert summary["after"] == "01"
        assert summary["readback_ok"] is True
        assert summary["readback_value"] == "01"
    finally:
        reopened.close()

    # 3. UI highlights readback mismatch rather than reporting success
    st = AppState(Repository(connect(tmp_path / "ui.db")))
    page = CodingPage(st)
    qtbot.addWidget(page)
    uds = page.uds_widget
    assert uds.scan_ecus() is not None
    assert uds.prepare_action() is not None
    # The executor re-reads the value before writing (REV-039), so the wrong readback starts
    # only after the write has gone out.
    orig_read, orig_write, written = UdsClient.read_did, UdsClient.write_did, []

    def write(self, did, data):
        written.append(did)
        return orig_write(self, did, data)

    monkeypatch.setattr(UdsClient, "write_did", write)
    monkeypatch.setattr(UdsClient, "read_did",
                        lambda self, did: b"\x99" if did == 0x0101 and written else orig_read(self, did))
    res = uds.confirm_action()
    assert res is not None and res["write_status"] == "ok" and res["readback_ok"] is False
    txt = uds.output.toPlainText()
    assert ("لم تتطابق" in txt) or ("differs" in txt)


def test_rev042_ui_separates_dtc_failure_from_zero(qapp, tmp_path, qtbot, isolated_home, monkeypatch):
    """REV-042: Failed DTC read in UI never displays 0 or None."""
    from app.personal.uds_client import UdsClient, scan_modules_uds

    assert scan_modules_uds(SimulatedUdsTransport(), include_dtcs=False)["module_details"]["IBU"]["dtc_status"] == "not_run"

    st = AppState(Repository(connect(tmp_path / "ui_dtc.db")))
    page = CodingPage(st)
    qtbot.addWidget(page)
    uds = page.uds_widget

    monkeypatch.setattr(UdsClient, "read_dtc_info", lambda *a: (_ for _ in ()).throw(UdsTransportError("dtc fail")))
    uds.scan_ecus()
    ibu_row = next(r for r in range(uds.ecu_table.rowCount()) if uds.ecu_table.item(r, 0).text().startswith("IBU "))
    cell = uds.ecu_table.item(ibu_row, 6).text()
    assert cell not in ("0", "None", "")
    assert ("تعذرت" in cell) or ("failed" in cell.lower())


def test_rev043_voltage_missing_dropped_or_stale_blocks_prepare_execute_restore(tmp_path):
    """REV-043: Missing, low, dropped, or stale voltage blocks live actions before any UDS write frame."""
    from app.personal.coding_executor import CapabilitySpec, execute_uds_action, restore_uds_action

    class _ConfigurableVoltSerial(_RecordingSerial):
        voltage_reply = b"NO DATA\r\n>"

        def write(self, data: bytes) -> int:
            cmd = data.decode("ascii").strip().upper()
            if cmd == "ATRV":
                self.commands.append(cmd)
                self._buf = self.voltage_reply
                return len(data)
            if cmd == "22F18C":     # a serial number: a real module must be told apart from any other (REV-039)
                self.commands.append(cmd)
                self._buf = b"7E8 07 62 F1 8C 53 4E 2D 31\r\n>"
                return len(data)
            return super().write(data)

    spec = CapabilitySpec(
        id="live_volt_guard", kind="coding", title_ar="v", title_en="v",
        module_id="ECM", tx_id="7E0", rx_id="7E8", software_version="V10",
        session_type=0x03, identifier=0xF195, options={"next": b"V11"},
        source="verified-test", simulation_only=False,
    )

    # 1. Missing voltage (NO DATA) blocks prepare_uds_action
    _ConfigurableVoltSerial.instances.clear()
    _ConfigurableVoltSerial.voltage_reply = b"NO DATA\r\n>"
    transport = Elm327Transport("COM12", serial_factory=_ConfigurableVoltSerial)
    with pytest.raises(ValueError, match="تعذر قياس الجهد"):
        prepare_uds_action(transport, spec, "next", is_live_hardware=True)
    assert not any(c.startswith(("10", "2E", "27", "31", "2F")) for s in _ConfigurableVoltSerial.instances for c in s.commands)

    # 2. Good voltage at prepare, then drops before execute AND restore -> blocks both before sending write
    _ConfigurableVoltSerial.voltage_reply = b"12.5V\r\n>"
    prep = prepare_uds_action(transport, spec, "next", is_live_hardware=True)
    assert prep.voltage_v == 12.5

    _ConfigurableVoltSerial.instances.clear()
    _ConfigurableVoltSerial.voltage_reply = b"11.1V\r\n>"
    with pytest.raises(ValueError, match="11.1V"):
        execute_uds_action(transport, prep, prep.token)
    with pytest.raises(ValueError, match="11.1V"):
        restore_uds_action(transport, prep)
    assert not any(c.startswith(("10", "2E", "27", "31", "2F")) for s in _ConfigurableVoltSerial.instances for c in s.commands)

    # 3. Stale preparation age blocks live execute/restore even at 12.5V
    _ConfigurableVoltSerial.voltage_reply = b"12.5V\r\n>"
    with pytest.raises(ValueError, match="قديمة"):
        execute_uds_action(transport, prep, prep.token, max_prepare_age_s=-1.0)
    with pytest.raises(ValueError, match="قديمة"):
        restore_uds_action(transport, prep, max_prepare_age_s=-1.0)


def test_rev044_incomplete_isotp_never_creates_preview_or_backup(tmp_path):
    """REV-044: Incomplete transport read aborts prepare_uds_action with zero backups created."""
    from app.personal.coding_executor import DEMO_UDS_CAPABILITIES, execute_uds_action
    from app.personal.uds_client import parse_elm_can_lines

    with pytest.raises(UdsTransportError):
        parse_elm_can_lines(["7E8 08 62 F1 90 4B 4E 44 50 4D"], "7E8")

    class _TruncatedSim(SimulatedUdsTransport):
        def transceive(self, payload: bytes) -> bytes:
            if payload[0] == 0x22:
                parse_elm_can_lines(["7A8 10 0A 62 01 01 00"], "7A8")
            return super().transceive(payload)

    bdir = tmp_path / "no_backups"
    with pytest.raises(UdsTransportError):
        prep = prepare_uds_action(_TruncatedSim(), DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=False)
        execute_uds_action(_TruncatedSim(), prep, prep.token, backup_dir=bdir)
    assert not bdir.exists()


def test_rev046_ui_ack_only_display_matches_receipt(qapp, tmp_path, qtbot, isolated_home):
    """REV-046: Actuator/calibration confirm & restore show ack-only notice matching readback_ok!=True."""
    st = AppState(Repository(connect(tmp_path / "ui_ack.db")))
    page = CodingPage(st)
    qtbot.addWidget(page)
    uds = page.uds_widget
    assert uds.scan_ecus() is not None
    act_idx = next(i for i in range(uds.cap_box.count()) if uds.cap_box.itemData(i).id == "sim_ibu_lamp_actuator")
    uds.cap_box.setCurrentIndex(act_idx)
    assert uds.prepare_action() is not None
    res = uds.confirm_action()
    assert res is not None and res["write_status"] == "ok" and res["readback_status"] == "not_run" and res["readback_ok"] is False
    out1 = uds.output.toPlainText()
    assert ("أقرّت الوحدة" in out1) or ("acknowledged" in out1.lower())
    rest = uds.restore_action()
    assert rest is not None and rest["readback_status"] == "not_run" and rest["readback_ok"] is None
    out2 = uds.output.toPlainText()
    assert ("غير مؤكد" in out2) or ("not been verified" in out2.lower())


def test_companion_tools_hub_preflight_diff_and_post_dtc_audit(qapp, tmp_path, qtbot, isolated_home):
    """Companion Tools Hub: brand recommendation, COM release, Before/After .abt diff, and post-coding DTC audit."""
    from app.personal import session_log
    from app.personal.companion_tools import (
        audit_post_change_dtcs,
        compare_before_after_abt,
        detect_installed_executable,
        recommend_companion_tool,
        run_preflight_and_release_port,
    )

    assert recommend_companion_tool("Ford").id == "forscan"
    assert recommend_companion_tool("Kia").id == "kds"
    assert recommend_companion_tool("BMW").id == "bimmercode"
    assert recommend_companion_tool("Toyota").id == "toyota_gts"
    assert recommend_companion_tool("VW").id == "vcds"

    fake_exe = tmp_path / "FORScan.exe"
    fake_exe.write_text("stub", encoding="utf-8")
    assert detect_installed_executable(recommend_companion_tool("Ford"), fake_exe) == fake_exe

    # Pre-flight releases transport cleanly
    sim = SimulatedUdsTransport()
    snap = run_preflight_and_release_port(sim)
    assert snap["port_released"] is True and sim._opened is False

    # Post-coding DTC audit detects a newly injected DTC cleanly
    assert audit_post_change_dtcs(sim, snap)["clean"] is True
    sim.ecus[("726", "72E")].dtcs.append((bytes.fromhex("D10000"), 0x09))
    post = audit_post_change_dtcs(sim, snap)
    assert post["clean"] is False and "BCM" in post["new_dtcs"]

    # Before/After .abt diff logs auditable companion receipt
    before_abt = tmp_path / "before.abt"
    after_abt = tmp_path / "after.abt"
    before_abt.write_text("[APIM]\n7D0-01-01 2A2A 0502 2054\n", encoding="utf-8")
    after_abt.write_text("[APIM]\n7D0-01-01 2A2B 0502 2055\n", encoding="utf-8")
    db = session_log.open_log(tmp_path / "comp.db")
    try:
        diff_res = compare_before_after_abt(before_abt, after_abt, tool_id="forscan", log_db=db)
        assert diff_res["changed_count"] == 1
        assert diff_res["before_checksums_ok"] is True and diff_res["after_checksums_ok"] is True
        assert diff_res["changed_blocks"][0]["byte_diff"][0]["byte"] == 1
        summary = session_log.session_summary(db, "companion_audit")
        assert summary["features"]["7D0-01-01"]["behavior_verified"] is False
    finally:
        db.close()

    # UI integration: selecting Ford quick-pick syncs FORScan in Companion Hub and runs compare + audit
    st = AppState(Repository(connect(tmp_path / "ui_comp.db")))
    page = CodingPage(st)
    qtbot.addWidget(page)
    page.fields["make"].setText("Ford")
    assert page.companion_box.currentData() == "forscan"
    assert page.companion_preflight() is not None
    assert page.companion_compare_abt(before_abt, after_abt)["changed_count"] == 1
    assert page.companion_post_audit()["clean"] is True
