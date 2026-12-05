"""Protocol-level tests for ISO-14229 UDS over ELM327, ECU ID scanner, and gated executor."""
from __future__ import annotations

import pytest

from app.personal import session_log
from app.personal.coding_executor import (
    DEMO_UDS_CAPABILITIES,
    CapabilitySpec,
    execute_uds_action,
    matching_capabilities,
    prepare_uds_action,
    restore_uds_action,
)
from app.personal.uds_client import (
    Elm327Transport,
    SimulatedEcuState,
    SimulatedUdsTransport,
    UdsClient,
    UdsNegativeResponse,
    UdsTransportError,
    parse_elm_can_lines,
    scan_modules_uds,
)


class _FakeSerial:
    """Deterministic fake pyserial port answering AT init and UDS CAN frames."""

    def __init__(self, port: str, baudrate: int = 38400, timeout: float = 1.5):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self._buf = b""
        self._tx = "7E0"
        self._rx = "7E8"

    def reset_input_buffer(self) -> None:
        pass



    def write(self, data: bytes) -> int:
        cmd = data.decode("ascii").strip().upper()
        if cmd.startswith("ATSH "):
            self._tx = cmd.split()[1]
            self._buf = b"OK\r\n>"
        elif cmd.startswith("ATCRA "):
            self._rx = cmd.split()[1]
            self._buf = b"OK\r\n>"
        elif cmd.startswith("AT"):
            self._buf = b"OK\r\n>"
        elif cmd == "22F190" and self._tx == "7E0":
            # Multi-frame ISO-TP VIN response for KNDPM3AC1M7123456
            self._buf = (
                b"7E8 10 14 62 F1 90 4B 4E 44\r\n"
                b"7E8 21 50 4D 33 41 43 31 4D\r\n"
                b"7E8 22 37 31 32 33 34 35 36\r\n>"
            )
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


def test_parse_elm_isotp_multiframe_and_bus_errors():
    vin_payload = parse_elm_can_lines(
        [
            "7E8 10 14 62 F1 90 4B 4E 44",
            "7E8 21 50 4D 33 41 43 31 4D",
            "7E8 22 37 31 32 33 34 35 36",
        ],
        "7E8",
    )
    assert vin_payload[:3] == b"\x62\xf1\x90"
    assert vin_payload[3:].decode("ascii") == "KNDPM3AC1M7123456"

    with pytest.raises(UdsTransportError):
        parse_elm_can_lines(["NO DATA"], "7E8")


def test_elm327_transport_with_fake_serial_reads_vin_and_sw():
    transport = Elm327Transport("COM5", serial_factory=_FakeSerial)
    with UdsClient(transport) as client:
        client.target("7E0", "7E8")
        assert client.read_did(0xF190).decode("ascii") == "KNDPM3AC1M7123456"
        assert client.read_did(0xF195).decode("ascii") == "V10"


def test_scan_modules_uds_is_read_only_and_masks_vin():
    inv = scan_modules_uds(SimulatedUdsTransport(), mode="uds_simulator")
    assert inv["read_only"] is True
    assert inv["vin_masked"] == "SIM00000***0001"
    by_id = {m["module_id"]: m for m in inv["modules"]}
    assert by_id["ECM"]["status"] == "ok"
    assert by_id["IBU"]["software_version"] == "SIM-IBU-SW-2.1"
    assert by_id["BCM"]["status"] == "ok"
    assert by_id["SRS"]["status"] == "no_reply"
    matched = matching_capabilities(inv, DEMO_UDS_CAPABILITIES)
    assert [s.id for s in matched] == [
        "sim_ibu_welcome_coding",
        "sim_bcm_long_coding",
        "sim_ecm_throttle_relearn",
        "sim_ibu_lamp_actuator",
    ]


def test_uds_coding_backup_write_readback_restore_and_nrc_guards(tmp_path):
    sim = SimulatedUdsTransport()
    log_db = session_log.open_log(tmp_path / "uds_log.db")
    try:
        spec = DEMO_UDS_CAPABILITIES[0]  # 0x2E DID 0x0101 on IBU
        prep = prepare_uds_action(sim, spec, "on", is_live_hardware=False)
        assert prep.original_bytes == b"\x00"

        with pytest.raises(ValueError):
            execute_uds_action(sim, prep, "wrong-token", log_db=log_db)

        res = execute_uds_action(sim, prep, prep.token, log_db=log_db)
        assert res["before_hex"] == "00" and res["after_hex"] == "01"
        assert res["readback_hex"] == "01" and res["readback_ok"] is True
        assert res["behavior_status"] == "untested"

        restored = restore_uds_action(sim, prep, log_db=log_db)
        assert restored["restored_hex"] == "00" and restored["readback_ok"] is True

        summary = session_log.session_summary(log_db, "uds_session")
        feat = summary["features"]["sim_ibu_welcome_coding"]
        assert (feat["before"], feat["after"]) == ("00", "00")
        assert feat["behavior_verified"] is False
    finally:
        log_db.close()


