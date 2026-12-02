"""External simulation/coding session event-log importer and snapshot reader.

`workbench.py` owns the local simulator state machine; this module imports and persists
external event logs only, enforcing idempotent retries, atomic batch/export writes,
before/after restoration views, and strict separation between readback and behavior verification.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

WRITE_STATUSES = ("ok", "failed", "interrupted")
READBACK_STATUSES = ("ok", "failed", "not_run")
BEHAVIOR_STATUSES = ("untested", "verified", "failed")


def _require_nonempty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"الحقل {name} يجب أن يكون نصًا غير فارغ.")
    return value.strip()


def _payload_hash(record: dict) -> str:
    canonical = {
        "session_id": record["session_id"],
        "request_id": record["request_id"],
        "action": record["action"],
        "feature": record["feature"],
        "before_value": record["before_value"],
        "after_value": record["after_value"],
        "write_status": record["write_status"],
        "readback_value": record["readback_value"],
        "readback_status": record["readback_status"],
        "behavior_status": record["behavior_status"],
        "behavior_note": record["behavior_note"],
        "origin": record["origin"],
    }
    encoded = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def open_log(path: str | Path) -> sqlite3.Connection:
    """Open or initialize the SQLite session event log."""
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute(
            "CREATE TABLE IF NOT EXISTS session_event ("
            "session_id TEXT NOT NULL, "
            "seq INTEGER NOT NULL, "
            "request_id TEXT NOT NULL, "
            "action TEXT NOT NULL, "
            "feature TEXT NOT NULL, "
            "before_value TEXT NOT NULL, "
            "after_value TEXT NOT NULL, "
            "write_status TEXT NOT NULL, "
            "readback_value TEXT, "
            "readback_status TEXT NOT NULL, "
            "behavior_status TEXT NOT NULL, "
            "behavior_note TEXT NOT NULL, "
            "origin TEXT NOT NULL, "
            "recorded_at TEXT NOT NULL, "
            "payload_hash TEXT NOT NULL, "
            "PRIMARY KEY (session_id, seq), "
            "UNIQUE (session_id, request_id))"
        )
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return db


def _validate_event(raw: object) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("الحدث الخارجي يجب أن يكون كائن JSON.")
    session_id = _require_nonempty_str(raw.get("session_id"), "session_id")
    request_id = _require_nonempty_str(raw.get("request_id"), "request_id")
    action = _require_nonempty_str(raw.get("action"), "action")
    if action not in ("apply", "restore", "snapshot"):
        raise ValueError(f"نوع العملية غير مدعوم: {action}")
    feature = _require_nonempty_str(raw.get("feature"), "feature")
    before_value = _require_nonempty_str(raw.get("before_value"), "before_value")
    after_value = _require_nonempty_str(raw.get("after_value"), "after_value")
    write_status = raw.get("write_status", "ok")
    if write_status not in WRITE_STATUSES:
        raise ValueError(f"حالة كتابة غير صالحة: {write_status}")
    readback_status = raw.get("readback_status", "not_run")
    if readback_status not in READBACK_STATUSES:
        raise ValueError(f"حالة إعادة قراءة غير صالحة: {readback_status}")
    readback_value = raw.get("readback_value")
    if readback_status == "ok":
        readback_value = _require_nonempty_str(readback_value, "readback_value")
    elif readback_value is not None and not isinstance(readback_value, str):
        raise ValueError("قيمة readback_value يجب أن تكون نصًا أو None.")

    # Never collapse readback into behavior verification: behavior defaults to 'untested'.
    behavior_status = raw.get("behavior_status", "untested")
    if behavior_status not in BEHAVIOR_STATUSES:
        raise ValueError(f"حالة تحقق السلوك غير صالحة: {behavior_status}")
    behavior_note = raw.get("behavior_note") or ""
    if not isinstance(behavior_note, str):
        raise ValueError("الحقل behavior_note يجب أن يكون نصًا.")
    if behavior_status == "verified" and (write_status != "ok" or not behavior_note.strip()):
        raise ValueError("تأكيد السلوك يتطلب كتابة ناجحة ودليلًا مكتوبًا في behavior_note.")

    origin = raw.get("origin", "external_import")
    origin = _require_nonempty_str(origin, "origin")
    recorded_at = raw.get("recorded_at") or datetime.now(timezone.utc).isoformat()
    recorded_at = _require_nonempty_str(recorded_at, "recorded_at")

    expected_seq = raw.get("expected_seq")
    if expected_seq is not None and (type(expected_seq) is not int or expected_seq < 0):
        raise ValueError("الحقل expected_seq يجب أن يكون عددًا صحيحًا غير سالب.")

    normalized = {
        "session_id": session_id,
        "request_id": request_id,
        "action": action,
        "feature": feature,
        "before_value": before_value,
        "after_value": after_value,
        "write_status": write_status,
        "readback_value": readback_value,
        "readback_status": readback_status,
        "behavior_status": behavior_status,
        "behavior_note": behavior_note.strip(),
        "origin": origin,
        "recorded_at": recorded_at,
        "expected_seq": expected_seq,
    }
    normalized["payload_hash"] = _payload_hash(normalized)
    return normalized


def _insert_one(db: sqlite3.Connection, event: dict) -> dict:
    existing = db.execute(
        "SELECT * FROM session_event WHERE session_id=? AND request_id=?",
        (event["session_id"], event["request_id"]),
    ).fetchone()
    if existing is not None:
        if existing["payload_hash"] != event["payload_hash"]:
            raise ValueError("تعارض: نفس request_id مستخدم ببيانات مختلفة.")
        return {"duplicate": True, "record": dict(existing)}

    row = db.execute(
        "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM session_event WHERE session_id=?",
        (event["session_id"],),
    ).fetchone()
    current_seq = int(row["max_seq"])
    if event["expected_seq"] is not None and event["expected_seq"] != current_seq:
        raise ValueError("تغير تسلسل الجلسة قبل حفظ الحدث؛ أعد قراءة الجلسة أولًا.")
    next_seq = current_seq + 1
    db.execute(
        "INSERT INTO session_event("
        "session_id, seq, request_id, action, feature, before_value, after_value, "
        "write_status, readback_value, readback_status, behavior_status, behavior_note, "
        "origin, recorded_at, payload_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            event["session_id"], next_seq, event["request_id"], event["action"],
            event["feature"], event["before_value"], event["after_value"],
            event["write_status"], event["readback_value"], event["readback_status"],
            event["behavior_status"], event["behavior_note"], event["origin"],
            event["recorded_at"], event["payload_hash"],
        ),
    )
    saved = db.execute(
        "SELECT * FROM session_event WHERE session_id=? AND seq=?",
        (event["session_id"], next_seq),
    ).fetchone()
    return {"duplicate": False, "record": dict(saved)}


def import_event(db: sqlite3.Connection, event: dict) -> dict:
    """Validate and atomically import a single external session event."""
    clean = _validate_event(event)
    db.execute("BEGIN IMMEDIATE")
    try:
        result = _insert_one(db, clean)
        db.execute("COMMIT")
        return result
    except Exception:
        db.execute("ROLLBACK")
        raise


def import_events(db: sqlite3.Connection, events: list[dict]) -> list[dict]:
    """Validate and atomically import a batch of external events (all-or-nothing)."""
    if not isinstance(events, list):
        raise ValueError("قائمة الأحداث يجب أن تكون list.")
    cleaned = [_validate_event(item) for item in events]
    db.execute("BEGIN IMMEDIATE")
    try:
        results = [_insert_one(db, item) for item in cleaned]
        db.execute("COMMIT")
        return results
    except Exception:
        db.execute("ROLLBACK")
        raise


def record_behavior_check(
    db: sqlite3.Connection, session_id: str, request_id: str, status: str, note: str
) -> dict:
    """Attach an independent physical/simulated behavior outcome without altering readback."""
    if status not in ("verified", "failed"):
        raise ValueError("نتيجة فحص السلوك يجب أن تكون verified أو failed.")
    clean_note = _require_nonempty_str(note, "note")
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute(
            "SELECT * FROM session_event WHERE session_id=? AND request_id=?",
            (session_id, request_id),
        ).fetchone()
        if row is None:
            raise ValueError("الحدث المطلوب غير موجود في السجل.")
        if status == "verified" and row["write_status"] != "ok":
            raise ValueError("لا يمكن توثيق سلوك ناجح لعملية لم تكتمل كتابتها.")
        db.execute(
            "UPDATE session_event SET behavior_status=?, behavior_note=? "
            "WHERE session_id=? AND request_id=?",
            (status, clean_note, session_id, request_id),
        )
        updated = db.execute(
            "SELECT * FROM session_event WHERE session_id=? AND request_id=?",
            (session_id, request_id),
        ).fetchone()
        db.execute("COMMIT")
        return dict(updated)
    except Exception:
        db.execute("ROLLBACK")
        raise


def session_summary(db: sqlite3.Connection, session_id: str) -> dict:
    """Restore before/after snapshots per feature with readback separated from behavior checks."""
    rows = [
        dict(r)
        for r in db.execute(
            "SELECT * FROM session_event WHERE session_id=? ORDER BY seq ASC",
            (session_id,),
        ).fetchall()
    ]
    if not rows:
        raise ValueError(f"لا توجد أحداث مسجلة للجلسة {session_id}.")

    features: dict[str, dict] = {}
    for row in rows:
        feat = row["feature"]
        entry = features.setdefault(
            feat,
            {
                "before": row["before_value"],
                "after": row["before_value"],
                "last_write_status": "not_run",
                "readback_value": None,
                "readback_ok": False,
                "behavior_status": "untested",
                "behavior_verified": False,
                "event_count": 0,
            },
        )
        entry["event_count"] += 1
        entry["last_write_status"] = row["write_status"]
        if row["write_status"] == "ok":
            entry["after"] = row["after_value"]
        entry["readback_value"] = row["readback_value"]
        entry["readback_ok"] = row["readback_status"] == "ok"
        entry["behavior_status"] = row["behavior_status"]
        entry["behavior_verified"] = row["behavior_status"] == "verified"

    return {"session_id": session_id, "event_count": len(rows), "features": features, "events": rows}


def export_session_json(db: sqlite3.Connection, session_id: str, out_path: str | Path) -> Path:
    """Atomically write a session snapshot JSON so an interrupted export preserves prior data."""
    summary = session_summary(db, session_id)
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent, suffix=".tmp", delete=False
    ) as tmp:
        temp_path = Path(tmp.name)
        json.dump(summary, tmp, ensure_ascii=False, indent=2)
    try:
        os.replace(temp_path, target)
    finally:
        temp_path.unlink(missing_ok=True)
    return target
