"""T8b: distance counters and the readings the car may not report, read once at connection.

Everything runs through the real OBDDataSource with the simulated adapter: it proves the software path, not
a car (rule 8). Acceptance on a real car needs a reference recording (T19)."""
import pytest

from core.data_sources.obd_optional import OBDDataSource, decode_odometer
from core.data_sources.obd_simulator import SimScenario, simulated_obd_module
from database.connection import connect
from database.repositories import Repository


class _Clock:
    def __init__(self):
        self.t = 1_000.0

    def __call__(self):
        return self.t


def _source(scenario):
    clock = _Clock()
    source = OBDDataSource(None, enabled=True, obd_module=simulated_obd_module(clock=clock, scenario=scenario),
                           simulated=True, clock=clock)
    source.open()
    return source, clock


def _saved_and_reopened(source, clock, tmp_path):
    clock.t += 1.0
    source.poll_once()
    repo = Repository(connect(tmp_path / "c.sqlite3"))
    sid = repo.save_session(source.read_session())
    session, _ = Repository(connect(tmp_path / "c.sqlite3")).load_session(sid)
    return session


ALL = SimScenario(counters=(("ODOMETER", 123456.7), ("DISTANCE_SINCE_DTC_CLEAR", 850.0), ("DISTANCE_W_MIL", 0.0)))


def test_the_odometer_decoder_reads_pid_a6_in_tenths_of_a_kilometre():
    from types import SimpleNamespace
    data = bytearray([0x41, 0xA6, 0x00, 0x12, 0xD6, 0x87])            # 0x0012D687 = 1234567 -> 123456.7 km
    value = decode_odometer([SimpleNamespace(data=data)])
    assert value.to("kilometer").magnitude == pytest.approx(123456.7)


def test_each_counter_keeps_its_value_unit_meaning_source_and_time(tmp_path):
    source, clock = _source(ALL)
    counters = source.read_counters()
    assert counters["odometer_km"]["status"] == "ok" and counters["odometer_km"]["value"] == pytest.approx(123456.7)
    assert counters["distance_since_codes_cleared_km"]["value"] == 850.0
    assert counters["distance_with_mil_on_km"]["status"] == "ok"
    assert counters["distance_with_mil_on_km"]["value"] == 0.0                   # a reported zero stays a zero
    for c in counters.values():
        if c.get("status") == "ok":
            assert c["unit"] == "km" and c["read_at"] and c["source"] == "simulated-obd-adapter"
    session = _saved_and_reopened(source, clock, tmp_path)
    assert session.meta.vehicle_counters == counters                           # unchanged after save and reopen


def test_unsupported_failed_and_silent_counters_stay_unknown_not_zero():
    scenario = SimScenario(counters=(("DISTANCE_SINCE_DTC_CLEAR", None), ("DISTANCE_W_MIL", 12.0)),
                           failing=frozenset({"DISTANCE_W_MIL"}))
    source, _ = _source(scenario)
    counters = source.read_counters()
    assert (counters["odometer_km"]["status"], counters["odometer_km"]["value"]) == ("unsupported", None)
    assert (counters["distance_since_codes_cleared_km"]["status"],
            counters["distance_since_codes_cleared_km"]["value"]) == ("no_reply", None)
    assert (counters["distance_with_mil_on_km"]["status"], counters["distance_with_mil_on_km"]["value"]) == \
        ("failed", None)


def test_without_a_connection_the_counters_are_not_run():
    source = OBDDataSource(None, enabled=True, obd_module=simulated_obd_module(scenario=ALL), simulated=True)
    counters = source.read_counters()                                           # never opened
    assert {c["status"] for c in counters.values() if c["status"] != "not_standard"} == {"not_run"}


def test_oil_level_and_oil_life_are_never_guessed():
    source, _ = _source(ALL)
    counters = source.read_counters()
    for key in ("engine_oil_level", "engine_oil_life"):
        assert counters[key]["status"] == "not_standard" and counters[key]["value"] is None