def test_live_hardware_blocks_simulation_only_and_security_access_nrc(tmp_path):
    sim = SimulatedUdsTransport([
        SimulatedEcuState(
            module_id="IBU",
            tx_id="7A0",
            rx_id="7A8",
            dids={0xF195: b"REAL-SW", 0xF18C: b"SN-LOCKED-1", 0x0101: b"\x00"},   # a serial tells this unit apart
            requires_security_dids={0x0101},
        )
    ])
    # Live COM port cannot run simulation-only capability
    with pytest.raises(ValueError, match="ممنوع"):
        prepare_uds_action(sim, DEMO_UDS_CAPABILITIES[0], "on", is_live_hardware=True)

    # SecurityAccessDenied (0x33) from ECU is captured cleanly as failed write
    locked_spec = CapabilitySpec(
        id="locked_ibu",
        kind="coding",
        title_ar="اختبار قفل الحماية",
        title_en="Locked test",
        module_id="IBU",
        tx_id="7A0",
        rx_id="7A8",
        software_version="REAL-SW",
        session_type=0x03,
        identifier=0x0101,
        options={"on": b"\x01"},
        source="test-locked",
        simulation_only=False,
    )
    log_db = session_log.open_log(tmp_path / "locked.db")
    try:
        prep = prepare_uds_action(sim, locked_spec, "on", is_live_hardware=True)
        with pytest.raises(RuntimeError, match="0x33"):
            # A live coding write needs a backup folder (it is read back before the write).
            execute_uds_action(sim, prep, prep.token, log_db=log_db, backup_dir=tmp_path / "backups")
        feat = session_log.session_summary(log_db, "uds_session")["features"]["locked_ibu"]
        assert feat["last_write_status"] == "failed"
        assert feat["after"] == "00"
    finally:
        log_db.close()

    # Writing in default session directly raises UdsNegativeResponse 0x7F
    with UdsClient(sim) as client:
        client.target("7A0", "7A8")
        client.diagnostic_session(0x01)
        with pytest.raises(UdsNegativeResponse) as exc_info:
            client.write_did(0x0101, b"\x01")
        assert exc_info.value.nrc == 0x7F


