"""REV-008: a voltage measured by the scan tool is kept as scan_tool_voltage, never read as PID 0x42.

Cases from the review: a new Chrysler import, an older saved Chrysler session, a Toyota sample with an
explicit control-module voltage, and a historical export with no evidence of where it was measured.
"""
import json
import sqlite3

import pandas as pd
import pytest

from core.data_sources.files import RecordedFileSource
from core.paths import SAMPLE_DIR
from core.schema import LEGACY_VOLTAGE_NOTE, SCAN_TOOL_VOLTAGE_HEADERS
from database.connection import connect
from database.migrations import MIGRATIONS
from database.repositories import Repository

SCAN = "Input voltage read by the scan tool (V)"


def _chrysler_csv(path):
    # header names start with a space in the real file (stripped on import)
    rows = {" Time (sec)": [0, 1, 2, 3], " Engine RPM (RPM)": [750, 760, 755, 758],
            " Vehicle speed (MPH)": [0, 0, 0, 0], f" {SCAN}": [12.4, 12.3, 12.4, 12.4]}
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def _pdf_text(tmp_path, session, sid):
    pymupdf = pytest.importorskip("pymupdf")
    from reporting.pdf_export import build_pdf_report
    pdf = build_pdf_report(tmp_path / "r.pdf", session, None, None, sid, lang="en")
    with pymupdf.open(pdf) as doc:
        return " ".join(" ".join(p.get_text() for p in doc).split())


def test_new_chrysler_import_keeps_scan_tool_voltage_apart(tmp_path):
    assert SCAN in SCAN_TOOL_VOLTAGE_HEADERS
    session = RecordedFileSource(_chrysler_csv(tmp_path / "chrysler.csv")).read_session()
    assert session.meta.mapping_id == "apmonitor_chrysler_v1"
    assert "control_module_voltage" not in session.data
    assert list(session.data["scan_tool_voltage"]) == [12.4, 12.3, 12.4, 12.4]
    assert "scan_tool_voltage" in session.signals
    repo = Repository(connect(tmp_path / "db.sqlite3"))
    sid = repo.save_session(session)
    loaded, _ = repo.load_session(sid)
    assert "control_module_voltage" not in loaded.data and loaded.data["scan_tool_voltage"].notna().all()
    assert loaded.meta.column_map[SCAN] == "scan_tool_voltage"
    text = _pdf_text(tmp_path, loaded, sid)
    assert "scan-tool voltage" in text and SCAN in text and "ECU voltage (PID 0x42)" not in text


def test_scan_tool_voltage_never_feeds_the_charging_rules(tmp_path):
    from ai.model_registry import ModelRegistry
    from ai.pipeline import run_analysis
    path = tmp_path / "low.csv"
    n = 400
    pd.DataFrame({" Time (sec)": range(n), " Engine RPM (RPM)": [2000] * n, " Vehicle speed (MPH)": [30] * n,
                  f" {SCAN}": [11.0] * n}).to_csv(path, index=False)          # far below the charging limit
    session = RecordedFileSource(path).read_session()
    result = run_analysis(session, ModelRegistry())
    assert not any(a.detector == "rule:charging_voltage_low" for a in result.alerts)


def test_older_saved_chrysler_session_is_reattributed_on_open(tmp_path):
    db = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL, applied_at TEXT NOT NULL "
                 "DEFAULT (datetime('now')))")
    for version, sql in MIGRATIONS:
        if version <= 3:                       # the app after T6, before REV-008
            conn.executescript(sql)
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
    meta = {"source_name": "chrysler.csv", "origin": "recorded", "time_basis": "relative_recorded",
            "mapping_id": "apmonitor_chrysler_v1", "column_map": {SCAN: "control_module_voltage",
                                                                   "Engine RPM (RPM)": "rpm"}, "notes": []}
    quality = {"signals": [{"name": "control_module_voltage", "missing_rate": 0.0}]}
    conn.execute("INSERT INTO sessions (id, source_name, origin, time_basis, n_rows, duration_s, signals_json, "
                 "meta_json, quality_json) VALUES (1, 'chrysler.csv', 'recorded', 'relative_recorded', 2, 1, ?, ?, ?)",
                 (json.dumps(["rpm", "control_module_voltage"]), json.dumps(meta), json.dumps(quality)))
    conn.executemany("INSERT INTO readings (session_id, idx, t_s, rpm, control_module_voltage) "
                     "VALUES (1, ?, ?, 750, ?)", [(0, 0.0, 12.4), (1, 1.0, 12.3)])
    conn.commit()
    conn.close()

    repo = Repository(connect(db))
    loaded, quality = repo.load_session(1)
    assert "control_module_voltage" not in loaded.data
    assert list(loaded.data["scan_tool_voltage"]) == [12.4, 12.3]
    assert loaded.meta.column_map[SCAN] == "scan_tool_voltage"
    assert quality["signals"][0]["name"] == "scan_tool_voltage"
    assert any("REV-008" in n for n in loaded.meta.notes)
    assert "REV-008" in _pdf_text(tmp_path, loaded, 1)


def test_toyota_sample_keeps_its_explicit_control_module_voltage(tmp_path):
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session()
    assert session.data["control_module_voltage"].notna().any() and "scan_tool_voltage" not in session.data
    assert not any(n == LEGACY_VOLTAGE_NOTE for n in session.meta.notes)
    repo = Repository(connect(tmp_path / "t.sqlite3"))
    loaded, _ = repo.load_session(repo.save_session(session))
    assert loaded.data["control_module_voltage"].notna().any() and "scan_tool_voltage" not in loaded.data
    assert "ECU voltage (PID 0x42)" in _pdf_text(tmp_path, loaded, 1)


