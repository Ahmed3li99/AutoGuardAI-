"""T6 (docs/decisions/0003-control-module-voltage-AR.md): PID 0x42 is the control-module voltage.

The canonical name is control_module_voltage. Anything stored or exported under the old name
battery_voltage must still read correctly: databases, saved alerts, model artifacts and CSV files.
"""
import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from core.schema import CANONICAL_FIELDS, LEGACY_FIELD_NAMES, NUMERIC_FIELDS, canonical_name
from database.connection import connect, schema_version
from database.migrations import MIGRATIONS, V1_READING_FIELDS
from database.repositories import Repository

NEW, OLD = "control_module_voltage", "battery_voltage"


def test_one_owner_for_the_rename():
    assert LEGACY_FIELD_NAMES == {OLD: NEW}
    assert NEW in CANONICAL_FIELDS and OLD not in CANONICAL_FIELDS and NEW in NUMERIC_FIELDS
    spec = CANONICAL_FIELDS[NEW]
    assert spec.unit == "V" and "0x42" in spec.description and "not a direct battery" in spec.description
    assert canonical_name(OLD) == NEW and canonical_name(f"{OLD}__expected") == f"{NEW}__expected"
    assert canonical_name("rpm") == "rpm" and canonical_name("battery_voltage_x") == "battery_voltage_x"


def test_migration_1_keeps_its_historical_columns():
    assert OLD in V1_READING_FIELDS and NEW not in V1_READING_FIELDS   # never edit an applied migration
    assert OLD in MIGRATIONS[0][1] and f"{NEW} REAL" not in MIGRATIONS[0][1]


def test_fresh_database_has_only_the_new_column(tmp_path):
    conn = connect(tmp_path / "fresh.sqlite3")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(readings)")}
    assert NEW in cols and OLD not in cols
    assert schema_version(conn) == max(v for v, _ in MIGRATIONS)


def _old_database(path):
    """A database as the app left it before T6 (schema v2), with one session, one run and two alerts."""
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL, applied_at TEXT NOT NULL "
                 "DEFAULT (datetime('now')))")
    for version, sql in MIGRATIONS:
        if version <= 2:
            conn.executescript(sql)
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
    meta = {"source_name": "old.csv", "origin": "recorded", "time_basis": "relative_recorded",
            "column_map": {"Volt": OLD, "RPM": "rpm"}, "unit_conversions": {OLD: "mV->V"}}
    quality = {"signals": [{"name": OLD, "missing_rate": 0.0}, {"name": "rpm", "missing_rate": 0.0}]}
    conn.execute("INSERT INTO sessions (id, source_name, origin, time_basis, n_rows, duration_s, signals_json, "
                 "meta_json, quality_json) VALUES (1, 'old.csv', 'recorded', 'relative_recorded', 3, 2, ?, ?, ?)",
                 (json.dumps(["rpm", OLD]), json.dumps(meta), json.dumps(quality)))
    conn.executemany(f"INSERT INTO readings (session_id, idx, t_s, rpm, {OLD}) VALUES (1, ?, ?, 800, ?)",
                     [(0, 0.0, 14.1), (1, 1.0, 14.0), (2, 2.0, 13.9)])
    conn.execute("INSERT INTO analysis_runs (id, session_id, detector_status_json) VALUES (1, 1, '{}')")
    conn.execute("INSERT INTO alerts (run_id, session_id, t_start_s, t_end_s, severity, detector, detector_kind, "
                 "signals_json, explanation, values_json, origin) VALUES (1, 1, 0, 2, 'warning', "
                 "'rule:charging_voltage_low', 'heuristic_rule', ?, 'low', ?, 'recorded')",
                 (json.dumps([OLD, "rpm"]), json.dumps({OLD: 11.5, f"{OLD}__expected": 14.0, "t_s": 1.0})))
    conn.commit()
    conn.close()


def test_old_database_migrates_and_reads_under_the_new_name(tmp_path):
    db = tmp_path / "old.sqlite3"
    _old_database(db)
    repo = Repository(connect(db))
    cols = {r[1] for r in repo.conn.execute("PRAGMA table_info(readings)")}
    assert NEW in cols and OLD not in cols
    session, quality = repo.load_session(1)
    assert list(session.data[NEW]) == [14.1, 14.0, 13.9] and OLD not in session.data
    assert session.meta.column_map == {"Volt": NEW, "RPM": "rpm"}
    assert session.meta.unit_conversions == {NEW: "mV->V"}
    assert [s["name"] for s in quality["signals"]] == [NEW, "rpm"]
    assert NEW in session.signals
    _, result = repo.load_latest_analysis(1)
    alert = result.alerts[0]
    assert alert.signals == [NEW, "rpm"]
    assert alert.values == {NEW: 11.5, f"{NEW}__expected": 14.0, "t_s": 1.0}
    listed = repo.list_alerts(1)
    assert NEW in listed.loc[0, "signals_json"] and OLD not in listed.loc[0, "signals_json"]
    repo.conn.close()
    repo = Repository(connect(db))                      # second open: nothing left to migrate
    assert list(repo.load_session(1)[0].data[NEW]) == [14.1, 14.0, 13.9]


def test_session_metadata_from_an_old_dict_is_translated():
    from core.schema import SessionMetadata
    meta = SessionMetadata.from_dict({"source_name": "x", "origin": "recorded", "time_basis": "relative_recorded",
                                      "column_map": {"V": OLD}, "unit_conversions": {OLD: "mV->V"}})
    assert meta.column_map == {"V": NEW} and meta.unit_conversions == {NEW: "mV->V"}


def test_stored_model_artifact_loads_under_the_new_name():
    from ai.normal_behavior import NormalBehaviorModel
    from core.paths import MODELS_DIR
    path = MODELS_DIR / "normal_behavior"
    if not (path / "nbm.joblib").exists():
        pytest.skip("model not trained")
    stored = json.loads((path / "nbm_meta.json").read_text(encoding="utf-8"))
    model = NormalBehaviorModel.load(path)             # hash check still passes: the file is untouched
    assert NEW in model.signals and OLD not in model.signals
    assert model.version == stored["version"]
    for m in model.models.values():
        assert not any(c == OLD or c.startswith(OLD + "__") for c in m.input_columns)
    n = 400
    df = pd.DataFrame({"t_s": np.arange(n, dtype=float), "rpm": 800.0, "speed_kmh": 0.0, "coolant_temp_c": 88.0,
                       "engine_load_pct": 25.0, "throttle_pct": 15.0, "manifold_pressure_kpa": 35.0,
                       "intake_air_temp_c": 30.0, NEW: 14.1})
    pred = model.predict(df)
    assert f"{NEW}__expected" in pred and f"{OLD}__expected" not in pred
    assert pred[f"{NEW}__expected"].notna().all()


def test_csv_with_the_old_column_name_imports_as_the_new_field(tmp_path):
    from core.data_sources.files import RecordedFileSource
    path = tmp_path / "old_export.csv"
    pd.DataFrame({"t_s": [0.0, 1.0, 2.0], "rpm": [800, 810, 805], OLD: [14.1, 14.0, 13.9]}).to_csv(path, index=False)
    session = RecordedFileSource(path).read_session()
    assert NEW in session.data and OLD not in session.data
    assert list(session.data[NEW]) == [14.1, 14.0, 13.9]


def test_user_facing_label_is_not_battery():
    from ai.explain import NAMES
    ar, en = NAMES[NEW][0], NAMES[NEW][1]
    assert "ECU" in en and "battery" not in en.lower()
    assert "البطارية" not in ar
