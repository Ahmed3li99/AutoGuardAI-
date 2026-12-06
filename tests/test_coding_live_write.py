"""Live coding writes through a fake ELM327: the REV-039 identity and value checks, the adapter's
write permit, one-shot actions, verified backups, and read-back after a failed write.

Each test drives Elm327Transport over a fake serial port whose "car" is the UDS simulator, so the
frames on the wire are the real ones and a car can be swapped on the same port between steps.
"""
from __future__ import annotations

import json
import time

import pytest

from app.personal import coding_executor as executor
from app.personal.coding_executor import (
    CapabilitySpec,
    TargetMismatchError,
    WriteOutcomeError,
    execute_uds_action,
    prepare_uds_action,
    restore_uds_action,
)
from app.personal.uds_client import (
    Elm327Transport,
    LiveWritePermit,
    SimulatedEcuState,
    SimulatedUdsTransport,
    UdsResponsePending,
    UdsTransportError,
    parse_elm_can_lines,
)

PORT = "COM7"
READS = (0x19, 0x22)


def _module(serial: bytes, vin: bytes, software: bytes = b"SW-1", value: bytes = b"\x00") -> SimulatedEcuState:
    return SimulatedEcuState(
        module_id="IBU", tx_id="7A0", rx_id="7A8",
        dids={0xF190: vin, 0xF187: b"95400-TEST", 0xF18C: serial, 0xF195: software, 0x0101: value},
    )


class FakeCar:
    """Modules behind the OBD port; records every UDS request that reached them."""

    def __init__(self, *modules: SimulatedEcuState):
        self.sim = SimulatedUdsTransport(list(modules))
        self.sim.open()
        self.requests: list[bytes] = []
        self.pending_only: set[bytes] = set()  # applied, but answered only with 7F <sid> 78

    def value(self, did: int = 0x0101) -> bytes:
        return self.sim.ecus[("7A0", "7A8")].dids[did]

    def changes(self) -> list[bytes]:
        return [p for p in self.requests if p[0] not in READS]


class FakeElmSerial:
    """Just enough of an ELM327 for Elm327Transport: AT commands and hex UDS requests."""

    def __init__(self, holder: dict, port: str, baudrate: int = 38400, timeout: float = 1.5):
        self.holder = holder
        self.port = port
        self._buf = b""
        self._tx, self._rx = "7E0", "7E8"

    def reset_input_buffer(self) -> None:
        self._buf = b""

    def _answer(self, lines: list[str]) -> None:
        self._buf = ("\r\n".join(lines) + "\r\n>").encode("ascii")

    def write(self, data: bytes) -> int:
        cmd = data.decode("ascii").strip().upper()
        if cmd.startswith("ATSH "):
            self._tx = cmd.split()[1]
            self._answer(["OK"])
        elif cmd.startswith("ATCRA "):
            self._rx = cmd.split()[1]
            self._answer(["OK"])
        elif cmd in ("ATZ", "ATI"):
            self._answer(["ELM327 v1.5"])
        elif cmd == "AT@1":
            self._answer(["OBDII to RS232 Interpreter"])
        elif cmd == "ATRV":
            self._answer(["12.6V"])
        elif cmd == "STI":
            self._answer(["?"])
        elif cmd.startswith("AT"):
            self._answer(["OK"])
        else:
            car: FakeCar = self.holder["car"]
            payload = bytes.fromhex(cmd)
            car.requests.append(payload)
            car.sim.set_target(self._tx, self._rx)
            try:
                resp = car.sim.transceive(payload)
            except UdsTransportError:
                self._answer(["NO DATA"])
                return len(data)
            if payload in car.pending_only:
                self._answer([f"{self._rx} 03 7F {payload[0]:02X} 78"])
            else:
                self._answer(car.sim._encode_elm_lines(self._rx, resp))
        return len(data)

    def read(self, n: int = 256) -> bytes:
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def close(self) -> None:
        pass


@pytest.fixture
def garage():
    """One port; the car behind it can be swapped. ``garage.line()`` is a fresh adapter, as in the UI."""

    class Garage:
        def __init__(self) -> None:
            self.car_a = FakeCar(_module(b"SN-A", b"TESTCAR0000000001"))
            self.car_b = FakeCar(_module(b"SN-B", b"TESTCAR0000000002"))
            self.holder = {"car": self.car_a}

        def line(self) -> Elm327Transport:
            return Elm327Transport(PORT, serial_factory=lambda port, **kw: FakeElmSerial(self.holder, port, **kw))

    return Garage()


