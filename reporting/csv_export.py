"""CSV exports. Every row carries its provenance so a file cannot be mistaken
for a different kind of data once it leaves the app."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ai.approvals import decision_alerts
from ai.events import AnalysisResult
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
                      "description", "definition", "module", "mil"]


def diagnostic_scan_frame(session: NormalizedSession, session_db_id: int | None = None) -> pd.DataFrame:
    """One row per stored or pending code. A scan without codes keeps one row with its status,
    so "scanned, nothing found" stays distinct from "not scanned" (no rows)."""
    scan = session.meta.diagnostic_scan
    if not scan:
        return pd.DataFrame(columns=DIAGNOSTIC_COLUMNS)
    base = {"session_id": session_db_id, "source": scan.get("source"), "scan_status": scan.get("status"),
            "scanned_at": scan.get("scanned_at"), "mil": scan.get("mil")}
    details = {(d.get("kind"), d.get("code")): d for d in scan.get("details") or []}
    rows = []
    for kind, part in (("stored", scan), ("pending", scan.get("pending"))):
        if part is None:      # snapshots saved before pending codes were read
            continue
        for code in part.get("codes", []):
            d = details.get((kind, code), {})
            rows.append({**base, "kind": kind, "kind_status": part.get("status"), "code": code,
                         "description": d.get("description"), "definition": d.get("definition"),
                         "module": d.get("module")})
    if not rows:
        rows.append({**base, "kind": None, "kind_status": None, "code": None, "description": None,
                     "definition": None, "module": None})
    return pd.DataFrame(rows, columns=DIAGNOSTIC_COLUMNS)


def export_diagnostic_csv(session: NormalizedSession, path: str | Path, session_db_id: int | None = None) -> Path:
    path = Path(path)
    diagnostic_scan_frame(session, session_db_id).to_csv(path, index=False, encoding="utf-8-sig")
    return path
