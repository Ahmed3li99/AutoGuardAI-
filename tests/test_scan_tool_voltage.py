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
