"""CSV exports. Every row carries its provenance so a file cannot be mistaken
for a different kind of data once it leaves the app."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ai.approvals import decision_alerts
from ai.events import AnalysisResult
from ai.explain import scan_parts, verified_code_details
from core.analytics.motion import observed_context
from core.schema import NormalizedSession


def export_session_csv(session: NormalizedSession, path: str | Path) -> Path:
    path = Path(path)
    df = session.data.copy()
    df["data_origin"] = session.meta.origin.value
    df["time_basis"] = session.meta.time_basis.value
    df.to_csv(path, index=False, encoding="utf-8")
    return path


def alerts_frame(session: NormalizedSession, result: AnalysisResult, session_db_id: int | None = None) -> pd.DataFrame:
    rows = []
    kept = {id(a) for a in decision_alerts(result)}
    for a in result.alerts:
        rows.append({
            "session_id": session_db_id, "source": session.meta.source_name,
            "data_origin": a.origin, "time_basis": session.meta.time_basis.value,
            "t_start_s": a.t_start_s, "t_end_s": a.t_end_s, "duration_s": a.t_end_s - a.t_start_s + 1,
            "severity": a.severity, "detector": a.detector, "detector_kind": a.detector_kind,
            "model_version": a.model_version, "peak_score": a.peak_score, "threshold": a.threshold,
            "signals": ";".join(a.signals),
            "values_at_peak": ";".join(f"{k}={v}" for k, v in a.values.items()),
            "explanation": a.explanation, "in_verdict": id(a) in kept})
    return pd.DataFrame(rows, columns=["session_id", "source", "data_origin", "time_basis", "t_start_s",
                                       "t_end_s", "duration_s", "severity", "detector", "detector_kind",
                                       "model_version", "peak_score", "threshold", "signals",
                                       "values_at_peak", "explanation", "in_verdict"])


def export_alerts_csv(session: NormalizedSession, result: AnalysisResult, path: str | Path,
                      session_db_id: int | None = None) -> Path:
    path = Path(path)
    alerts_frame(session, result, session_db_id).to_csv(path, index=False, encoding="utf-8")
    return path


DIAGNOSTIC_COLUMNS = ["session_id", "source", "scan_status", "scanned_at", "kind", "kind_status", "code",
                      "description", "definition", "module", "mil", "mil_status", "tx_id"]


def diagnostic_scan_frame(session: NormalizedSession, session_db_id: int | None = None) -> pd.DataFrame:
    """One row per verified code and a status row for each request that returned no code."""
    scan = session.meta.diagnostic_scan
    if not scan:
        return pd.DataFrame(columns=DIAGNOSTIC_COLUMNS)
    base = {"session_id": session_db_id, "source": scan.get("source"), "scan_status": scan.get("status"),
            "scanned_at": scan.get("scanned_at"), "mil": scan.get("mil"), "mil_status": scan.get("mil_status")}
    rows = []
    for kind, status, codes in scan_parts(scan):
        if status != "ok" or not codes:
            rows.append({**base, "kind": kind, "kind_status": status, "code": None})
        for d in verified_code_details(scan, kind, codes):
            rows.append({**base, "kind": kind, "kind_status": status, "code": d["code"],
                         "description": d.get("description"), "definition": d.get("definition"),
                         "module": d.get("module"), "tx_id": d.get("tx_id")})
    return pd.DataFrame(rows, columns=DIAGNOSTIC_COLUMNS)


def export_diagnostic_csv(session: NormalizedSession, path: str | Path, session_db_id: int | None = None) -> Path:
    path = Path(path)
    diagnostic_scan_frame(session, session_db_id).to_csv(path, index=False, encoding="utf-8-sig")
    return path


RESULT_COLUMNS = ["row", "session_id", "source", "data_origin", "result_version", "status", "level", "headline",
                  "scan_state", "checks_ran", "checks_missed", "partial", "data_quality", "valid_share",
                  "severity", "severity_basis", "cause_confidence", "conflicts", "signal", "detectors",
                  "detection_confidence", "category", "t_start_s", "t_end_s", "code", "scan_kind",
                  "code_source", "definition", "module", "scan_part_status", "mil_status", "tx_id",
                  "stationary_s", "driving_s", "motion_unknown_s", "stationary_running_s", "idle_s",
                  "stationary_raised_rpm_s", "stationary_engine_off_s", "cold_s", "warming_s", "warm_s",
                  "running_thermal_unknown_s"]


def case_result_frame(case, session: NormalizedSession, session_db_id: int | None = None,
                      lang: str = "en") -> pd.DataFrame:
    """The case result (ai/case_result.py, T13) as CSV: one summary row with the status, the four axes,
    the conflicts and the version, then one row per conclusion with its evidence. ``lang`` picks the
    language of the human text (headline, finding titles); column names and codes stay the same (REV-019)."""
    text = "ar" if lang == "ar" else "en"
    base = {"session_id": session_db_id, "source": session.meta.source_name,
            "data_origin": session.meta.origin.value, "result_version": case.version}
    c, dq, sev = case.completeness, case.data_quality, case.severity
    rows = [{**base, "row": "summary", "status": case.status, "level": case.level, "headline": case.headline[text],
             "scan_state": c["scan"]["state"], "checks_ran": ";".join(c["checks"]["ran"]),
             "mil_status": c["scan"].get("mil_status"),
             "scan_part_status": ";".join(f"{p['kind']}={p['status']}" for p in c["scan"]["parts"]),
             "checks_missed": ";".join(c["checks"]["missed"]), "partial": c["partial"],
             "data_quality": dq["status"], "valid_share": dq["valid_share"], "severity": sev["level"],
             "severity_basis": ";".join(sev["basis"]), "cause_confidence": case.cause["confidence"],
             "conflicts": ";".join(x["kind"] for x in case.conflicts), **(observed_context(session) or {})}]
    for x in case.conclusions:
        if x["kind"] == "finding":
            rows.append({**base, "row": "finding", "severity": x["severity"], "signal": x["signal"],
                         "detectors": ";".join(x["detectors"]), "detection_confidence": x["detection_confidence"],
                         "category": x["category"], "t_start_s": x["t_start_s"], "t_end_s": x["t_end_s"],
                         "headline": x[f"title_{text}"]})
        else:
            rows.append({**base, "row": "code", "code": x["code"], "scan_kind": x["scan_kind"],
                         "code_source": x["source"], "definition": x["definition"], "module": x["module"],
                         "tx_id": x.get("tx_id")})
    return pd.DataFrame(rows, columns=RESULT_COLUMNS)


def export_result_csv(case, session: NormalizedSession, path: str | Path, session_db_id: int | None = None,
                      lang: str = "en") -> Path:
    path = Path(path)
    case_result_frame(case, session, session_db_id, lang).to_csv(path, index=False, encoding="utf-8-sig")
    return path