def test_historical_export_without_measurement_evidence_is_flagged(tmp_path):
    path = tmp_path / "export.csv"
    pd.DataFrame({"t_s": [0.0, 1.0], "rpm": [800, 810], "battery_voltage": [14.1, 14.0]}).to_csv(path, index=False)
    session = RecordedFileSource(path).read_session()
    assert list(session.data["control_module_voltage"]) == [14.1, 14.0]
    assert LEGACY_VOLTAGE_NOTE in session.meta.notes             # the reader sees the missing evidence
    repo = Repository(connect(tmp_path / "h.sqlite3"))
    sid = repo.save_session(session)
    loaded, _ = repo.load_session(sid)
    assert LEGACY_VOLTAGE_NOTE in loaded.meta.notes
    assert "does not record where it was measured" in _pdf_text(tmp_path, loaded, sid)


# REV-008 (reopened): an analysis saved before the correction must not keep its scan-tool charging verdict.
def _legacy_chrysler_db_with_analysis(db):
    """A database the app left before REV-008: a 400 s Chrysler session at 11 V stored as
    control_module_voltage, with the charging analysis that the old import produced."""
    import numpy as np

    from ai.model_registry import ModelRegistry
    from ai.pipeline import run_analysis
    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL, applied_at TEXT NOT NULL "
                 "DEFAULT (datetime('now')))")
    for version, sql in MIGRATIONS:
        if version <= 3:
            conn.executescript(sql)
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
    n = 400
    meta = {"source_name": "chrysler.csv", "origin": "recorded", "time_basis": "relative_recorded",
            "mapping_id": "apmonitor_chrysler_v1", "notes": [],
            "column_map": {SCAN: "control_module_voltage", "Engine RPM (RPM)": "rpm",
                           "Vehicle speed (MPH)": "speed_kmh"}}
    conn.execute("INSERT INTO sessions (id, source_name, origin, time_basis, n_rows, duration_s, signals_json, "
                 "meta_json) VALUES (1, 'chrysler.csv', 'recorded', 'relative_recorded', ?, ?, ?, ?)",
                 (n, float(n - 1), json.dumps(["rpm", "speed_kmh", "control_module_voltage"]), json.dumps(meta)))
    conn.executemany("INSERT INTO readings (session_id, idx, t_s, rpm, speed_kmh, control_module_voltage) "
                     "VALUES (1, ?, ?, 2000, 48, 11.0)", [(i, float(i)) for i in range(n)])
    conn.commit()
    conn.close()
    repo = Repository(connect(db))                       # migrates to the current schema
    old = NormalizedSession(pd.DataFrame({"t_s": np.arange(n, dtype=float), "rpm": 2000.0, "speed_kmh": 48.0,
                                          "control_module_voltage": 11.0}),
                            SessionMetadata("chrysler.csv", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    result = run_analysis(old, ModelRegistry())          # what the old import made of it
    assert any(a.detector == "rule:charging_voltage_low" for a in result.alerts)
    result.config.pop("signal_attribution", None)       # runs saved before REV-008 carry no attribution mark
    repo.save_analysis(1, result)
    return repo


def test_saved_analysis_from_before_the_correction_is_held_back_on_open(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from ai.explain import verdict
    from app.state import AppState
    app = QApplication.instance() or QApplication([])          # noqa: F841 - AppState is a QObject
    repo = _legacy_chrysler_db_with_analysis(tmp_path / "legacy.sqlite3")
    stored = [a.detector for a in repo.load_latest_analysis(1)[1].alerts]
    state = AppState(repo)
    state.open_saved_session(1)                                # the user's entry point, no re-analysis
    assert "scan_tool_voltage" in state.session.data
    assert not any(f.signal in ("control_module_voltage", "scan_tool_voltage") for f in state.findings)
    v = verdict(state.findings, state.result, state.session)
    assert v["level"] != "warning" and v["partial"] and v.get("reanalysis_needed")
    assert "re-analy" in v["en_sub"].lower()
    pymupdf = pytest.importorskip("pymupdf")
    from reporting.pdf_export import build_pdf_report
    pdf = build_pdf_report(tmp_path / "held.pdf", state.session, state.quality, state.result, 1, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert "re-analy" in text.lower()
    assert "charging" not in text.lower().split("technical details")[0]   # no charging finding in the body
    # the original analysis is preserved, not rewritten
    assert [a.detector for a in repo.load_latest_analysis(1)[1].alerts] == stored
    assert any(d == "rule:charging_voltage_low" for d in stored)


def test_history_counter_does_not_count_the_held_back_alert(tmp_path):
    from ai.approvals import decision_alerts
    repo = _legacy_chrysler_db_with_analysis(tmp_path / "legacy.sqlite3")
    _, result = repo.load_latest_analysis(1)
    kept = decision_alerts(result)
    assert not any("control_module_voltage" in a.signals for a in kept)
    assert int(repo.list_sessions().loc[0, "n_alerts"]) == len(kept)      # the unrelated RPM alert stays


def test_a_fresh_analysis_after_the_correction_is_not_flagged(tmp_path):
    from ai.explain import verdict
    from ai.model_registry import ModelRegistry
    from ai.pipeline import run_analysis
    repo = _legacy_chrysler_db_with_analysis(tmp_path / "legacy.sqlite3")
    session, _ = repo.load_session(1)
    repo.save_analysis(1, run_analysis(session, ModelRegistry()))
    _, result = repo.load_latest_analysis(1)
    assert not result.config.get("stale_signals")
    assert not verdict([], result, session).get("reanalysis_needed")
    assert not any(a.detector == "rule:charging_voltage_low" for a in result.alerts)