def _spec(**overrides) -> CapabilitySpec:
    fields = {
        "id": "live_welcome", "kind": "coding", "title_ar": "ترحيب", "title_en": "Welcome",
        "module_id": "IBU", "tx_id": "7A0", "rx_id": "7A8", "software_version": "SW-1",
        "session_type": 0x03, "identifier": 0x0101, "options": {"on": b"\x01"},
        "source": "test pack", "simulation_only": False,
    }
    fields.update(overrides)
    return CapabilitySpec(**fields)


def test_pending_frames_are_dropped_and_pending_alone_is_its_own_error():
    assert parse_elm_can_lines(["7A8 03 7F 2E 78", "7A8 03 6E 01 01"], "7A8") == b"\x6E\x01\x01"
    with pytest.raises(UdsResponsePending):
        parse_elm_can_lines(["7A8 03 7F 2E 78"], "7A8")


def test_adapter_sends_a_change_only_inside_a_matching_permit(garage):
    line = garage.line()
    line.open()
    try:
        line.set_target("7A0", "7A8")
        write = bytes.fromhex("2E010101")
        with pytest.raises(UdsTransportError):
            line.transceive(write)
        assert garage.car_a.changes() == []

        line.write_permit = LiveWritePermit(
            port=PORT, tx_id="7A0", rx_id="7A8", frames=frozenset({bytes.fromhex("1003"), write}),
            expires_at=time.monotonic() + 30,
        )
        line.transceive(bytes.fromhex("1003"))
        assert line.transceive(write)[0] == 0x6E
        for refused in (write, bytes.fromhex("2E010102"), bytes.fromhex("2E0101010203040506")):
            with pytest.raises(UdsTransportError):
                line.transceive(refused)
        assert garage.car_a.changes() == [bytes.fromhex("1003"), write]

        for other in ({"port": "COM9"}, {"tx_id": "7E0", "rx_id": "7E8"}, {"expires_at": time.monotonic() - 1}):
            permit = {"port": PORT, "tx_id": "7A0", "rx_id": "7A8", "frames": frozenset({bytes.fromhex("1003")}),
                      "expires_at": time.monotonic() + 30}
            permit.update(other)
            line.write_permit = LiveWritePermit(**permit)
            with pytest.raises(UdsTransportError):
                line.transceive(bytes.fromhex("1003"))
        assert len(garage.car_a.changes()) == 2
    finally:
        line.close()


def test_execute_refuses_another_car_on_the_same_port_and_sends_it_nothing(garage, tmp_path):
    """REV-039: the second connector receives no operation; only reads reach it."""
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    garage.holder["car"] = garage.car_b
    with pytest.raises(TargetMismatchError):
        execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert garage.car_b.changes() == [] and garage.car_b.value() == b"\x00"
    assert list(tmp_path.glob("*.json")) == []
    assert not prep.attempted

    garage.holder["car"] = garage.car_a
    res = execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert (res["write_status"], res["readback_ok"], garage.car_a.value()) == ("ok", True, b"\x01")


def test_restore_refuses_another_car_and_works_on_the_right_one_later(garage, tmp_path):
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)

    garage.holder["car"] = garage.car_b
    with pytest.raises(TargetMismatchError):
        restore_uds_action(garage.line(), prep)
    assert garage.car_b.changes() == [] and garage.car_b.value() == b"\x00"

    garage.holder["car"] = garage.car_a
    prep.prepared_at -= 3600  # an hour after the preview: the restore checks a fresh read instead
    res = restore_uds_action(garage.line(), prep)
    assert (res["write_status"], res["readback_ok"], garage.car_a.value()) == ("ok", True, b"\x00")


def test_execute_refuses_when_the_value_moved_since_the_preview(garage, tmp_path):
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    garage.car_a.sim.ecus[("7A0", "7A8")].dids[0x0101] = b"\x05"
    with pytest.raises(TargetMismatchError, match="القيمة"):
        execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert garage.car_a.changes() == []