def test_uds_preflight_dtc_reset_security_and_coding_bytes(tmp_path):
    from app.personal.coding_bytes import (
        byte_bit_matrix,
        diff_bytes,
        ford_abt_checksum,
        list_backup_snapshots,
        parse_abt_file,
        save_backup_snapshot,
        toggle_bit,
    )
    from app.personal.uds_client import _sim_compute_test_key, decode_dtc_bytes, probe_uds_adapter

    # Ford As-Built verified example: 7D0-01-01 2A2A 0502 2054 -> CS = 0x54
    assert ford_abt_checksum("7D0", "01", "01", bytes.fromhex("2A2A050220")) == 0x54
    abt_path = tmp_path / "bcm.abt"
    abt_path.write_text("[APIM]\n7D0-01-01 2A2A 0502 2054\n", encoding="utf-8")
    parsed_abt = parse_abt_file(abt_path)
    assert parsed_abt["all_checksums_ok"] is True and parsed_abt["blocks"][0]["data_hex"] == "2A 2A 05 02 20"

    # Byte/Bit matrix + toggle + diff
    orig = bytes.fromhex("07 48 00 19")
    updated = toggle_bit(orig, 1, 0, True)  # Byte 01 Bit 0: 0x48 -> 0x49
    assert updated == bytes.fromhex("07 49 00 19")
    matrix = byte_bit_matrix(updated, {(1, 0): ("وميض", "Unlock flash")})
    assert matrix[1]["hex"] == "49" and matrix[1]["bits"][7]["enabled"] is True
    diffs = diff_bytes(orig, updated)
    assert len(diffs) == 1 and diffs[0]["byte"] == 1 and diffs[0]["changed_bits"][0]["bit"] == 0

    # Auto backup snapshots
    bdir = tmp_path / "backups"
    snap = save_backup_snapshot(
        bdir, module_id="BCM", tx_id="726", rx_id="72E", software_version="SIM-BCM-SW-3.0",
        did=0xDE00, original_bytes=orig, requested_bytes=updated, capability_id="sim_bcm_long_coding", origin="uds_simulator",
    )
    assert snap.is_file()
    snaps = list_backup_snapshots(bdir)
    assert len(snaps) == 1 and snaps[0]["original_hex"] == "07 48 00 19"

    # 0x19 ReadDTC + 0x14 ClearDTC + 0x27 SecurityAccess (seed/key + 0x35 + 0x36) + 0x11 ECUReset
    assert decode_dtc_bytes(bytes.fromhex("042000")) == "P0420"
    ecu = SimulatedEcuState(
        module_id="BCM", tx_id="726", rx_id="72E",
        dids={0xF195: b"SIM-BCM", 0xDE00: b"\x07\x48\x00\x19"},
        requires_security_dids={0xDE00},
        dtcs=[(bytes.fromhex("042000"), 0x09)],
    )
    sim = SimulatedUdsTransport([ecu])
    probe = probe_uds_adapter(sim)
    assert probe["voltage_ok"] is True and probe["voltage_v"] == 12.6

    with UdsClient(sim) as client:
        client.target("726", "72E")
        dtcs = client.read_dtc_info()
        assert len(dtcs) == 1 and dtcs[0]["code"] == "P0420" and dtcs[0]["active"] is True
        client.clear_dtcs()
        assert client.read_dtc_info() == []

        client.diagnostic_session(0x03)
        seed = client.security_access_seed(0x01)
        with pytest.raises(UdsNegativeResponse) as wrong_key:
            client.security_access_key(0x01, b"\x00\x00\x00\x00")
        assert wrong_key.value.nrc == 0x35
        client.security_access_key(0x01, _sim_compute_test_key(seed))
        client.write_did(0xDE00, b"\x07\x49\x00\x19")
        assert client.read_did(0xDE00) == b"\x07\x49\x00\x19"
        client.ecu_reset(0x02)
        assert ecu.reset_count == 1 and ecu.active_session == 0x01 and ecu.unlocked is False


def test_elm327_clone_detection_and_low_voltage_gate(tmp_path):
    class _LowVoltCloneSerial(_FakeSerial):
        def write(self, data: bytes) -> int:
            cmd = data.decode("ascii").strip().upper()
            if cmd == "ATI":
                self._buf = b"ELM327 v2.1\r\n>"
                return len(data)
            if cmd in ("AT@1", "STI"):
                self._buf = b"?\r\n>"
                return len(data)
            if cmd == "ATRV":
                self._buf = b"11.2V\r\n>"
                return len(data)
            return super().write(data)

    transport = Elm327Transport("COM9", serial_factory=_LowVoltCloneSerial)
    from app.personal.uds_client import probe_uds_adapter

    probe = probe_uds_adapter(transport)
    assert probe["clone_suspect"] is True
    assert probe["voltage_v"] == 11.2 and probe["voltage_ok"] is False

    real_spec = CapabilitySpec(
        id="real_low_volt_test", kind="coding", title_ar="x", title_en="x",
        module_id="ECM", tx_id="7E0", rx_id="7E8", software_version="V10",
        session_type=0x03, identifier=0xF195, options={"a": b"V11"},
        source="verified-test", simulation_only=False,
    )
    with pytest.raises(ValueError, match="11.2V"):
        prepare_uds_action(transport, real_spec, "a", is_live_hardware=True)


