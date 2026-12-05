"""After the owner's car test (docs/FIELD-TEST-T19-AR.md): read the newest real recording and say what it proves.

Reads the app's own database through database.repositories.Repository and changes nothing. It takes the newest session
whose origin is live_obd and whose notes do not say SIMULATED ADAPTER (or the id given). It never prints or writes
anything shaped like a VIN. It writes %LOCALAPPDATA%/AutoGuardAI/field_checks/session_<id>.json and prints a summary:
the code scan per request and the MIL, each reading the car supports with its request counts and first and last raw
reply, the fuel level case of REV-050, and the range of the key readings with their units.

    .venv/Scripts/python.exe experiments/check_field_session.py [session_id]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.explain import scan_incomplete, scan_parts
from core.paths import user_data_dir

VIN_LIKE = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")
KEY_READINGS = (("coolant_temp_c", "°C"), ("rpm", "rpm"), ("speed_kmh", "km/h"), ("control_module_voltage", "V"),
                ("fuel_level_pct", "%"), ("engine_load_pct", "%"), ("short_fuel_trim_pct", "%"),
                ("long_fuel_trim_pct", "%"), ("intake_air_temp_c", "°C"))


def newest_real_session(conn) -> int | None:
    """The newest live recording from a real adapter; a simulated-adapter replay says so in its notes."""
    for row in conn.execute("SELECT id, meta_json FROM sessions WHERE origin='live_obd' ORDER BY id DESC"):
        notes = json.loads(row["meta_json"]).get("notes") or []
        if not any("SIMULATED ADAPTER" in str(n) for n in notes):
            return int(row["id"])
    return None


def scrub(obj):
    """Anything shaped like a VIN is removed, wherever it sits."""
    return json.loads(VIN_LIKE.sub("<VIN removed>", json.dumps(obj, ensure_ascii=False, default=str)))


def check(repo, session_id: int) -> dict:
    session, _quality = repo.load_session(session_id)
    meta, data = session.meta, session.data
    row = repo.conn.execute("SELECT created_at, vehicle_profile_id, duration_s, n_rows FROM sessions WHERE id=?",
                            (session_id,)).fetchone()
    vehicle = None
    if row["vehicle_profile_id"]:
        v = repo.conn.execute("SELECT make, model, year, market FROM vehicles WHERE id=?",
                              (row["vehicle_profile_id"],)).fetchone()
        vehicle = dict(v) if v else None
    scan = meta.diagnostic_scan or {}
    coverage = meta.coverage or {}
    signals, raw = coverage.get("signals", {}), coverage.get("raw_samples", {})
    readings = {}
    for col, unit in KEY_READINGS:
        if col in data and data[col].notna().any():
            s = data[col].dropna()
            readings[col] = {"min": round(float(s.min()), 2), "max": round(float(s.max()), 2), "n": int(s.size),
                             "unit": unit}
    supported = {name: {k: sig.get(k) for k in ("status", "requested", "answered", "empty", "failed", "flag")
                        if sig.get(k) is not None}
                 for name, sig in signals.items() if sig.get("status") not in ("unsupported", "not_requested")}
    report = {"session_id": session_id, "created_at": row["created_at"], "duration_s": row["duration_s"],
              "n_rows": row["n_rows"], "origin": meta.origin.value, "notes": meta.notes, "vehicle": vehicle,
              "scan": {"parts": [{"kind": k, "status": st, "codes": codes} for k, st, codes in scan_parts(scan)]
                       if scan else [], "mil": scan.get("mil"), "incomplete": scan_incomplete(scan) if scan else None},
              "vin_check": (coverage.get("checks") or {}).get("vin"),
              "signals_supported": supported, "raw_samples": raw, "readings": readings,
              "fuel_rev050": {"flag": (signals.get("fuel_level_pct") or {}).get("flag"),
                              "raw": raw.get("fuel_level_pct"), "values": readings.get("fuel_level_pct")},
              "vehicle_counters": meta.vehicle_counters}
    return scrub(report)


def main() -> None:
    from database.connection import connect
    from database.repositories import Repository
    repo = Repository(connect())
    session_id = int(sys.argv[1]) if len(sys.argv) > 1 else newest_real_session(repo.conn)
    if session_id is None:
        raise SystemExit("no real recording yet (origin live_obd, not a simulated adapter)")
    report = check(repo, session_id)
    out = user_data_dir() / "field_checks" / f"session_{session_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    scan = report["scan"]
    print(f"session {session_id} · {report['created_at']} · {report['duration_s']} s · {report['n_rows']} rows · "
          f"vehicle {report['vehicle']}")
    print("scan:", [(p["kind"], p["status"], p["codes"]) for p in scan["parts"]], "· MIL:", scan["mil"],
          "· incomplete:", scan["incomplete"])
    print("supported readings:", len(report["signals_supported"]), "·",
          sorted(f"{k}:{v.get('status')}" for k, v in report["signals_supported"].items()))
    print("fuel (REV-050):", report["fuel_rev050"])
    print("report:", out)


if __name__ == "__main__":
    main()
