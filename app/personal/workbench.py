"""Transactional offline workbench for the personal coding simulator.

The simulator deliberately has no vehicle or write-capable adapter.  Its only
state is a small, user-local SQLite database, which makes preview/apply and
restore safe to exercise across process restarts.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from uuid import uuid4

from core.paths import user_data_dir

from .catalog import DEMO, DEMO_REFERENCE, inspect

DB_NAME = "personal_simulation.db"


def default_path() -> Path:
    """Return the persistent simulator database path."""
    return user_data_dir() / DB_NAME


def open_bench(path: str | Path | None = None) -> sqlite3.Connection:
    """Open (and initialise) a simulator database."""
    db = sqlite3.connect(str(path or default_path()), timeout=10, isolation_level="IMMEDIATE")
    db.row_factory = sqlite3.Row
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS setting (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT, revision INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS request (id TEXT PRIMARY KEY, original TEXT, desired TEXT, "
                   "base_revision INTEGER, state TEXT, applied_revision INTEGER, readback TEXT, restored TEXT)")
        db.execute("INSERT OR IGNORE INTO setting VALUES (1, 'off', 0)")
    return db


def status(db: sqlite3.Connection) -> dict:
    return dict(db.execute("SELECT value, revision FROM setting WHERE id=1").fetchone())


def lookup(db: sqlite3.Connection, token: str) -> dict:
    row = db.execute("SELECT * FROM request WHERE id=?", (token,)).fetchone()
    if row is None:
        raise ValueError("رقم المعاينة غير موجود في ملف المحاكاة.")
    return dict(row)


def latest(db: sqlite3.Connection, state: str | None = None) -> dict | None:
    """Return the newest receipt, optionally limited to a state."""
    if state is None:
        row = db.execute("SELECT * FROM request ORDER BY rowid DESC LIMIT 1").fetchone()
    else:
        row = db.execute("SELECT * FROM request WHERE state=? ORDER BY rowid DESC LIMIT 1", (state,)).fetchone()
    return dict(row) if row is not None else None


def preview(db: sqlite3.Connection, desired: str) -> dict:
    capability = inspect(DEMO, "welcome_light", [DEMO_REFERENCE])
    if capability["status"] != "documented" or desired not in capability["options"]:
        raise ValueError("القيمة خارج نطاق المحاكاة.")
    current = status(db)
    if current["value"] == desired:
        raise ValueError("القيمة المطلوبة مطابقة للحالة الحالية بالفعل.")
    token = uuid4().hex
    with db:
        db.execute("INSERT INTO request(id, original, desired, base_revision, state) "
                   "SELECT ?, value, ?, revision, 'preview' FROM setting WHERE id=1", (token, desired))
    return lookup(db, token)


def change(db: sqlite3.Connection, token: str, action: str) -> dict:
    """Apply or restore one preview, enforcing its revision fence."""
    if action not in ("apply", "restore"):
        raise ValueError("عملية غير معروفة.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        req = lookup(db, token)
        current = status(db)
        target_state = "applied" if action == "apply" else "restored"
        if req["state"] == target_state:
            return req
        required_state = "preview" if action == "apply" else "applied"
        expected = req["base_revision"] if action == "apply" else req["applied_revision"]
        if req["state"] != required_state or current["revision"] != expected:
            raise ValueError("تغيّرت الحالة بعد المعاينة أو التنفيذ. راجع القيمة الحالية قبل أي طلب جديد.")
        value = req["desired"] if action == "apply" else req["original"]
        db.execute("UPDATE setting SET value=?, revision=revision+1 WHERE id=1", (value,))
        after = status(db)
        if after["value"] != value:
            raise ValueError("فشلت إعادة القراءة.")
        if action == "apply":
            db.execute("UPDATE request SET state=?, readback=?, applied_revision=? WHERE id=?",
                       (target_state, after["value"], after["revision"], token))
        else:
            db.execute("UPDATE request SET state=?, restored=? WHERE id=?", (target_state, after["value"], token))
        return lookup(db, token)


def readback(db: sqlite3.Connection, token: str | None = None) -> dict:
    """Read the current setting, optionally including a request receipt."""
    result = status(db)
    if token:
        result["request"] = lookup(db, token)
    return result