def test_coding_page_uds_tab_end_to_end(qapp, tmp_path, qtbot, isolated_home):
    from PySide6.QtCore import Qt

    from app.i18n import lang, set_lang
    from app.pages.personal_coding import CodingPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository

    prev = lang()
    set_lang("ar")
    try:
        st = AppState(Repository(connect(tmp_path / "app.db")))
        page = CodingPage(st)
        qtbot.addWidget(page)
        assert page.tabs.count() == 3
        uds = page.uds_widget
        probe = uds.probe_connection()
        assert probe is not None and probe["voltage_ok"] is True

        inv = uds.scan_ecus()
        assert inv is not None and uds.cap_box.count() == 4
        assert uds.ecu_table.rowCount() == len(inv["modules"])

        # Switch to Expert Mode, select BCM long coding, toggle a bit, preview diff, confirm + auto backup + restore
        uds.mode_toggle.setChecked(True)
        bcm_idx = next(i for i in range(uds.cap_box.count()) if uds.cap_box.itemData(i).id == "sim_bcm_long_coding")
        uds.cap_box.setCurrentIndex(bcm_idx)
        assert uds.bit_table.rowCount() == 4
        # Toggle Byte 01 Bit 0 (column 3 + (7 - 0) = 10)
        item = uds.bit_table.item(1, 10)
        item.setCheckState(Qt.Checked)
        assert "49" in uds.hex_input.text()

        prep = uds.prepare_action()
        assert prep is not None and uds.apply_btn.isEnabled()
        assert prep.byte_diff and prep.byte_diff[0]["byte"] == 1

        res = uds.confirm_action()
        assert res is not None and res["readback_ok"] and res["ecu_reset_done"] is True
        assert res["backup_path"] is not None
        assert uds.restore_btn.isEnabled()
        assert "2E" in uds.trace_view.toPlainText()
        assert "BCM" in uds.backups_view.toPlainText()

        restored = uds.restore_action()
        assert restored is not None and restored["readback_ok"]

        # Read-only live DID reader loads bytes into matrix
        idx_bcm_reader = next(i for i in range(uds.read_did_ecu.count()) if uds.read_did_ecu.itemText(i).startswith("BCM "))
        uds.read_did_ecu.setCurrentIndex(idx_bcm_reader)
        uds.did_input.setText("DE00")
        assert uds.read_live_did() == b"\x07\x48\x00\x19"

        # Read-only DID sweep discovers Ford/Simulator DE00
        ford_idx = next(i for i in range(uds.sweep_preset_box.count()) if uds.sweep_preset_box.itemData(i)["id"] == "ford_apim_direct_config")
        uds.sweep_preset_box.setCurrentIndex(ford_idx)
        hits = uds.run_did_sweep()
        assert any(h["did"] == "0xDE00" for h in hits)

        # Manual/auto 0x27 Seed-Key challenge-response flow on IBU
        ibu_idx = next(i for i in range(uds.read_did_ecu.count()) if uds.read_did_ecu.itemText(i).startswith("IBU "))
        uds.read_did_ecu.setCurrentIndex(ibu_idx)
        seed = uds.request_security_seed()
        assert seed is not None and uds.send_security_key() is True
    finally:
        set_lang(prev)


