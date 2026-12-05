"""The owner asks the mechanic while the car is still connected (owner's request, 4 Dec 2026): the mechanic reads
what the open connection has read so far, without stopping or saving the recording, and is told the readings are
live. A fake python-OBD module stands in for the adapter; no port or car is touched."""
from types import SimpleNamespace

import pytest

from core.schema import LIVE_SNAPSHOT_NOTE, DataOrigin

SCAN = {"status": "ok", "codes": ["P0217"], "pending": {"status": "ok", "codes": []}, "mil": True}


@pytest.fixture
def connected():
    """A real-origin OBD source over a fake adapter that answers RPM and coolant temperature, already open.
    It is closed afterwards, so its serial-port lease never blocks a later test."""
    from core.data_sources.obd_optional import READ_ONLY_PIDS, OBDDataSource
    clock = {"now": 100.0}
    values = {"RPM": 850.0, "COOLANT_TEMP": 92.0}

    class Conn:
        def is_connected(self): return True
        def status(self): return "ok"
        def supports(self, c): return c.name in values
        def close(self): pass

        def query(self, c):
            v = values[c.name]
            return SimpleNamespace(is_null=lambda: False,
                                   value=SimpleNamespace(to=lambda u: SimpleNamespace(magnitude=v)))

    mod = SimpleNamespace(OBD=lambda port=None, fast=False: Conn(), scan_serial=list,
                          commands=SimpleNamespace(**{n: SimpleNamespace(name=n) for n in READ_ONLY_PIDS}))
    src = OBDDataSource("COM97", enabled=True, obd_module=mod, clock=lambda: clock["now"])
    src.open()
    src.diagnostic_scan = dict(SCAN)

    def poll(now: float, temp: float) -> None:
        clock["now"], values["COOLANT_TEMP"] = now, temp
        src.poll_once()
    yield src, poll
    src.close()


def test_a_live_snapshot_is_what_was_read_so_far_and_the_connection_goes_on(connected):
    src, poll = connected
    poll(101.0, 92.0)
    poll(102.0, 104.0)
    snap = src.live_snapshot()
    assert snap.meta.origin is DataOrigin.LIVE_OBD and LIVE_SNAPSHOT_NOTE in snap.meta.notes
    assert snap.data["coolant_temp_c"].tolist() == [92.0, 104.0]
    assert snap.meta.diagnostic_scan["codes"] == ["P0217"]
    poll(103.0, 105.0)
    assert len(src.recorded) == 3 and len(snap.data) == 2            # the snapshot stays as it was taken
    assert LIVE_SNAPSHOT_NOTE not in src.read_session().meta.notes    # a saved recording is not called a snapshot


def test_the_mechanic_is_told_the_readings_are_live_and_gets_the_latest_value(connected):
    from ai.mechanic import build_user_message, session_evidence
    src, poll = connected
    poll(101.0, 92.0)
    poll(102.0, 104.0)
    evidence = session_evidence(src.live_snapshot())
    assert evidence["live"] is True and "open connection" in evidence["source"]
    assert evidence["readings"]["coolant_temp_c"] == {"min": 92.0, "max": 104.0, "now": 104.0, "unit": "°C"}
    message = build_user_message("الحرارة بتعلى", None, [("cooling", 0.9)], [], evidence)
    assert "live readings" in message and "now 104.0" in message and "past recording" not in message
    saved = session_evidence(src.read_session())                      # a saved recording keeps its old wording
    assert saved["live"] is False and "now" not in saved["readings"]["coolant_temp_c"]


def test_the_page_asks_with_a_fresh_snapshot_each_time(tmp_path, qtbot):
    from app.pages.mechanic_page import MechanicPage
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    taken, seen = iter(["snapshot 1", "snapshot 2"]), []

    def ask(text, session, **kw):
        seen.append(session)
        return SimpleNamespace(reply="الأسباب المحتملة: مروحة", systems=[("cooling", 0.9)], similar=[],
                               evidence={"connected": False})       # this test is about what the page sends

    page = MechanicPage(AppState(Repository(connect(tmp_path / "m.sqlite3"))), ask=ask, live=lambda: next(taken))
    qtbot.addWidget(page)
    assert page.use_session.isEnabled() and page.use_session.isChecked()
    for question in ("الحرارة بتعلى", "والمروحة مش بتلف"):
        page.text.setPlainText(question)
        page.submit()
        qtbot.waitUntil(lambda: page.ask_btn.isEnabled() and not page.answer.isHidden(), timeout=5000)
    assert seen == ["snapshot 1", "snapshot 2"]
    page.use_session.setChecked(False)
    page.text.setPlainText("سؤال من غير بيانات")
    page.submit()
    qtbot.waitUntil(lambda: len(seen) == 3, timeout=5000)
    assert seen[-1] is None


def test_the_live_screen_offers_the_mechanic_only_once_the_car_answers(qapp, tmp_path, qtbot, connected):
    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    dialog = LiveDialog(AppState(Repository(connect(tmp_path / "live.sqlite3"))))
    qtbot.addWidget(dialog)
    assert dialog.b_mechanic.isHidden() and dialog.live_snapshot() is None
    src, poll = connected
    poll(101.0, 98.0)
    dialog.source = src
    dialog._connected({"port": "COM97", "protocol": "ISO 15765-4", "vin": None, "signals": ["rpm", "coolant_temp_c"],
                       "diagnostic_scan": dict(SCAN)})
    assert not dialog.b_mechanic.isHidden() and dialog.b_mechanic.isEnabled()
    page = dialog.mechanic_page()
    qtbot.addWidget(page)
    assert page.use_session.isChecked() and page._live().meta.diagnostic_scan["codes"] == ["P0217"]
    dialog._stopped()
    assert dialog.b_mechanic.isHidden() and dialog.live_snapshot() is None