def test_a_prepared_action_runs_once(garage, tmp_path):
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    with pytest.raises(ValueError, match="اتبعت قبل كده"):
        execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert [p for p in garage.car_a.changes() if p[0] == 0x2E] == [bytes.fromhex("2E010101")]


def test_live_write_needs_a_backup_that_reads_back_and_holds_no_raw_identity(garage, tmp_path):
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    with pytest.raises(ValueError, match="نسخ احتياطية"):
        execute_uds_action(garage.line(), prep, prep.token)
    assert garage.car_a.changes() == [] and not prep.attempted

    res = execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    text = (tmp_path / res["backup_path"].split("\\")[-1].split("/")[-1]).read_text(encoding="utf-8")
    saved = json.loads(text)
    assert saved["original_hex"] == "00" and len(saved["identity_fingerprint"]) == 16
    assert "TESTCAR" not in text and "SN-A" not in text


def test_unanswered_write_is_read_back_and_never_resent(garage, tmp_path, monkeypatch):
    monkeypatch.setattr(executor, "SETTLE_WAIT_S", 0.0)
    garage.car_a.pending_only.add(bytes.fromhex("2E010101"))
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    with pytest.raises(WriteOutcomeError) as caught:
        execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    result = caught.value.result
    assert caught.value.module_changed is True
    assert (result["write_status"], result["readback_status"], result["readback_hex"]) == ("ok", "ok", "01")
    assert [p for p in garage.car_a.changes() if p[0] == 0x2E] == [bytes.fromhex("2E010101")]


def test_refused_write_reads_back_the_original(tmp_path, monkeypatch):
    monkeypatch.setattr(executor, "SETTLE_WAIT_S", 0.0)
    locked = _module(b"SN-A", b"TESTCAR0000000001")
    locked.requires_security_dids = {0x0101}
    sim = SimulatedUdsTransport([locked])
    prep = prepare_uds_action(sim, _spec(), "on", is_live_hardware=True)
    with pytest.raises(WriteOutcomeError, match="0x33") as caught:
        execute_uds_action(sim, prep, prep.token, backup_dir=tmp_path)
    assert caught.value.module_changed is False
    assert (caught.value.result["write_status"], caught.value.result["readback_hex"]) == ("failed", "00")


def test_unknown_state_when_nothing_can_be_read_after_the_error(tmp_path, monkeypatch):
    from app.personal.uds_client import UdsClient

    monkeypatch.setattr(executor, "SETTLE_WAIT_S", 0.0)
    sim = SimulatedUdsTransport([_module(b"SN-A", b"TESTCAR0000000001")])
    prep = prepare_uds_action(sim, _spec(), "on", is_live_hardware=True)

    def drop(*_a):
        raise UdsTransportError("bus drop")

    real_write = UdsClient.write_did

    def write_then_lose_the_bus(self, did, data):
        monkeypatch.setattr(UdsClient, "read_did", drop)
        real_write(self, did, data)
        raise UdsTransportError("bus drop")

    monkeypatch.setattr(UdsClient, "write_did", write_then_lose_the_bus)
    with pytest.raises(WriteOutcomeError) as caught:
        execute_uds_action(sim, prep, prep.token, backup_dir=tmp_path)
    assert caught.value.module_changed is None
    assert caught.value.result["write_status"] == "interrupted"


def test_real_car_takes_only_coding_for_its_own_software_version(garage):
    with pytest.raises(ValueError, match="التكويد الدائم بس"):
        prepare_uds_action(garage.line(), _spec(kind="actuator", identifier=0x5001, options={"activate": b"\x01"}),
                           "activate", is_live_hardware=True)
    with pytest.raises(TargetMismatchError, match="SW-1"):
        prepare_uds_action(garage.line(), _spec(software_version="SW-2"), "on", is_live_hardware=True)
    assert garage.car_a.changes() == []


def _plain_module(value: bytes = b"\x00") -> SimulatedEcuState:
    """A module that names its part and software but no VIN or serial: two of them cannot be told apart."""
    return SimulatedEcuState(module_id="IBU", tx_id="7A0", rx_id="7A8",
                             dids={0xF187: b"95400-TEST", 0xF195: b"SW-1", 0x0101: value})


def _engine(vin: bytes) -> SimulatedEcuState:
    return SimulatedEcuState(module_id="ECM", tx_id="7E0", rx_id="7E8", dids={0xF190: vin})


