"""Learning a setting from the owner's car by reading only (app/personal/setting_learner.py)."""
from __future__ import annotations

import json

import pytest

from app.personal import setting_learner as sl
from app.personal.uds_client import SimulatedEcuState, SimulatedUdsTransport, UdsClient, UdsTransportError

BCM = ("7A0", "7A8")


def _car(auto_lock: int = 0x00) -> SimulatedUdsTransport:
    dids = {0xB00C: bytes([0x12, auto_lock, 0x40]), 0xB00E: b"\x01\x02", 0x0101: b"\x00",
            0xF190: b"TESTVIN0000000001", 0xF18C: b"SN-1"}
    sim = SimulatedUdsTransport([SimulatedEcuState(module_id="BCM", tx_id="7A0", rx_id="7A8", dids=dids)])
    sim.open()
    return sim


def test_a_sweep_reads_only_and_never_touches_identification():
    sim = _car()
    sent = []
    real = sim.transceive
    sim.transceive = lambda p: (sent.append(p), real(p))[1]
    snap = sl.snapshot(UdsClient(sim), *BCM, [0xB00C, 0xB00E, 0xB0FF, 0xF190, 0xF18C])
    assert {p[0] for p in sent} == {0x22}
    assert all(p[1:3] not in (b"\xf1\x90", b"\xf1\x8c") for p in sent)
    assert set(snap.values) == {0xB00C, 0xB00E} and 0xB0FF in snap.refused
    assert "TESTVIN" not in json.dumps(snap.to_json())
    assert all(d not in sl.IDENTIFICATION for d in sl.candidate_dids())


def test_a_setting_changed_from_the_car_screen_is_found_to_the_bit():
    before = sl.snapshot(UdsClient(_car(0x00)), *BCM, sl.candidate_dids())
    after = sl.snapshot(UdsClient(_car(0x04)), *BCM, sl.candidate_dids())   # owner turned auto lock on
    changes = sl.diff(before, after)
    assert sl.is_single_setting(changes)
    (c,) = changes
    assert c["did"] == 0xB00C and c["bytes"] == [{"byte": 1, "before": 0x00, "after": 0x04, "bits": [2]}]
    opt = sl.learned_option("قفل تلقائي", "Auto lock", c, *BCM, "BCM", sl.module_fingerprint(b"SW", b"PN"),
                            "owner: settings > door > auto lock on")
    assert opt["status"] == "learned" and opt["identifier"] == "B00C"
    assert opt["values"] == {"before": "120040", "after": "120440"}


def test_snapshots_round_trip_and_other_modules_are_not_compared(tmp_path):
    snap = sl.snapshot(UdsClient(_car()), *BCM, [0xB00C, 0xB0FF])
    again = sl.Snapshot.from_json(json.loads(json.dumps(snap.to_json())))
    assert again.values == snap.values and again.refused == snap.refused
    other = sl.Snapshot("7E0", "7E8", dict(snap.values))
    with pytest.raises(ValueError):
        sl.diff(snap, other)
    path = sl.save_learned(tmp_path / "learned.json", {"id": "learned_B00C", "status": "learned"})
    sl.save_learned(path, {"id": "learned_B00C", "status": "learned", "title_en": "Auto lock"})
    assert json.loads(path.read_text(encoding="utf-8")) == [
        {"id": "learned_B00C", "status": "learned", "title_en": "Auto lock"}]


def test_a_wide_change_is_not_taken_as_one_setting():
    a = sl.Snapshot(*BCM, {0xB00C: b"\x00\x00", 0xB00E: b"\x01"})
    b = sl.Snapshot(*BCM, {0xB00C: b"\x00\x01", 0xB00E: b"\x02"})
    assert not sl.is_single_setting(sl.diff(a, b))
    with pytest.raises(ValueError):
        sl.candidate_dids([range(0x2000)])


def test_the_coding_screen_learns_a_setting_from_the_simulator(qapp, tmp_path):
    """The three buttons on the coding screen: read, the setting changes on the car, read and compare, save."""
    from app.pages.personal_coding import UdsCodingWidget

    widget = UdsCodingWidget(log_path=tmp_path / "log.db", backup_dir=tmp_path / "backups", packs_dir=tmp_path / "packs")
    try:
        widget.read_did_ecu.setCurrentIndex(widget.read_did_ecu.findText("IBU (7A0/7A8)"))
        assert not widget.learn_after_btn.isEnabled()
        before = widget.learn_before()
        assert before is not None and 0x0101 in before.values and widget.learn_after_btn.isEnabled()
        assert not any(d in sl.IDENTIFICATION for d in before.values)
        widget._sim_transport.ecus[("7A0", "7A8")].dids[0x0101] = b"\x01"   # owner turns welcome light on
        changes = widget.learn_after()
        assert [c["did"] for c in changes] == [0x0101] and widget.learn_save_btn.isEnabled()
        widget.learn_name.setText("إضاءة الترحيب")
        option = widget.learn_save()
        saved = json.loads(widget.learned_path.read_text(encoding="utf-8"))
        assert saved == [option] and option["status"] == "learned" and option["identifier"] == "0101"
        assert option["values"] == {"before": "00", "after": "01"}
        # It became a pack through the normal path: simulation-only until the owner approves it for the car,
        # tied to the module's software version read on the car.
        spec = next(s for s in widget._installed_specs if s.id == "learned_0101")
        assert spec.simulation_only and spec.software_version == "SIM-IBU-SW-2.1"
        assert spec.options == {"before": b"\x00", "after": b"\x01"} and spec.identifier == 0x0101
        assert (spec.tx_id, spec.rx_id) == ("7A0", "7A8")
        # Two values changing at once is not saved as one setting.
        widget.learn_before()
        sim = widget._sim_transport.ecus[("7A0", "7A8")].dids
        sim[0x0101], sim[0x0102] = b"\x00", b"\x01\x04\x00\x03"
        assert len(widget.learn_after()) == 2 and not widget.learn_save_btn.isEnabled()
    finally:
        widget.close()


