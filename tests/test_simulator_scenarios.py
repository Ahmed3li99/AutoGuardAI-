"""T10: the simulated adapter covers pending codes, the MIL, a failed scan request and a dropped link.

Everything here runs through the real OBDDataSource code path with a simulated adapter; it proves the
software path, not behaviour on a car (rule 8). Sessions stay labelled synthetic."""
import pytest

from ai.explain import diagnostic_summary, scan_incomplete
from core.data_sources.base import DataSourceError
from core.data_sources.obd_optional import OBDDataSource
from core.data_sources.obd_simulator import SimScenario, simulated_obd_module
from database.connection import connect
from database.repositories import Repository


class _Clock:
    def __init__(self):
        self.t = 1_000.0

    def __call__(self):
        return self.t


def _source(scenario=None):
    clock = _Clock()
    module = simulated_obd_module(clock=clock, scenario=scenario)
    return OBDDataSource(None, enabled=True, obd_module=module, simulated=True, clock=clock), clock


def _poll(source, clock, n):
    for _ in range(n):
        clock.t += 1.0
        source.poll_once()


def test_pending_code_and_lit_mil_reach_the_saved_session(tmp_path):
    source, clock = _source(SimScenario(pending_codes=(("P0171", "System Too Lean (Bank 1)"),), mil=True))
    source.open()
    _poll(source, clock, 3)
    stored = source.read_dtcs()
    scan = source.diagnostic_scan
    assert stored == [] and scan["status"] == "ok"
    assert scan["pending"] == {"status": "ok", "codes": ["P0171"]}
    assert scan["mil"] is True and scan["source"] == "simulated-obd-adapter"
    session = source.read_session()
    assert session.meta.origin.value == "synthetic"
    repo = Repository(connect(tmp_path / "sim.sqlite3"))
    loaded, _ = repo.load_session(repo.save_session(session))
    text = diagnostic_summary(loaded, "en")
    assert "P0171" in text and "MIL" in text.upper()
    assert not scan_incomplete(loaded.meta.diagnostic_scan)


def test_stored_code_with_mil():
    source, _ = _source(SimScenario(stored_codes=(("P0300", "Random Misfire"),), mil=True))
    source.open()
    assert source.read_dtcs() == [("P0300", "Random Misfire")]
    assert source.diagnostic_scan["codes"] == ["P0300"] and source.diagnostic_scan["mil"] is True


def test_a_failed_scan_request_is_not_an_empty_result():
    source, _ = _source(SimScenario(pending_codes=(("P0420", ""),), failing=frozenset({"GET_DTC"})))
    source.open()
    source.read_dtcs()
    scan = source.diagnostic_scan
    assert scan["status"] == "failed" and scan["codes"] == []
    assert scan["pending"] == {"status": "ok", "codes": ["P0420"]}
    assert scan_incomplete(scan)
    assert any(e.startswith("GET_DTC") for e in source.errors)


def test_a_failed_mil_request_leaves_the_lamp_unknown():
    source, _ = _source(SimScenario(mil=True, failing=frozenset({"STATUS"})))
    source.open()
    source.read_dtcs()
    assert source.diagnostic_scan["mil"] is None
    assert any(e.startswith("STATUS") for e in source.errors)


def test_dropped_link_reconnects_and_keeps_time_moving_forward():
    source, clock = _source(SimScenario(drop_after_s=3.0, reconnect=True))
    source.open()
    _poll(source, clock, 6)
    times = [r.t_s for r in source.recorded]
    assert len(times) == 6 and times == sorted(times) and len(set(times)) == 6
    assert any(e.startswith("Reconnected") for e in source.errors)


def test_dropped_link_without_reconnect_fails_and_keeps_what_was_recorded():
    source, clock = _source(SimScenario(drop_after_s=3.0, reconnect=False))
    source.open()
    _poll(source, clock, 3)
    with pytest.raises(DataSourceError, match="reconnect failed"):
        _poll(source, clock, 1)
    session = source.read_session()
    assert len(session.data) == 3 and session.data["rpm"].notna().all()


def test_no_scenario_keeps_the_previous_simulator_answers():
    # the live window and the OBD connector call the simulator without a scenario
    source, clock = _source()
    source.open()
    _poll(source, clock, 2)
    assert source.read_dtcs() == []
    scan = source.diagnostic_scan
    assert scan["status"] == "ok" and scan["pending"]["status"] == "unsupported" and scan["mil"] is None