def test_a_module_that_cannot_be_told_apart_is_refused_on_a_real_car(garage):
    """Codex (REV-039): equal software and value do not tell two units apart; with no VIN or serial from the
    module or the engine module, nothing may be changed."""
    garage.holder["car"] = car = FakeCar(_plain_module())
    with pytest.raises(TargetMismatchError, match="رقم يميزها"):
        prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    assert car.changes() == []


@pytest.mark.parametrize("vin", [b"AB", b"AB" + b"\x00" * 15, b"TESTCAR000000001", b"TESTCAR00000000012",
                                 b"TESTVIN0000000001", b"testcar0000000001", b"TESTCAR-000000001"])
def test_a_vin_that_is_not_a_17_character_iso_vin_does_not_identify_a_module(garage, vin):
    """Codex (REV-039, MSG-037): a two-character VIN with a matching software version was accepted. A VIN from
    the module or from the engine module must be 17 ISO 3779 characters (no I, O or Q); anything else is
    refused at the preview, with nothing sent."""
    module = _plain_module()
    module.dids[0xF190] = vin
    garage.holder["car"] = car = FakeCar(module, _engine(vin))
    with pytest.raises(TargetMismatchError, match="رقم يميزها"):
        prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    assert car.changes() == []


def test_a_real_shaped_vin_with_repeated_digits_still_identifies_the_car(garage, tmp_path):
    """Zeros and repeated characters are normal inside a VIN; only the shape is checked, not the check digit."""
    garage.holder["car"] = car = FakeCar(_plain_module(), _engine(b"KMHAA00000A000000"))
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    res = execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert (res["write_status"], res["readback_ok"], car.value()) == ("ok", True, b"\x01")


def test_a_short_serial_number_does_not_identify_a_module(garage):
    module = _plain_module()
    module.dids[0xF18C] = b"A1"
    garage.holder["car"] = car = FakeCar(module)
    with pytest.raises(TargetMismatchError, match="رقم يميزها"):
        prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    assert car.changes() == []


def test_twin_modules_are_told_apart_by_the_cars_vin(garage, tmp_path):
    car_a = FakeCar(_plain_module(), _engine(b"TESTCAR0000000001"))
    car_b = FakeCar(_plain_module(), _engine(b"TESTCAR0000000002"))
    garage.holder["car"] = car_a
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)

    garage.holder["car"] = car_b                                   # same port, same part, software and value
    with pytest.raises(TargetMismatchError):
        execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert car_b.changes() == [] and car_b.value() == b"\x00"

    garage.holder["car"] = car_a
    res = execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    assert (res["write_status"], res["readback_ok"], car_a.value()) == ("ok", True, b"\x01")


def test_restoring_an_untouched_module_sends_nothing(garage):
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    res = restore_uds_action(garage.line(), prep)
    assert (res["write_status"], res["readback_ok"]) == ("not_needed", True)
    assert garage.car_a.changes() == []


def _write_pack(path, *, version="SW-1", kind="coding", value="01"):
    option = "activate" if kind == "actuator" else "on"
    path.write_text(json.dumps({
        "schema": "autoguard_coding_pack_v1", "name": "test pack", "source": "test source", "license": "test only",
        "capabilities": [{
            "id": "welcome", "kind": kind, "title_ar": "ترحيب", "title_en": "Welcome",
            "module_id": "IBU", "tx_id": "7A0", "rx_id": "7A8", "software_version": version,
            "session_type": "03", "identifier": "0101", "options": {option: value},
        }],
    }), encoding="utf-8")
    return path


def _installed(tmp_path, name, **pack):
    from app.personal.coding_packs import install_coding_pack, load_installed_packs

    folder = tmp_path / f"packs_{name}"
    install_coding_pack(_write_pack(tmp_path / f"{name}.json", **pack), folder)
    [spec] = load_installed_packs(folder)
    return spec