def test_mit_security_providers_coding_packs_and_unlocked_execution(tmp_path, qapp, qtbot, isolated_home):
    import json

    from app.pages.personal_coding import CodingPage
    from app.personal.coding_packs import export_pack_template
    from app.personal.security_providers import Sa2SeedKey, compute_key, parse_unlockecu_db
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository

    # 1. MIT DaimlerStandardSecurityAlgo & XorAlgo & ArrayReverseAlgo math
    seed8 = bytes.fromhex("0000000100000002")
    k_bytes = bytes.fromhex("A891859C")
    expected_d = (
        ((1103515245 * 1 + 12345) ^ (1103515245 * 2 + 12345) ^ int.from_bytes(k_bytes, "big")) & 0xFFFFFFFF
    ).to_bytes(4, "big")
    assert compute_key("DaimlerStandardSecurityAlgo", seed8, 0x0B, {"K": "A891859C"}) == expected_d
    assert compute_key("XorAlgo", b"\xAA\x55", 1, {"K": "FF00"}) == b"\x55\x55"
    assert compute_key("ArrayReverseAlgo", b"\x01\x02\x03\x04", 1) == b"\x04\x03\x02\x01"

    # 2. MIT bri3d/sa2_seed_key bytecode VM (FOR 2 -> RSL -> EOR 0x11223344 -> NEXT -> FINISH)
    tape = bytes.fromhex("68 02 81 87 11 22 33 44 49 4C")
    vm_out = Sa2SeedKey(tape, 0x00000001).execute()
    step1 = ((1 << 1) & 0xFFFFFFFF) ^ 0x11223344
    step2 = (((step1 << 1) | (1 if step1 & 0x80000000 else 0)) & 0xFFFFFFFF) ^ 0x11223344
    assert vm_out == step2
    assert compute_key("VolkswagenSA2", bytes.fromhex("00000001"), 1, {"InstructionTape": tape.hex()}) == step2.to_bytes(4, "big")

    # 3. Import UnlockECU db.json + verified Coding Pack JSON into UI and unlock+write protected ECU
    db_file = tmp_path / "db.json"
    db_file.write_text(json.dumps([
        {
            "EcuName": "IBU",
            "Aliases": ["SIM-BODY-IBU"],
            "AccessLevel": 1,
            "SeedLength": 4,
            "KeyLength": 4,
            "Provider": "XorAlgo",
            "Parameters": [{"Key": "K", "Value": "AA551234", "DataType": "ByteArray"}],
        }
    ]), encoding="utf-8")
    assert len(parse_unlockecu_db(json.loads(db_file.read_text(encoding="utf-8")))) == 1

    pack_file = tmp_path / "real_pack.json"
    pack_file.write_text(json.dumps({
        "schema": "autoguard_coding_pack_v1",
        "name": "Verified IBU Security Pack",
        "source": "test-verified-pack",
        "license": "MIT",
        "capabilities": [
            {
                "id": "pack_ibu_secured_write",
                "kind": "coding",
                "title_ar": "كتابة IBU محمية بـ 0x27",
                "title_en": "Secured 0x27 IBU write",
                "module_id": "IBU",
                "tx_id": "7A0",
                "rx_id": "7A8",
                "software_version": "*",
                "session_type": "0x03",
                "identifier": "0x0101",
                "options": {"off": "00", "on": "01"},
                "requires_security_access": True,
                "security_level": "0x01",
                "security_ecu_name": "IBU",
                "hardware_verified": True,
                "simulation_only": False,
            }
        ],
    }), encoding="utf-8")

    tpl = export_pack_template(tmp_path / "tpl.json")
    assert tpl.is_file()

    st = AppState(Repository(connect(tmp_path / "app.db")))
    page = CodingPage(st)
    qtbot.addWidget(page)
    uds = page.uds_widget
    # Replace simulated transport with one requiring 0x27 security on IBU 0x0101
    uds._sim_transport = SimulatedUdsTransport([
        SimulatedEcuState(
            module_id="IBU", tx_id="7A0", rx_id="7A8",
            dids={0xF195: b"PROD-IBU-SW", 0x0101: b"\x00"},
            requires_security_dids={0x0101},
        )
    ])
    assert uds.import_unlockecu_file(db_file) is True
    assert uds.import_pack_file(pack_file) is True
    inv = uds.scan_ecus()
    assert inv is not None and uds.cap_box.count() == 1
    assert uds.cap_box.itemData(0).id == "pack_ibu_secured_write"

    opt_on = next(i for i in range(uds.opt_box.count()) if uds.opt_box.itemData(i) == "on")
    uds.opt_box.setCurrentIndex(opt_on)
    prep = uds.prepare_action()
    assert prep is not None and prep.security_provider_used == "XorAlgo"
    res = uds.confirm_action()
    assert res is not None and res["readback_ok"] is True and res["after_hex"] == "01"
    restored = uds.restore_action()
    assert restored is not None and restored["restored_hex"] == "00" and restored["readback_ok"] is True

def test_unreviewed_pack_cannot_grant_live_access(tmp_path):
    import json

    from app.personal.coding_packs import export_pack_template, parse_coding_pack

    raw = json.loads(export_pack_template(tmp_path / "example.json").read_text(encoding="utf-8"))
    entry = raw["capabilities"][0]
    assert entry["simulation_only"] and not entry["hardware_verified"]
    entry.update(hardware_verified=True, simulation_only=False)
    _, capabilities = parse_coding_pack(raw)
    assert all(spec.simulation_only for spec in capabilities)


def test_live_adapter_rejects_changes_before_serial_io():
    from unittest.mock import Mock
    transport = Elm327Transport("unused")
    serial = Mock()
    transport._ser = serial
    with pytest.raises(UdsTransportError):
        transport.transceive(bytes([0x2E]))
    serial.write.assert_not_called()


def test_switching_connection_discards_restore_and_inventory(qapp, tmp_path, qtbot):
    from app.pages.personal_coding import UdsCodingWidget

    widget = UdsCodingWidget(log_path=tmp_path / "audit.db")
    qtbot.addWidget(widget)
    widget.scan_ecus()
    assert widget.cap_box.count() > 0
    widget._last_executed = object()
    widget.restore_btn.setEnabled(True)
    widget.port_box.addItem("offline test", "unused")
    widget.port_box.setCurrentIndex(widget.port_box.count() - 1)
    assert widget._last_executed is None and widget._last_inventory is None
    assert not widget.restore_btn.isEnabled() and widget.cap_box.count() == 0
