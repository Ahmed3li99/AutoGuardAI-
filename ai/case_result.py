"""One versioned result per case (plan layer 9; rules R12, R18, R22; task T13).

Spec: tasks/T13-case-result-spec-AR.md. The screen, the PDF report, the CSV export and the self-test
all read this object, so no interface issues a verdict of its own. It keeps four axes apart:
check completeness, data quality, consequence severity and confidence in the cause. Conflicts
between pieces of evidence are kept with their impact and never averaged away.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from ai.events import AnalysisResult
from ai.explain import (
    CHECK_NAMES,
    MIN_MODEL_SECONDS,
    SCAN_LABELS,
    Finding,
    checks_ran,
    scan_incomplete,
    scan_parts,
    verified_code_details,
    verdict,
)
from core.schema import NormalizedSession

RESULT_VERSION = "case-result-v1"
POOR_SIGNAL_MISSING = 0.20          # a signal missing in more than 20% of its rows has poor data

_BASIS = {"heuristic_rule": "limit_rule", "data_consistency": "sensor_consistency", "ml_anomaly": "statistical"}
_BASIS_TEXT = {"limit_rule": ("قاعدة حدود", "limit rule"),
               "sensor_consistency": ("اتساق الحساسات", "sensor consistency"),
               "statistical": ("قراءة إحصائية", "statistical reading"),
               "scan_codes": ("أكواد كمبيوتر العربية", "trouble codes"),
               "mil_on": ("لمبة المحرك مضاءة", "MIL on")}
_CAUSE = {"confidence": "not_assessed",
          "ar": "السبب غير مُقيَّم: طبقة التشخيص لم تُبنَ بعد (T14). "
                "الملاحظة ليست عطلًا مؤكدًا، ولا يُقترح إصلاح.",
          "en": "Cause not assessed: there is no diagnosis layer yet (T14). A finding is not a confirmed fault, "
                "and no repair is suggested."}


@dataclass(frozen=True)
class CaseResult:
    version: str
    status: str               # machine label, e.g. "Warning" or "Normal (partial check)"
    level: str                # warning | attention | ok | none
    headline: dict            # ar, en, ar_sub, en_sub
    completeness: dict
    data_quality: dict
    severity: dict
    cause: dict
    conclusions: list
    conflicts: list

    def to_dict(self) -> dict:
        return asdict(self)


def _status(v: dict, result: AnalysisResult | None, session: NormalizedSession) -> str:
    """The machine status, derived from the same headline the user sees (R12)."""
    level = v["level"]
    if level == "warning":
        return "Warning"
    if level == "attention":
        return "Attention"
    if v.get("scan_incomplete"):
        return "Diagnostic scan incomplete"
    if v.get("limited_context"):
        return "Limited operating context"
    if not session.signals:
        return "Insufficient Data"
    if result is None:
        return "Not Analysed"
    if level == "none":
        return "Insufficient Data"
    return "Normal (partial check)" if v.get("partial") else "Normal"


def _completeness(v: dict, result: AnalysisResult | None, session: NormalizedSession) -> dict:
    scan = session.meta.diagnostic_scan
    parts = [{"kind": k, "status": s, "codes": c} for k, s, c in scan_parts(scan)] if scan else []
    state = "not_run" if not scan else "incomplete" if scan_incomplete(scan) else "complete"
    requests = (scan or {}).get("requests") or {}
    responders = {reply["tx_id"] for request in requests.values() if isinstance(request, dict)
                  for reply in request.get("replies") or []
                  if isinstance(reply, dict) and isinstance(reply.get("tx_id"), int)}
    cov = session.meta.coverage or {}
    signals = (cov.get("signals") or {}).values()
    live = cov.get("source_kind") == "live_obd"
    failed = sum(s.get("failed") or 0 for s in signals)
    attempted = sum(s.get("requested") or 0 for s in signals)
    ran, missed = checks_ran(result) if result is not None else ([], [])
    return {"scan": {"state": state, "parts": parts, "mil": (scan or {}).get("mil"),
                     "mil_status": (scan or {}).get("mil_status"), "responders": sorted(responders)},
            "checks": {"ran": ran, "missed": missed}, "analysed": result is not None,
            "link": {"failed_requests": failed if live else None, "attempted_requests": attempted if live else None},
            "short_trip": session.duration_s < MIN_MODEL_SECONDS, "reanalysis_needed": bool(v.get("reanalysis_needed")),
            "partial": bool(v.get("partial")), "coverage_recorded": session.meta.coverage is not None}


def _data_quality(quality: dict | None) -> dict:
    if not quality:
        return {"status": "unknown", "valid_share": None, "n_gaps": None, "poor_signals": [], "warnings": []}
    sig = quality.get("signals") or []
    valid = 1.0 - float(np.mean([s.get("missing_rate", 0.0) for s in sig])) if sig else None
    return {"status": quality.get("status", "unknown"), "valid_share": valid, "n_gaps": quality.get("n_gaps"),
            "poor_signals": [s["name"] for s in sig if s.get("missing_rate", 0.0) > POOR_SIGNAL_MISSING],
            "warnings": list(quality.get("warnings") or [])}


def _basis(fs: list[Finding]) -> set[str]:
    return {_BASIS.get(a.detector_kind, "statistical") for f in fs for a in f.alerts}


def _severity(v: dict, fs: list[Finding], session: NormalizedSession) -> dict:
    level = v["level"] if v["level"] in ("warning", "attention") else "none"
    if level == "warning":
        basis = _basis([f for f in fs if f.severity == "warning"])
    elif level == "attention":
        basis = _basis([f for f in fs if f.confidence != "low"])
        scan = session.meta.diagnostic_scan or {}
        # REV-016: a lit lamp and codes actually read are separate evidence; the lamp alone is not a code
        if scan.get("mil") is True:
            basis.add("mil_on")
        if scan and any(codes for _, _, codes in scan_parts(scan)):
            basis.add("scan_codes")
    else:
        basis = set()
    return {"level": level, "basis": sorted(basis)}


def _conclusions(fs: list[Finding], session: NormalizedSession) -> list[dict]:
    out = [{"kind": "finding", "signal": f.signal, "title_ar": f.ar.get("title"), "title_en": f.en.get("title"),
            "severity": f.severity, "category": f.category, "detection_confidence": f.confidence,
            "in_headline": f.severity == "warning" or f.confidence != "low",
            "detectors": sorted({a.detector for a in f.alerts}),
            "signals": sorted({s for a in f.alerts for s in a.signals}),
            "t_start_s": f.t_start_s, "t_end_s": f.t_end_s} for f in fs]
    scan = session.meta.diagnostic_scan
    if scan:
        for kind, _, codes in scan_parts(scan):
            for d in verified_code_details(scan, kind, codes):
                out.append({"kind": "code", "code": d["code"], "scan_kind": kind, "source": scan.get("source"),
                            "scanned_at": scan.get("scanned_at"), "definition": d.get("definition"),
                            "description": d.get("description"), "module": d.get("module"), "tx_id": d.get("tx_id")})
    return out


def _conflicts(fs: list[Finding], session: NormalizedSession, data_quality: dict) -> list[dict]:
    out = []
    scan = session.meta.diagnostic_scan or {}
    parts = scan_parts(scan) if scan else []
    if scan.get("mil") is True and parts and all(s == "ok" and not c for _, s, c in parts):
        out.append({"kind": "mil_without_code",
                    "ar": "لمبة المحرك مضاءة ولم يرجع أي كود",
                    "en": "MIL on but no trouble code was returned",
                    "impact_ar": "لا يمكن معرفة سبب اللمبة من هذا الفحص؛ أعد الفحص أو استخدم جهاز فحص آخر.",
                    "impact_en": "This scan cannot tell why the lamp is on; repeat the scan or use another scan tool.",
                    "evidence": {"mil": True, "parts": [{"kind": k, "status": s} for k, s, _ in parts]}})
    poor = set(data_quality.get("poor_signals") or [])
    for f in fs:
        weak = sorted(poor & ({f.signal} | {s for a in f.alerts for s in a.signals}))
        if weak:
            out.append({"kind": "finding_on_poor_data",
                        "ar": f"ملاحظة على إشارة ناقصة البيانات: {', '.join(weak)}",
                        "en": f"Finding on a signal with poor data: {', '.join(weak)}",
                        "impact_ar": "الملاحظة باقية، لكن أكثر من 20% من قراءات هذه الإشارة مفقودة، "
                                     "فقد تكون الصورة ناقصة.",
                        "impact_en": "The finding stands, but over 20% of this signal's readings are missing, so the "
                                     "picture may be incomplete.",
                        "evidence": {"signals": weak, "t_start_s": f.t_start_s, "t_end_s": f.t_end_s}})
        kinds = {a.detector_kind for a in f.alerts}
        if {"heuristic_rule", "data_consistency"} <= kinds:
            out.append({"kind": "rule_and_sensor_doubt",
                        "ar": f"تجاوز حدّ مع شك في الحساس نفسه ({f.signal})",
                        "en": f"Limit crossed while the sensor itself is in doubt ({f.signal})",
                        "impact_ar": "القراءة تجاوزت الحد، لكن فحص الاتساق يشك في الحساس في نفس الوقت؛ "
                                     "تأكد من القراءة قبل اعتبارها مشكلة في العربية.",
                        "impact_en": "The reading crossed a limit, but the consistency check doubts the sensor at "
                                     "the same time; confirm the reading before treating it as a car problem.",
                        "evidence": {"detectors": sorted({a.detector for a in f.alerts}),
                                     "t_start_s": f.t_start_s, "t_end_s": f.t_end_s}})
    return out


def build_case_result(fs: list[Finding], result: AnalysisResult | None, session: NormalizedSession,
                      quality: dict | None) -> CaseResult:
    v = verdict(fs, result, session)
    dq = _data_quality(quality)
    return CaseResult(
        version=RESULT_VERSION, status=_status(v, result, session), level=v["level"],
        headline={k: v[k] for k in ("ar", "en", "ar_sub", "en_sub")},
        completeness=_completeness(v, result, session), data_quality=dq, severity=_severity(v, fs, session),
        cause=dict(_CAUSE), conclusions=_conclusions(fs, session), conflicts=_conflicts(fs, session, dq))


# ---- text for the screen and the report (both read the same lines) -------------------------------------
_SCAN_STATE = {"complete": ("مكتمل", "complete"), "incomplete": ("غير مكتمل", "incomplete"),
               "not_run": ("لم يُجرَ", "not run")}
_QUALITY_STATUS = {"OK": ("سليمة", "OK"), "Warnings": ("فيها تحذيرات", "Warnings"),
                   "Unusable": ("غير صالحة للاستخدام", "Unusable")}
_LEVEL = {"warning": ("تحذير", "warning"), "attention": ("يحتاج انتباه", "attention"), "none": ("لا شيء", "none")}


def axis_lines(case: CaseResult, language: str) -> list[tuple[str, str]]:
    """Render the evidence dimensions shared by the results and report."""
    ar = language == "ar"
    c, dq, sev = case.completeness, case.data_quality, case.severity
    scan = _SCAN_STATE[c["scan"]["state"]][0 if ar else 1]
    failed = [SCAN_LABELS[p["kind"]][0] if ar else p["kind"]
              for p in c["scan"]["parts"] if p["status"] != "ok"]
    if failed:
        scan += f" ({', '.join(failed)})"
    if c["scan"]["parts"]:
        completed = sum(p["status"] == "ok" for p in c["scan"]["parts"])
        requested = len(c["scan"]["parts"])
        scan += f" · {completed} من {requested}" if ar else f" · {completed} of {requested} recorded code checks completed"
    ran, missed = c["checks"]["ran"], c["checks"]["missed"]
    total = len(ran) + len(missed)
    checks = (f"{len(ran)} من {total} فحوصات اشتغلت" if ar else f"{len(ran)} of {total} checks ran") if total else \
        ("لا تحليل" if ar else "not analysed")
    extra = []
    if c["short_trip"]:
        extra.append("الرحلة أقل من دقيقة" if ar else "trip under one minute")
    if c["reanalysis_needed"]:
        extra.append("يحتاج إعادة تحليل" if ar else "needs re-analysis")
    completeness = (f"فحص الأكواد: {scan} · {checks}" if ar else f"Code scan: {scan} · {checks}") + \
        "".join(" · " + e for e in extra)
    if dq["status"] == "unknown":
        quality = "غير معروفة (لا يوجد تقرير جودة)" if ar else "unknown (no quality report)"
    else:
        share = f"{100 * dq['valid_share']:.0f}%" if dq["valid_share"] is not None else "?"
        status = _QUALITY_STATUS.get(dq["status"], (dq["status"], dq["status"]))[0 if ar else 1]
        quality = f"{status} · {share} صالحة في الإشارات المسجّلة" if ar else f"{status} · {share} valid within recorded signals"
        if dq["poor_signals"]:
            quality += (" · ناقصة: " if ar else " · poor: ") + ", ".join(dq["poor_signals"])
    basis = ", ".join(_BASIS_TEXT[b][0 if ar else 1] for b in sev["basis"])
    severity = _LEVEL[sev["level"]][0 if ar else 1] + (f" ({basis})" if basis else "")
    responders = c["scan"].get("responders", [])
    response_ids = ", ".join(f"{tx_id:X}" for tx_id in responders)
    modules = ("تغطية كل الوحدات غير معروفة" if ar else "Vehicle-wide coverage unknown")
    if response_ids:
        ids = f"عناوين الردود المرصودة {response_ids}" if ar else f"Observed reply IDs {response_ids}"
        modules = f"{ids} · {modules}"
    attempted = c.get("link", {}).get("attempted_requests")
    failed = c.get("link", {}).get("failed_requests")
    link = "لا توجد قياسات محفوظة للاتصال" if ar else "No saved link measurements"
    if attempted:
        link = f"{failed} طلب قراءة فاشل من {attempted}" if ar else f"{failed} of {attempted} sensor requests failed"
    if dq["n_gaps"] is not None:
        gaps = f"{dq['n_gaps']} انقطاع في التسجيل" if ar else f"{dq['n_gaps']} recording gap(s)"
        link = f"{link} · {gaps}"
    return [(("اكتمال الفحص" if ar else "Check completeness"), completeness),
            (("جودة البيانات" if ar else "Data quality"), quality),
            (("الاتصال والتسجيل" if ar else "Connection and recording"), link),
            (("تغطية وحدات التحكم" if ar else "Control-module coverage"), modules),
            (("شدة العاقبة" if ar else "Severity"), severity),
            (("السبب والخطوة التالية" if ar else "Cause and next step"), case.cause["ar" if ar else "en"])]


def conflict_lines(case: CaseResult, language: str) -> list[str]:
    ar = language == "ar"
    return [f"{c['ar']}: {c['impact_ar']}" if ar else f"{c['en']}: {c['impact_en']}" for c in case.conflicts]


__all__ = ["RESULT_VERSION", "CaseResult", "build_case_result", "axis_lines", "conflict_lines", "CHECK_NAMES"]