@pytest.mark.parametrize("language", ["ar", "en"])
def test_the_summary_names_each_distance_and_never_calls_a_partial_one_the_total(tmp_path, language):
    from ai.explain import counters_summary
    from reporting.pdf_export import build_pdf_report
    source, clock = _source(SimScenario(counters=(("DISTANCE_SINCE_DTC_CLEAR", 850.0),)))   # no odometer
    source.read_counters()
    session = _saved_and_reopened(source, clock, tmp_path)
    lines = counters_summary(session, language).splitlines()
    odometer = next(line for line in lines if line.startswith(("عداد المسافة الكلي", "Odometer")))
    assert "850" not in odometer                                                 # not taken from another counter
    since = next(line for line in lines if "850" in line)
    assert since.startswith(("المسافة من آخر مسح للأكواد", "Distance since codes were cleared"))
    assert since.endswith("UTC")                                                 # the time says its zone
    pdf = build_pdf_report(tmp_path / "r.pdf", session, None, None, None, None, language)
    assert pdf.exists() and pdf.stat().st_size > 0


def test_a_session_from_a_file_says_it_has_no_counters():
    import numpy as np
    import pandas as pd

    from ai.explain import counters_summary
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    s = NormalizedSession(pd.DataFrame({"t_s": np.arange(5.0), "rpm": 800.0}),
                          SessionMetadata("f.csv", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    assert counters_summary(s, "ar") == "العدادات بتتقري من الاتصال المباشر بس؛ الجلسة دي مفيهاش عدادات."


class _BytesConn:
    """Answers by request bytes, as python-OBD would after decoding: the A1-C0 support map, then PID A6."""

    def __init__(self, a6_supported, odometer_reply=True):
        from types import SimpleNamespace
        self.a6, self.reply, self.forced = a6_supported, odometer_reply, []
        self.ns = SimpleNamespace

    def is_connected(self):
        return True

    def supports(self, cmd):
        return False

    def query(self, cmd, force=False):
        self.forced.append((cmd.command, force))
        ns = self.ns
        if cmd.command == b"01A0":
            bits = [False] * 32
            bits[5] = self.a6
            return ns(value={"bits": bits, "cut": False}, is_null=lambda: False, messages=[])   # as _decode_pid_map
        if cmd.command == b"01A6" and self.reply:
            value = cmd.decode([ns(data=bytearray([0x41, 0xA6, 0x00, 0x01, 0xE2, 0x40]), ecu=2)])   # ECU.ENGINE   # 123456 -> 12345.6 km
            return ns(value=value, is_null=lambda: False, messages=[ns(ecu=2)])
        return ns(value=None, is_null=lambda: True, messages=[])


@pytest.mark.parametrize(("a6", "reply", "status", "value"), [
    (True, True, "ok", 12345.6), (False, True, "unsupported", None), (True, False, "no_reply", None)])
def test_a_real_adapter_learns_odometer_support_from_the_car(a6, reply, status, value):
    """python-OBD 0.7.3 has no odometer command: the support map 01A0 decides, then 01A6 is forced."""
    from types import SimpleNamespace

    import obd
    conn = _BytesConn(a6, reply)
    module = SimpleNamespace(commands=SimpleNamespace(), OBDCommand=obd.OBDCommand, ECU=obd.ECU,
                             OBD=lambda port=None, fast=False: conn)
    source = OBDDataSource(None, enabled=True, obd_module=module)
    source._conn = conn
    odometer = source.read_counters()["odometer_km"]
    assert (odometer["status"], odometer["value"]) == (status, pytest.approx(value) if value else None)
    if a6:
        assert (b"01A6", True) in conn.forced                          # forced: outside python-OBD's table


# ---- REV-031 and REV-032: replies through python-OBD's own OBDCommand, which pads short data with zeros ---
class _Msg:
    def __init__(self, data):
        import obd
        self.data, self.ecu = bytearray(data), obd.ECU.ENGINE


class _RealConn:
    """Calls each command on raw messages exactly as python-OBD does after reading the adapter."""

    def __init__(self, pid_map=None, map_fails=False, replies=None):
        self.pid_map, self.map_fails, self.replies = pid_map, map_fails, replies or {}

    def is_connected(self):
        return True

    def supports(self, cmd):
        return cmd.command in (b"0121", b"0131")                         # python-OBD knows these two

    def query(self, cmd, force=False):
        if cmd.command == b"01A0":
            if self.map_fails:
                raise TimeoutError("no answer from the adapter")
            return cmd([_Msg(self.pid_map)] if self.pid_map is not None else [])
        data = self.replies.get(cmd.command)
        return cmd([_Msg(data)] if data is not None else [])


def _real_source(conn):
    from types import SimpleNamespace

    import obd
    source = OBDDataSource(None, enabled=True, obd_module=SimpleNamespace(commands=obd.commands,
                                                                          OBDCommand=obd.OBDCommand, ECU=obd.ECU))
    source._conn = conn
    return source


A6_ON = [0x41, 0xA0, 0x04, 0x00, 0x00, 0x00]                            # sixth bit of the A1-C0 map set


@pytest.mark.parametrize(("reply", "status", "value"), [
    ([0x41, 0xA6], "incomplete", None),                                  # the reviewer's case: no distance bytes
    ([0x41, 0xA6, 0x00, 0x00, 0x00, 0x00], "ok", 0.0),                   # a real zero stays a zero
    ([0x41, 0xA6, 0x00, 0x01, 0xE2, 0x40], "ok", 12345.6)])
def test_a_truncated_odometer_reply_stays_unknown(reply, status, value):  # REV-031
    source = _real_source(_RealConn(pid_map=A6_ON, replies={b"01A6": reply}))
    odometer = source.read_counters()["odometer_km"]
    assert (odometer["status"], odometer["value"]) == (status, value if value is None else pytest.approx(value))


def test_a_truncated_distance_reply_stays_unknown_too():                  # REV-031, the same padding on PID 31
    source = _real_source(_RealConn(pid_map=A6_ON, replies={b"0131": [0x41, 0x31, 0x03], b"0121": [0x41, 0x21, 0, 0]}))
    counters = source.read_counters()
    assert counters["distance_since_codes_cleared_km"]["status"] == "incomplete"
    assert counters["distance_since_codes_cleared_km"]["value"] is None
    assert (counters["distance_with_mil_on_km"]["status"], counters["distance_with_mil_on_km"]["value"]) == ("ok", 0.0)


@pytest.mark.parametrize(("conn", "status"), [
    (_RealConn(pid_map=None), "no_reply"),                               # silence is not "unsupported"
    (_RealConn(map_fails=True), "failed"),
    (_RealConn(pid_map=[0x41, 0xA0, 0x00, 0x00, 0x00, 0x00]), "unsupported"),   # a full map with the bit off
    (_RealConn(pid_map=[0x41, 0xA0, 0x04]), "incomplete"),               # a short map proves nothing
    (_RealConn(pid_map=A6_ON, replies={b"01A6": [0x41, 0xA6, 0, 0, 0x30, 0x39]}), "ok")])
def test_odometer_support_is_only_what_the_map_proves(conn, status):     # REV-032
    assert _real_source(conn).read_counters()["odometer_km"]["status"] == status


def test_an_incomplete_reply_is_written_as_unknown_in_the_summary():
    from ai.explain import counter_lines
    lines = counter_lines({"odometer_km": {"status": "incomplete", "value": None}}, "ar")
    assert lines == ["عداد المسافة الكلي: غير معروف: الرد ناقص"]


# ---- REV-033: several modules answer the same request ------------------------------------------------
class _MultiConn(_RealConn):
    """Each request answered by several modules, in the given order: {request: [(ecu, data), ...]}."""

    def __init__(self, answers):
        super().__init__()
        self.answers = answers

    def query(self, cmd, force=False):
        return cmd([_ModuleMsg(ecu, data) for ecu, data in self.answers.get(cmd.command, [])])


class _ModuleMsg:
    def __init__(self, ecu, data):
        self.data, self.ecu = bytearray(data), ecu


def _ecu(name):
    import obd
    return getattr(obd.ECU, name)


MAP_OFF = [0x41, 0xA0, 0x00, 0x00, 0x00, 0x00]
MAP_ON = [0x41, 0xA0, 0x04, 0x00, 0x00, 0x00]
KM_1000 = [0x41, 0xA6, 0x00, 0x00, 0x27, 0x10]                         # 10000 * 0.1 = 1000.0 km
KM_1200 = [0x41, 0xA6, 0x00, 0x00, 0x2E, 0xE0]                         # 12000 * 0.1 = 1200.0 km


def _odometer(answers):
    return _real_source(_MultiConn(answers)).read_counters()["odometer_km"]


@pytest.mark.parametrize("order", [1, -1])
def test_odometer_support_does_not_depend_on_which_module_answers_first(order):   # the reviewer's case
    maps = [(_ecu("ENGINE"), MAP_OFF), (_ecu("TRANSMISSION"), MAP_ON)][::order]
    odometer = _odometer({b"01A0": maps, b"01A6": [(_ecu("TRANSMISSION"), KM_1000)]})
    assert (odometer["status"], odometer["value"], odometer["module"]) == ("ok", 1000.0, "transmission")


@pytest.mark.parametrize("order", [1, -1])
def test_a_supporting_module_between_two_that_deny_it(order):
    maps = [(_ecu("ENGINE"), MAP_OFF), (_ecu("TRANSMISSION"), MAP_ON), (_ecu("UNKNOWN"), MAP_OFF)][::order]
    assert _odometer({b"01A0": maps, b"01A6": [(_ecu("TRANSMISSION"), KM_1000)]})["status"] == "ok"


@pytest.mark.parametrize("order", [1, -1])
def test_two_modules_with_different_distances_are_both_kept_and_none_is_chosen(order, tmp_path):
    from ai.explain import counters_summary
    from reporting.pdf_export import build_pdf_report
    answers = {b"01A0": [(_ecu("ENGINE"), MAP_ON), (_ecu("TRANSMISSION"), MAP_ON)][::order],
               b"01A6": [(_ecu("ENGINE"), KM_1000), (_ecu("TRANSMISSION"), KM_1200)][::order]}
    source = _real_source(_MultiConn(answers))
    odometer = source.read_counters()["odometer_km"]
    assert odometer["status"] == "conflicting" and odometer["value"] is None
    assert sorted((r["module"], r["value"]) for r in odometer["readings"]) == \
        [("engine", 1000.0), ("transmission", 1200.0)]
    import numpy as np
    import pandas as pd

    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    session = NormalizedSession(pd.DataFrame({"t_s": np.arange(5.0), "rpm": 800.0}),
                                SessionMetadata("obd:auto", DataOrigin.LIVE_OBD, TimeBasis.ABSOLUTE,
                                                vehicle_counters=source.vehicle_counters))
    sid = Repository(connect(tmp_path / "m.sqlite3")).save_session(session)
    reopened, _ = Repository(connect(tmp_path / "m.sqlite3")).load_session(sid)
    line = next(x for x in counters_summary(reopened, "ar").splitlines() if x.startswith("عداد المسافة الكلي"))
    assert "1,000.0" in line and "1,200.0" in line and "المحرك" in line and "الفتيس" in line
    assert build_pdf_report(tmp_path / "m.pdf", reopened, None, None, sid, None, "ar").exists()


def test_two_modules_with_the_same_distance_name_both():
    answers = {b"01A0": [(_ecu("ENGINE"), MAP_ON), (_ecu("TRANSMISSION"), MAP_ON)],
               b"01A6": [(_ecu("ENGINE"), KM_1000), (_ecu("TRANSMISSION"), KM_1000)]}
    odometer = _odometer(answers)
    assert (odometer["status"], odometer["value"]) == ("ok", 1000.0)
    assert odometer["module"] is None and sorted(odometer["modules"]) == ["engine", "transmission"]


# ---- REV-033, reopened: a truncated map next to a complete one -----------------------------------------
MAP_CUT = [0x41, 0xA0]


@pytest.mark.parametrize("order", [1, -1])
def test_a_denying_map_next_to_a_cut_one_leaves_support_unresolved(order):   # the reviewer's case
    maps = [(_ecu("ENGINE"), MAP_OFF), (_ecu("TRANSMISSION"), MAP_CUT)][::order]
    assert _odometer({b"01A0": maps, b"01A6": [(_ecu("ENGINE"), KM_1000)]})["status"] == "incomplete"


@pytest.mark.parametrize("order", [1, -1])
def test_a_confirming_map_next_to_a_cut_one_proves_support(order):
    maps = [(_ecu("ENGINE"), MAP_ON), (_ecu("TRANSMISSION"), MAP_CUT)][::order]
    assert _odometer({b"01A0": maps, b"01A6": [(_ecu("ENGINE"), KM_1000)]})["status"] == "ok"


@pytest.mark.parametrize("order", [1, -1])
def test_a_cut_distance_next_to_a_full_one_is_named_not_dropped(order):
    from ai.explain import counter_lines
    answers = {b"01A0": [(_ecu("ENGINE"), MAP_ON)],
               b"01A6": [(_ecu("ENGINE"), KM_1000), (_ecu("TRANSMISSION"), [0x41, 0xA6, 0x00])][::order]}
    odometer = _odometer(answers)
    assert (odometer["status"], odometer["value"], odometer["incomplete_modules"]) == ("ok", 1000.0, ["transmission"])
    line = counter_lines({"odometer_km": odometer}, "ar")[0]
    assert "رد ناقص من الفتيس" in line
