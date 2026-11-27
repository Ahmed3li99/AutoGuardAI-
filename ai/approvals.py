"""Production approval gate for learned models (rules R12 and R27, docs/foundation/04-ACCEPTANCE-AR.md).

``models/approvals.json`` is the single ledger. A model shapes the user's verdict only when its entry
says ``approved`` AND lists the exact version that produced the alert. Anything else, including a
missing or unreadable ledger, counts as ``research``: the model may still run and its alerts are kept
for technical review, but findings, the headline, the status and the reports ignore them.
Interpretable limit rules and sensor-consistency checks are not learned models and are not gated here.
"""
from __future__ import annotations

import json
from pathlib import Path

from ai.events import Alert, AnalysisResult
from core.paths import MODELS_DIR

APPROVALS_PATH = MODELS_DIR / "approvals.json"
GATE_VERSION = "approval-gate-v1"
MODEL_DETECTORS = ("expected_vs_actual", "isolation_forest", "moment")


def load_ledger(path: Path | str = APPROVALS_PATH) -> dict:
    """The approval ledger, or an empty one carrying ``error`` (fail closed)."""
    try:
        ledger = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(ledger, dict) or not isinstance(ledger.get("models"), dict):
            raise ValueError("the ledger must be an object with a 'models' object")
        return ledger
    except (OSError, ValueError) as e:
        return {"models": {}, "error": f"{type(e).__name__}: {e}"}


def approval(name: str, version: str | None, ledger: dict) -> dict:
    """{'status', 'reason'} for one model version."""
    if ledger.get("error"):
        return {"status": "research", "reason": f"Approval ledger unreadable ({ledger['error']}); nothing is approved."}
    models = ledger.get("models") if isinstance(ledger, dict) else None
    entry = models.get(name) if isinstance(models, dict) else None
    if entry is None:
        return {"status": "research", "reason": "Not listed in the approval ledger."}
    if not isinstance(entry, dict):
        return {"status": "research", "reason": "Invalid ledger entry (not an object); not approved."}
    status = entry.get("status", "research")
    if status == "approved":
        versions = entry.get("versions")
        if not isinstance(versions, list) or not all(isinstance(v, str) for v in versions):
            return {"status": "research",
                    "reason": "Invalid ledger entry: 'versions' must be a list of exact version strings."}
        if version in versions:
            return {"status": "approved", "reason": entry.get("reason", ""), "scope": entry.get("scope", "")}
        # The approved model did not run in this analysis: the verdict must show it as missing (R26).
        return {"status": "approved_unavailable",
                "reason": f"Approved versions {entry.get('versions', [])} did not run here (got {version!r})."}
    return {"status": status, "reason": entry.get("reason", "")}


def _model_name(detector: str) -> str | None:
    name = detector.removeprefix("model:")
    return name if detector.startswith("model:") else None


def in_decision(name: str, status: dict | None) -> bool:
    """Whether a detector belongs to the verdict's checks. Non-model checks always do; an approved
    model does even when it failed to run, so the verdict is marked partial instead of silently shrinking."""
    if name not in MODEL_DETECTORS:
        return True
    return (status or {}).get("approval") in ("approved", "approved_unavailable")


def check_ran(name: str, status: dict | None) -> bool:
    """A verdict check that actually produced a usable result."""
    status = status or {}
    return status.get("status") == "ok" and status.get("approval") != "approved_unavailable"


def alert_in_decision(detector: str, detector_status: dict) -> bool:
    """The single rule for one alert: a model alert counts only when this run marked its model 'approved'."""
    name = _model_name(detector)
    return name is None or (detector_status.get(name) or {}).get("approval") == "approved"


def decision_alerts(result: AnalysisResult | None) -> list[Alert]:
    """Alerts the verdict may use. Model alerts need an 'approved' mark in this run's status;
    runs saved before the gate carry no mark and are therefore treated as research."""
    if result is None:
        return []
    stale = set(result.config.get("stale_signals") or [])     # REV-008: computed from a mis-filed signal
    return [a for a in result.alerts if alert_in_decision(a.detector, result.detector_status)
            and not stale.intersection(a.signals)]


def research_alerts(result: AnalysisResult | None) -> list[Alert]:
    if result is None:
        return []
    kept = {id(a) for a in decision_alerts(result)}
    return [a for a in result.alerts if id(a) not in kept]