def test_two_readings_compare_only_on_one_connection_and_one_module_rev076():
    """Codex REV-076: two snapshots with the same addresses were compared with nothing tying them to one
    connection or one module, so a value from another car could pass as the owner's setting."""
    a = sl.Snapshot(*BCM, {0xB00C: b"\x00"}, link="Elm:COM5#1", identity="aaaa")
    for other in (sl.Snapshot(*BCM, {0xB00C: b"\x04"}, link="Elm:COM5#2", identity="aaaa"),     # reconnected
                  sl.Snapshot(*BCM, {0xB00C: b"\x04"}, link="Elm:COM5#1", identity="bbbb"),     # another module
                  sl.Snapshot(*BCM, {0xB00C: b"\x04"})):                                        # loaded from a file
        with pytest.raises(ValueError, match="نفس"):
            sl.diff(a, other)
    assert len(sl.diff(a, sl.Snapshot(*BCM, {0xB00C: b"\x04"}, link="Elm:COM5#1", identity="aaaa"))) == 1
    # The identity is read from the module itself, never the VIN, and stays out of the saved JSON.
    sim = _car()
    sim.ecus[("7A0", "7A8")].dids.update({0xF187: b"PN-1", 0xF195: b"SW-1"})
    sent = []
    real = sim.transceive
    sim.transceive = lambda p: (sent.append(p), real(p))[1]
    ident = sl.module_identity(UdsClient(sim), *BCM)
    assert ident and all(p[1:3] != b"\xf1\x90" for p in sent)
    sim.ecus[("7A0", "7A8")].dids[0xF195] = b"SW-2"
    assert sl.module_identity(UdsClient(sim), *BCM) != ident
    snap = sl.snapshot(UdsClient(sim), *BCM, [0xB00C], link="x", identity=ident)
    assert "link" not in snap.to_json() and "identity" not in snap.to_json()


def test_the_coding_screen_drops_a_first_reading_when_the_connection_or_module_changes_rev076(qapp, tmp_path):
    from app.pages.personal_coding import UdsCodingWidget

    widget = UdsCodingWidget(log_path=tmp_path / "log.db", backup_dir=tmp_path / "backups", packs_dir=tmp_path / "packs")
    try:
        widget.read_did_ecu.setCurrentIndex(widget.read_did_ecu.findText("IBU (7A0/7A8)"))
        dids = widget._sim_transport.ecus[("7A0", "7A8")].dids
        assert widget.learn_before() is not None
        widget._connection_changed()                                   # the owner switched the connection
        assert widget._learn_before is None and not widget.learn_after_btn.isEnabled()
        dids[0x0101] = b"\x01"
        assert widget.learn_after() == []
        assert widget.learn_before() is not None
        dids[0xF18C] = b"ANOTHER-MODULE"                               # another module answered the same address
        dids[0x0101] = b"\x00"
        assert widget.learn_after() == [] and not widget.learn_save_btn.isEnabled()
        assert "نفس الوحدة" in widget.output.toPlainText()
    finally:
        widget.close()


def test_a_module_that_stops_answering_ends_the_sweep_early():
    sim = _car()
    calls = []

    def silent(p):
        calls.append(p)
        raise UdsTransportError("NO DATA")
    sim.transceive = silent
    with pytest.raises(UdsTransportError, match="بطّلت ترد"):
        sl.snapshot(UdsClient(sim), *BCM, sl.candidate_dids())
    assert len(calls) == sl.MAX_SILENT_IN_ROW


def test_a_learned_pack_needs_a_software_version_and_a_learned_option():
    change = {"did": 0xB00C, "before": b"\x12\x00", "after": b"\x12\x04",
              "bytes": [{"byte": 1, "before": 0, "after": 4, "bits": [2]}]}
    opt = sl.learned_option("قفل", "Lock", change, *BCM, "BCM", "f", "owner")
    pack = sl.learned_pack(opt, "SW-1")
    (cap,) = pack["capabilities"]
    assert cap["options"] == {"before": "1200", "after": "1204"} and cap["bit_labels"] == {"1:2": ["قفل", "Lock"]}
    assert cap["simulation_only"] and "owner's car" in pack["source"]
    for bad in ("", "*"):
        with pytest.raises(ValueError):
            sl.learned_pack(opt, bad)
    with pytest.raises(ValueError):
        sl.learned_pack({**opt, "status": "approved"}, "SW-1")