def test_a_pack_function_reaches_the_car_only_through_an_exact_approval(tmp_path):
    from app.personal.coding_packs import approve_for_live, live_capabilities, load_live_approvals

    spec = _installed(tmp_path, "p")
    assert spec.simulation_only and len(spec.pack_sha256) == 64
    approvals = tmp_path / "approvals.json"
    assert live_capabilities([spec], load_live_approvals(approvals)) == []

    approve_for_live(approvals, spec, approved_by="owner", evidence="test")
    approve_for_live(approvals, spec, approved_by="owner", evidence="again")
    entries = load_live_approvals(approvals)
    assert len(entries) == 1 and entries[0]["options"] == {"on": "01"}
    [live] = live_capabilities([spec], entries)
    assert not live.simulation_only and live.id == spec.id

    # An edited pack is a different file, so the approval does not carry over to it.
    assert live_capabilities([_installed(tmp_path, "edited", value="02")], entries) == []

    with pytest.raises(ValueError):
        approve_for_live(approvals, spec, approved_by="gemini", evidence="x")
    with pytest.raises(ValueError, match="إصدار"):
        approve_for_live(approvals, _installed(tmp_path, "wild", version="*"), approved_by="owner", evidence="x")
    with pytest.raises(ValueError, match="التكويد الدائم"):
        approve_for_live(approvals, _installed(tmp_path, "act", kind="actuator"), approved_by="owner", evidence="x")
    assert len(load_live_approvals(approvals)) == 1


def test_coding_page_writes_to_the_car_only_after_the_owner_approves(qapp, qtbot, tmp_path, monkeypatch, garage,
                                                                      isolated_home):
    from app.pages import personal_coding
    from app.pages.personal_coding import UdsCodingWidget

    monkeypatch.setattr(personal_coding, "list_serial_ports", list)
    monkeypatch.setattr(personal_coding, "Elm327Transport", lambda port: garage.line())
    widget = UdsCodingWidget(log_path=tmp_path / "log.db", backup_dir=tmp_path / "backups", packs_dir=tmp_path / "packs")
    qtbot.addWidget(widget)
    answers: list[bool] = []
    monkeypatch.setattr(widget, "_ask_yes", lambda title, text: answers.pop(0))
    assert widget.import_pack_file(_write_pack(tmp_path / "p.json"))
    widget.port_box.addItem("car", PORT)
    widget.port_box.setCurrentIndex(widget.port_box.count() - 1)

    assert widget.scan_ecus() is not None
    assert widget.cap_box.count() == 0 and widget.approve_btn.isEnabled()
    assert widget.prepare_action() is None

    answers.append(True)
    assert widget.approve_for_car() is not None
    assert widget.cap_box.count() == 1 and widget.prepare_btn.isEnabled()

    assert widget.prepare_action() is not None
    answers.append(False)
    assert widget.confirm_action() is None
    assert garage.car_a.changes() == [] and garage.car_a.value() == b"\x00"

    answers.append(True)
    res = widget.confirm_action()
    assert res is not None and res["readback_ok"] and garage.car_a.value() == b"\x01"
    assert widget.restore_btn.isEnabled()
    restored = widget.restore_action()
    assert restored is not None and restored["readback_ok"] is True and garage.car_a.value() == b"\x00"
    assert answers == []


def test_a_blank_or_padded_identity_is_refused_before_any_change(garage, tmp_path):
    """Codex (REV-039, 4 Dec): an empty VIN or one padded with zeros tells nothing apart."""
    for vin, serial in ((b"\x00" * 17, b""), (b"0" * 17, b"\xff\xff\xff\xff"), (b"", b"   ")):
        car = FakeCar(SimulatedEcuState(module_id="IBU", tx_id="7A0", rx_id="7A8",
                                        dids={0xF190: vin, 0xF18C: serial, 0xF195: b"SW-1", 0x0101: b"\x00"}))
        garage.holder["car"] = car
        with pytest.raises(TargetMismatchError, match="رقم يميزها"):
            prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
        assert car.changes() == []

    # A real VIN at the preview, then the module answers with a padded one: execute and restore send nothing.
    garage.holder["car"] = garage.car_a
    prep = prepare_uds_action(garage.line(), _spec(), "on", is_live_hardware=True)
    padded = FakeCar(_module(b"SN-A", b"0" * 17))
    padded.sim.ecus[("7A0", "7A8")].dids.pop(0xF18C)
    garage.holder["car"] = padded
    with pytest.raises(TargetMismatchError):
        execute_uds_action(garage.line(), prep, prep.token, backup_dir=tmp_path)
    with pytest.raises(TargetMismatchError):
        restore_uds_action(garage.line(), prep)
    assert padded.changes() == []
