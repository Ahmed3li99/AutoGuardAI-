"""T17, Live connection (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found.

The dialog is driven through its own slots with made-up adapter answers, so nothing here touches a port
or a car. tests/test_ui_smoke.py runs the simulated adapter end to end."""
from types import SimpleNamespace

import pytest

from core.schema import DataOrigin

INFO = {"port": "COM3", "protocol": "ISO 15765-4", "vin": None, "signals": ["rpm", "speed_kmh"],
        "diagnostic_scan": {"status": "ok", "codes": ["P0300"], "pending": {"status": "ok", "codes": []},
                            "mil": True}}


@pytest.fixture
def live(qapp, tmp_path):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("en")
    dialog = LiveDialog(AppState(Repository(connect(tmp_path / "live.sqlite3"))))
    dialog.source = SimpleNamespace(recorded=[], simulated=True)
    dialog.show()
    qapp.processEvents()
    yield dialog
    dialog._save_after_stop = False
    dialog.recording = False
    dialog.close()
    set_lang(previous)


def _reading(**values):
    from core.data_sources.base import Reading
    return Reading(0.0, values, DataOrigin.SYNTHETIC)


def test_no_record_button_before_the_adapter_is_connected(live):
    assert not live.b_rec.isVisibleTo(live)                             # no recording control before a car
    live._connected(INFO)
    assert live.b_rec.isVisibleTo(live) and live.b_rec.isEnabled()
    live._stopped()
    assert not live.b_rec.isVisibleTo(live)


def test_before_connecting_no_reading_is_called_unsupported(live):
    from app.i18n import tr
    assert not live.cards_box.isVisibleTo(live)                         # support is unknown until connected
    live._connected(INFO)
    assert live.cards_box.isVisibleTo(live)
    assert live.cards["rpm"].value.text() == "—"                        # supported, no value yet
    assert live.cards["coolant_temp_c"].value.text() == tr("na")       # the car said it does not have it


def test_a_reading_without_a_reply_does_not_keep_its_old_value(live):
    live._connected(INFO)
    live._reading(_reading(rpm=900.0, speed_kmh=10.0))
    assert live.cards["rpm"].value.text() == "900"
    live._reading(_reading(speed_kmh=12.0))                            # rpm did not answer this second
    assert live.cards["rpm"].value.text() == "—"
    assert live.cards["rpm"].state_lbl.text() == "No reply"
    assert live.cards["speed_kmh"].value.text() == "12.0"


def test_after_disconnecting_no_value_looks_live(live):
    live._connected(INFO)
    live._reading(_reading(rpm=900.0, speed_kmh=10.0))
    live._stopped()
    for s in ("rpm", "speed_kmh"):
        assert live.cards[s].value.text() == "—" and live.cards[s].state_lbl.text() == "Not connected"


def test_a_lost_connection_keeps_the_scan_result_on_screen(live):
    live._connected(INFO)
    live._fail("Connection lost and reconnect failed: timeout")
    assert "P0300" in live.info_lbl.text() and "On" in live.info_lbl.text()   # codes and lamp stay visible
    assert live.error_lbl.isVisibleTo(live) and "timeout" in live.error_lbl.text()
    from app.i18n import tr
    assert live.error_lbl.text().startswith(tr("error"))               # written, not only coloured


