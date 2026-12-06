"""Regressions from the first real-car session (Kia Sportage 2021, 2026-12-01, local session 20).

MOCKED: the adapter below replays the shape of what that session recorded. These tests prove the program path,
not that any car answers this way (AGENTS.md rule 8).
"""
from types import SimpleNamespace

import numpy as np
import pandas as pd

from ai.explain import SCAN_SCOPE_EN, scan_incomplete, verdict
from core.data_sources.obd_optional import READ_ONLY_PIDS, OBDDataSource
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


class Q:
    def __init__(self, v):
        self.v = v

    def to(self, unit):
        return SimpleNamespace(magnitude=self.v)


class Resp:
    def __init__(self, value, raw: bytes | None):
        self.value = value
        self.messages = [SimpleNamespace(data=raw)] if raw is not None else []

    def is_null(self):
        return self.value is None


class IdleSportage:
    """Engine idling, car stopped, fuel level PID answering 0 every time (as in session 20)."""

    def __init__(self):
        self.closed = False

    def is_connected(self):
        return not self.closed

    def status(self):
        return "Car Connected"

    def supports(self, cmd):
        return cmd.name in {"RPM", "SPEED", "FUEL_LEVEL"}

    def query(self, cmd):
        return {"RPM": Resp(Q(680.0), b"\x41\x0C\x0A\xA0"),
                "SPEED": Resp(Q(0.0), b"\x41\x0D\x00"),
                "FUEL_LEVEL": Resp(Q(0.0), b"\x41\x2F\x00")}[cmd.name]

    def close(self):
        self.closed = True


def _source():
    commands = SimpleNamespace(**{n: SimpleNamespace(name=n) for n in READ_ONLY_PIDS})
    obd = SimpleNamespace(OBD=lambda port, fast=False: IdleSportage(), commands=commands, scan_serial=lambda: ["COM5"])
    clock = iter(float(t) for t in range(10_000)).__next__
    return OBDDataSource("COM5", enabled=True, obd_module=obd, clock=clock)


def test_coverage_counts_only_the_recorded_part():
    src = _source()
    src.open()
    for _ in range(219):                 # watched before "record" was pressed
        src.poll_once()
    src.begin_recording()
    for _ in range(70):
        src.poll_once()
    session = src.read_session()
    rpm = session.meta.coverage["signals"]["rpm"]
    assert len(session.data) == 70 and rpm["requested"] == rpm["answered"] == 70


def test_raw_reply_is_kept_and_stuck_zero_fuel_is_flagged_not_replaced():
    src = _source()
    src.open()
    src.begin_recording()
    for _ in range(70):
        src.poll_once()
    session = src.read_session()
    fuel = session.meta.coverage["signals"]["fuel_level_pct"]
    assert fuel["flag"] == "stuck_at_zero_while_running"
    assert session.meta.coverage["raw_samples"]["fuel_level_pct"] == {"first": "412F00", "last": "412F00",
                                                                     "distinct": ["412F00"]}
    assert (session.data["fuel_level_pct"] == 0).all()            # the reading stays as the car sent it
    assert any("Fuel level read 0 %" in n for n in session.meta.notes)
    assert any("from a real vehicle" in n for n in session.meta.notes)
    assert not any("NOT TESTED" in n for n in session.meta.notes)


def test_short_zero_fuel_is_not_flagged():
    src = _source()
    src.open()
    src.begin_recording()
    for _ in range(10):
        src.poll_once()
    assert "flag" not in src.read_session().meta.coverage["signals"]["fuel_level_pct"]


def _stopped(scan):
    data = pd.DataFrame({"t_s": np.arange(451.0), "speed_kmh": 0.0, "rpm": 680.0, "coolant_temp_c": 85.0})
    return NormalizedSession(data, SessionMetadata("obd:COM5", DataOrigin.LIVE_OBD, TimeBasis.RELATIVE_RECORDED,
                                                   diagnostic_scan=scan))


