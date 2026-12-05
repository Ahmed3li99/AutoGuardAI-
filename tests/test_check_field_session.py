"""The field-test check (experiments/check_field_session.py): it picks a real recording, never a simulated replay,
and nothing shaped like a VIN leaves it."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))

from check_field_session import newest_real_session, scrub


def test_the_newest_real_recording_is_chosen_and_a_simulated_replay_is_not():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE sessions (id INTEGER PRIMARY KEY, origin TEXT, meta_json TEXT)")
    rows = [(1, "live_obd", {"notes": ["Live OBD-II recording from a real vehicle"]}),
            (2, "recorded", {"notes": []}),
            (3, "live_obd", {"notes": ["SIMULATED ADAPTER: a recorded carOBD trip replayed"]})]
    conn.executemany("INSERT INTO sessions VALUES (?, ?, ?)", [(i, o, json.dumps(m)) for i, o, m in rows])
    assert newest_real_session(conn) == 1
    conn.execute("DELETE FROM sessions WHERE id=1")
    assert newest_real_session(conn) is None


def test_anything_shaped_like_a_vin_is_removed_everywhere():
    report = {"notes": ["VIN KNADM5A39M6123456 read"], "raw": {"vin": "KNADM5A39M6123456"}, "rpm": 812}
    clean = scrub(report)
    assert "KNADM5A39M6123456" not in json.dumps(clean) and clean["rpm"] == 812
    assert clean["raw"]["vin"] == "<VIN removed>"