def test_tab_order_and_escape(live, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    live._connected(INFO)
    live.b_disc.setEnabled(True)
    order, w = [], live.b_connect
    for _ in range(80):
        if w in (live.b_connect, live.b_sim, live.b_disc, live.b_rec, live.b_close) and w not in order:
            order.append(w)
        w = w.nextInFocusChain()
    assert order == [live.b_connect, live.b_sim, live.b_disc, live.b_rec, live.b_close]
    live._stopped()
    QTest.keyClick(live, Qt.Key_Escape)
    assert not live.isVisible()


# ---- REV-028: a short recording that ends must not lose the completed code scan -----------------------
class _Clock:
    def __init__(self):
        self.t = 1_000.0

    def __call__(self):
        return self.t


@pytest.mark.parametrize(("readings", "failing", "status", "codes"), [
    (4, frozenset(), "ok", ["P0300"]),                                 # the reviewer's case
    (0, frozenset(), "ok", ["P0300"]),                                 # the link dropped before any reading
    (2, frozenset({"GET_DTC"}), "failed", []),                         # a failed scan stays a failed scan
])
def test_a_short_recording_still_saves_the_scan(qapp, qtbot, tmp_path, readings, failing, status, codes):
    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from core.data_sources.obd_optional import OBDDataSource
    from core.data_sources.obd_simulator import SimScenario, simulated_obd_module
    from database.connection import connect
    from database.repositories import Repository
    clock = _Clock()
    scenario = SimScenario(stored_codes=(("P0300", "Random Misfire"),), mil=True, failing=failing)
    source = OBDDataSource(None, enabled=True, obd_module=simulated_obd_module(clock=clock, scenario=scenario),
                           simulated=True, clock=clock)
    source.open()
    source.read_dtcs()
    db = tmp_path / "live.sqlite3"
    state = AppState(Repository(connect(db)))
    dialog = LiveDialog(state)
    dialog.source, dialog.worker, dialog.recording = source, SimpleNamespace(stop=lambda: None), True
    for _ in range(readings):
        clock.t += 1.0
        source.poll_once()
    dialog._stopped()                                                   # the link dropped
    qtbot.waitUntil(lambda: state.session_id is not None, timeout=10000)
    sid = state.session_id
    dialog.close()
    session, _quality = Repository(connect(db)).load_session(sid)      # reopened after the dialog closed
    scan = session.meta.diagnostic_scan
    assert (scan["status"], scan["codes"], scan["mil"]) == (status, codes, True)
    assert scan["scanned_at"] and scan["source"] == "simulated-obd-adapter"
    assert any("too short" in n.lower() for n in session.meta.notes)   # the sensor shortfall stays visible
    assert state.result is None                                         # no sensor analysis on so few readings


def test_a_short_recording_stopped_by_hand_opens_with_its_scan_and_report(qapp, qtbot, tmp_path):   # REV-028
    from ai.case_result import build_case_result
    from ai.explain import diagnostic_summary
    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from core.data_sources.obd_optional import OBDDataSource
    from core.data_sources.obd_simulator import SimScenario, simulated_obd_module
    from database.connection import connect
    from database.repositories import Repository
    from reporting.pdf_export import build_pdf_report
    clock = _Clock()
    scenario = SimScenario(stored_codes=(("P0300", "Random Misfire"),), mil=True)
    source = OBDDataSource(None, enabled=True, obd_module=simulated_obd_module(clock=clock, scenario=scenario),
                           simulated=True, clock=clock)
    source.open()
    source.read_dtcs()
    db = tmp_path / "live.sqlite3"
    state = AppState(Repository(connect(db)))
    dialog = LiveDialog(state)
    dialog.source, dialog.worker = source, SimpleNamespace(stop=lambda: None)
    dialog.toggle_record()                                              # start
    for _ in range(3):
        clock.t += 1.0
        source.poll_once()
    dialog.toggle_record()                                              # "Stop & analyse" by hand
    dialog._stopped()                                                   # the worker then stops
    qtbot.waitUntil(lambda: state.session_id is not None, timeout=10000)
    sid = state.session_id
    dialog.close()
    later = AppState(Repository(connect(db)))                           # the app opened again
    later.open_saved_session(sid)
    assert later.session.meta.diagnostic_scan["codes"] == ["P0300"] and later.result is None
    assert "P0300" in str(diagnostic_summary(later.session, "en"))
    case = build_case_result(later.findings, later.result, later.session, later.quality)
    assert case.status                                                  # a case result, not an exception
    pdf = build_pdf_report(tmp_path / "short.pdf", later.session, later.quality, later.result, sid, None, "en")
    assert pdf.exists() and pdf.stat().st_size > 0
