"""T9: the live OBD reader and the live window no longer depend on the experimental active scheduler.
Normal recording asks every supported PID every cycle; old recordings made with selective sampling
keep their mark and its effect on the dropout check (rule 6: protect saved recordings)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.data_sources.obd_optional import READ_ONLY_PIDS, OBDDataSource

ROOT = Path(__file__).resolve().parents[1]


class _Resp:
    def __init__(self, value):
        self.value = value

    def is_null(self):
        return self.value is None


class _Conn:
    supported = {"RPM", "SPEED", "COOLANT_TEMP", "THROTTLE_POS"}

    def __init__(self):
        self.queries = []

    def is_connected(self):
        return True

    def supports(self, command):
        return command.name in self.supported

    def query(self, command):
        self.queries.append(command.name)
        return _Resp({"RPM": 850.0, "SPEED": 0.0, "COOLANT_TEMP": 88.0, "THROTTLE_POS": 14.0}.get(command.name))

    def close(self):
        pass


def _source(conn):
    from types import SimpleNamespace
    names = [*READ_ONLY_PIDS, "GET_DTC", "GET_CURRENT_DTC", "STATUS", "VIN"]
    obd = SimpleNamespace(commands=SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names}),
                          OBD=lambda *a, **kw: conn)
    return OBDDataSource("COM5", enabled=True, obd_module=obd, clock=iter(float(i) for i in range(100)).__next__)


def test_reader_has_no_active_option_and_does_not_import_the_scheduler():
    with pytest.raises(TypeError):
        OBDDataSource("COM5", enabled=True, active=True)
    code = ("import sys, core.data_sources.obd_optional, app.pages.live_dialog; "
            "print([m for m in sys.modules if m.endswith('active_diagnosis')])")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_normal_recording_asks_every_supported_pid_every_cycle():
    conn = _Conn()
    source = _source(conn)
    source.open()
    for _ in range(3):
        source.poll_once()
    session = source.read_session()
    asked = [q for q in conn.queries if q in READ_ONLY_PIDS]
    assert sorted(set(asked)) == sorted(_Conn.supported)
    assert all(asked.count(p) == 3 for p in _Conn.supported)
    assert not any(n.startswith("ACTIVE_SAMPLING") for n in session.meta.notes)
    assert len(session.data) == 3 and session.data["rpm"].notna().all()
    assert all(session.meta.coverage["signals"][READ_ONLY_PIDS[p][0]]["requested"] == 3 for p in _Conn.supported)


def test_an_old_selective_recording_keeps_its_dropout_exemption():
    import numpy as np
    import pandas as pd

    from ai.model_registry import ModelRegistry
    from ai.pipeline import run_analysis
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    data = pd.DataFrame({"t_s": np.arange(120.0), "rpm": 800.0, "speed_kmh": 0.0})
    data.loc[40:80, "rpm"] = np.nan                                  # unrequested, not a dropout
    notes = ["ACTIVE_SAMPLING: PIDs sampled selectively; absent cells may be unrequested, not sensor failures."]
    session = NormalizedSession(data, SessionMetadata("obd:COM5", DataOrigin.LIVE_OBD, TimeBasis.ABSOLUTE,
                                                      notes=notes))
    result = run_analysis(session, ModelRegistry())
    assert any("Selective OBD acquisition" in n for n in result.config["notes"])


def test_live_window_has_no_active_acquisition_checkbox(qapp):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QCheckBox

    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    dialog = LiveDialog(AppState(Repository(connect(":memory:"))))
    texts = [c.text().lower() for c in dialog.findChildren(QCheckBox)]
    assert not any("active" in t or "النشط" in t for t in texts)
    assert not hasattr(dialog, "active_check")
    dialog.close()


def test_the_scheduler_itself_is_kept_as_a_research_tool():
    from research.active_diagnosis import ActiveScheduler
    plan = ActiveScheduler(max_queries=2).plan(["rpm", "speed_kmh", "coolant_temp_c"], 0.0)
    assert 1 <= len(plan) <= 2
