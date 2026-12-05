"""Session coverage record (task T8; rule R03; plan section 2).

For every numeric canonical field the record says what happened to it in this session, so that
"no reply", "empty reply", "failed request", "not supported" and "not in the file" never look alike.
Statuses: measured, no_valid_data, failed, unsupported, not_requested, not_in_source.
Sessions saved before T8 have no record; readers show "not recorded" instead of guessing.
"""
from __future__ import annotations

import pandas as pd

from core.schema import NUMERIC_FIELDS

COVERAGE_VERSION = "coverage-v1"


def _status(answered: int, failed: int, requested: int) -> str:
    if answered > 0:
        return "measured"
    if requested == 0:
        return "not_requested"
    return "failed" if failed > 0 else "no_valid_data"


def live_coverage(pid_fields: dict[str, str], supported: list[str], counts: dict[str, dict],
                  vin_status: str) -> dict:
    """pid_fields: PID name -> canonical field; supported: PID names the car reported as supported;
    counts: PID name -> {requested, answered, empty, failed}."""
    signals: dict[str, dict] = {}
    for pid, field in pid_fields.items():
        c = counts.get(pid, {})
        requested, answered = int(c.get("requested", 0)), int(c.get("answered", 0))
        empty, failed = int(c.get("empty", 0)), int(c.get("failed", 0))
        status = _status(answered, failed, requested) if pid in supported else "unsupported"
        signals[field] = {"status": status, "source": f"PID {pid}", "requested": requested,
                          "answered": answered, "empty": empty, "failed": failed}
    for field in NUMERIC_FIELDS:                       # fields this reader never asks for
        signals.setdefault(field, {"status": "not_requested", "source": None, "requested": 0,
                                   "answered": 0, "empty": 0, "failed": 0})
    return {"version": COVERAGE_VERSION, "source_kind": "live_obd", "signals": signals,
            "checks": {"vin": vin_status}}


COUNTER_STATUS = {               # the counter reader's status -> the coverage record's word for it (T8b)
    "ok": "measured", "unsupported": "unsupported", "failed": "failed",
    "no_reply": "no_valid_data", "incomplete": "no_valid_data", "not_run": "not_requested",
    "not_standard": "not_standard",
}


def counter_coverage(vehicle_counters: dict | None, sources: dict[str, str] | None = None) -> dict:
    """T8b: the distance counters and maker-only readings in the same words as the readings.
    The reader's own status stays beside it (``reader_status``); an unknown status is kept as it is, never guessed."""
    out: dict[str, dict] = {}
    for key, entry in (vehicle_counters or {}).items():
        raw = (entry or {}).get("status")
        out[key] = {"status": COUNTER_STATUS.get(raw, raw), "reader_status": raw,
                    "source": (sources or {}).get(key)}
    return out


def file_coverage(column_map: dict[str, str], data: pd.DataFrame) -> dict:
    """column_map: source column -> canonical field. A file has no request counts (None)."""
    sources: dict[str, list[str]] = {}
    for src, field in column_map.items():
        sources.setdefault(field, []).append(src)
    signals: dict[str, dict] = {}
    for field in NUMERIC_FIELDS:
        if field not in sources:
            status, source = "not_in_source", None
        else:
            has = field in data and pd.to_numeric(data[field], errors="coerce").notna().any()
            status, source = ("measured" if has else "no_valid_data"), "column " + ", ".join(sources[field])
        signals[field] = {"status": status, "source": source, "requested": None,
                          "answered": None, "empty": None, "failed": None}
    return {"version": COVERAGE_VERSION, "source_kind": "file", "signals": signals, "checks": {}}