def test_clean_scan_states_it_covered_engine_and_transmission_only():
    scan = {"status": "ok", "codes": [], "pending": {"status": "ok", "codes": []},
            "permanent": {"status": "ok", "codes": []}, "mil": False, "mil_status": "ok"}
    v = verdict([], None, _stopped(scan))
    assert SCAN_SCOPE_EN.strip() in v["en_sub"] and "الإيرباج" in v["ar_sub"]
    assert v["level"] != "ok"                          # never an all-clear for the whole car


def test_unsupported_permanent_request_is_not_a_failed_scan_but_unsupported_stored_is():
    base = {"status": "ok", "codes": [], "pending": {"status": "ok", "codes": []}}
    assert not scan_incomplete({**base, "permanent": {"status": "unsupported", "codes": []}})
    assert scan_incomplete({**base, "permanent": {"status": "failed", "codes": []}})
    assert scan_incomplete({**base, "status": "unsupported"})


def test_live_dialog_fits_a_small_scaled_screen_and_keeps_its_close_button(qapp, qtbot, tmp_path, monkeypatch):
    """1366x768 at 125 % leaves about 1093x614 usable: the dialog must fit and its pinned row stay visible."""
    from PySide6.QtCore import QRect

    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository

    screen = qapp.primaryScreen()
    monkeypatch.setattr(type(screen), "availableGeometry", lambda self: QRect(0, 0, 1093, 614))
    dialog = LiveDialog(AppState(Repository(connect(tmp_path / "small.sqlite3"))))
    qtbot.addWidget(dialog)
    dialog.show()
    qapp.processEvents()
    assert dialog.width() <= 1093 - 24 and dialog.height() <= 614 - 48
    close = dialog.b_close
    corner = close.mapTo(dialog, close.rect().bottomRight())
    assert dialog.rect().contains(corner)
    dialog.close()


def test_clean_scan_names_only_the_addresses_that_answered_rev047():
    """REV-047 (Codex): with no record of who answered, the summary says so and claims no module reached; with
    replies recorded, only those addresses are named, never a module name guessed from an address."""
    scan = {"status": "ok", "codes": [], "pending": {"status": "ok", "codes": []},
            "permanent": {"status": "ok", "codes": []}, "mil": False, "mil_status": "ok"}
    unknown = verdict([], None, _stopped(scan))
    assert "was not recorded" in unknown["en_sub"] and "ما اتسجلش" in unknown["ar_sub"]
    assert "reaches only the engine" not in unknown["en_sub"]
    answered = dict(scan, requests={"stored": {"status": "ok", "replies": [{"tx_id": 0x7E8}, {"tx_id": 0x7E9}]},
                                    "pending": {"status": "ok", "replies": [{"tx_id": 0x7E8}]}})
    named = verdict([], None, _stopped(answered))
    assert "addresses 7E8, 7E9 answered" in named["en_sub"] and named["scan_responders"] == ["7E8", "7E9"]
    assert named["level"] != "ok"


def test_stuck_zero_fuel_is_judged_on_the_running_rows_only_rev081():
    """Session 22 (6 Dec): 1156 fuel replies, all 0, but the battery test switched the engine off twice, so the
    old check (engine running in EVERY row) never flagged it."""
    from core.data_sources.obd_optional import _stuck_at_zero
    running = pd.DataFrame({"rpm": 680.0, "fuel_level_pct": 0.0}, index=range(70))
    off = pd.DataFrame({"rpm": 0.0, "fuel_level_pct": 0.0}, index=range(70, 90))
    assert _stuck_at_zero(pd.concat([running.iloc[:40], off, running.iloc[40:]]), "fuel_level_pct")
    long_off = pd.DataFrame({"rpm": 0.0, "fuel_level_pct": 0.0}, index=range(70, 110))
    assert not _stuck_at_zero(pd.concat([running.iloc[:30], long_off]), "fuel_level_pct")   # 70 rows, 30 running
    moved = running.copy()
    moved.loc[5, "fuel_level_pct"] = 45.0
    assert not _stuck_at_zero(pd.concat([moved, off]), "fuel_level_pct")                # one real reading: not stuck