def test_partial_sensor_loss_and_recovery_in_prompt(connected):
    from ai.mechanic import build_user_message, session_evidence

    src, poll = connected
    poll(101.0, 92.0)
    poll(102.0, float("nan"))
    evidence = session_evidence(src.live_snapshot())
    coolant = evidence["readings"]["coolant_temp_c"]
    assert "now" not in coolant and coolant["last_value"] == 92
    assert evidence["readings"]["rpm"]["now"] == 850
    message = build_user_message("temperature", None, [], [], evidence)
    assert "current value unavailable; last observed 92.0" in message
    assert f"at t_s={coolant['last_t_s']}" in message
    poll(103.0, 99.0)
    recovered = session_evidence(src.live_snapshot())
    assert recovered["readings"]["coolant_temp_c"]["now"] == 99


def test_rows_counts_and_samples_are_saved_from_one_moment_while_polling(connected):
    """REV-049: a save taken while the reader thread polls holds as many rows as each PID's request count."""
    import threading
    src, poll = connected
    stop, t = threading.Event(), {"now": 200.0}

    def reader():
        for _ in range(3000):                # bounded, so the saves below race a real stream of polls
            if stop.is_set():
                return
            t["now"] += 1.0
            poll(t["now"], 90.0)

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        for _ in range(40):
            session = src.read_session()
            requested = session.meta.coverage["signals"]["rpm"].get("requested")
            assert requested == len(session.data), (requested, len(session.data))
    finally:
        stop.set()
        thread.join()


def test_having_car_data_is_kept_apart_from_being_connected_rev053(connected, tmp_path, qtbot):
    """REV-053: a demo, an imported file and a past recording are never "connected"; only the open connection is.
    The page names each source plainly."""
    from ai.mechanic import session_evidence
    from app.pages.mechanic_page import MechanicPage
    from app.state import AppState
    from core.data_sources.synthetic_demo import SyntheticDemoDataSource
    from database.connection import connect
    from database.repositories import Repository
    src, poll = connected
    poll(101.0, 95.0)
    imported = src.read_session()
    imported.meta.origin = DataOrigin.RECORDED
    cases = {
        "none": (session_evidence(None), False, False),
        "demo": (session_evidence(SyntheticDemoDataSource().read_session()), False, False),
        "imported": (session_evidence(imported), True, False),
        "past": (session_evidence(src.read_session()), True, False),
        "live": (session_evidence(src.live_snapshot()), True, True),
    }
    for name, (ev, has_data, is_connected) in cases.items():
        assert (ev["has_data"], ev["connected"]) == (has_data, is_connected), name

    page = MechanicPage(AppState(Repository(connect(tmp_path / "p.sqlite3"))), ask=lambda *a, **k: None)
    qtbot.addWidget(page)
    for name, expected in (("past", ("تسجيل سابق", "past recording")), ("live", ("الوصلة الشغالة", "open connection")),
                           ("imported", ("مستورد", "imported"))):
        ans = SimpleNamespace(reply="الأسباب المحتملة: x", systems=[("cooling", 0.9)], similar=[],
                              evidence=cases[name][0], urgency="", question="", sources=[], note="", status="ok")
        page._show(ans)
        text = page.note_lbl.text()
        assert any(e in text for e in expected), (name, text)


def test_a_finished_parked_test_reaches_the_mechanic_only_from_the_open_connection(qapp, tmp_path, qtbot, connected):
    """A guided parked test finished on this connection (core/guided_tests.py) goes to the mechanic as a line of
    evidence beside the live readings; the saved recording never carries it."""
    from ai.mechanic import build_user_message, session_evidence
    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from core import guided_tests as g
    from database.connection import connect
    from database.repositories import Repository
    dialog = LiveDialog(AppState(Repository(connect(tmp_path / "live.sqlite3"))))
    qtbot.addWidget(dialog)
    src, poll = connected
    poll(101.0, 90.0)
    dialog.source = src
    dialog._connected({"port": "COM97", "protocol": "ISO 15765-4", "vin": None, "signals": ["rpm", "coolant_temp_c"],
                       "diagnostic_scan": dict(SCAN)})
    run = lambda n, **v: [{"t_s": float(i), **v} for i in range(n)]
    verdict = g.evaluate("charging", {"rest": run(15, control_module_voltage=12.5),
                                      "idle": run(30, rpm=750, control_module_voltage=12.55),
                                      "loads": run(30, rpm=760, control_module_voltage=12.5)})
    assert verdict.status == "problem"
    dialog.guided.results["charging"] = verdict
    evidence = session_evidence(dialog.mechanic_page()._live())
    assert evidence["guided_tests"] == [g.evidence_line(verdict)]
    message = build_user_message("العربية مش بتدور الصبح", None, [("electrical", 0.8)], [], evidence)
    assert f"{g.EVIDENCE_PREFIX} '{g.title('charging')[1]}': Problem found." in message
    assert "parked on this connection" in message
    saved = src.read_session()
    saved.meta.notes.append(g.evidence_line(verdict))                     # even if a line ever reached a saved one,
    assert session_evidence(saved)["guided_tests"] == []                  # only the open connection speaks for it
    assert not any(n.startswith(g.EVIDENCE_PREFIX) for n in src.live_snapshot().meta.notes)
    dialog._stopped()
