"""The mechanic assistant (T14, docs/AI-MECHANIC-PLAN-AR.md): complaint + car evidence -> an Egyptian reply.

Everything the chat model may say comes from the evidence assembled here: the likely car system (model 1), real
solved cases (model 2), generic code definitions (OBDex, CC0) and the session's scan and readings. The model is
told to use nothing else. When the local chat model is not running, the evidence is still returned and the
reply says why it is missing; nothing is invented to fill the gap.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ai.complaint import SYSTEMS, ollama_chat, translate_complaint

ROOT = Path(__file__).resolve().parents[1]
DTC_TABLE = ROOT / "data/raw/obdex/generic.min.json"
DTC_SOURCE = "OBDex generic OBD-II code data (https://github.com/foerbsnavi/obdex), CC0-1.0"


@lru_cache(maxsize=1)
def dtc_table(path: str = str(DTC_TABLE)) -> dict[str, dict]:
    """Generic SAE J2012 codes -> {title, causes (likelihood order), symptoms, diy_possible, limp_mode}."""
    p = Path(path)
    if not p.exists():
        return {}
    rank = {"high": 0, "medium": 1, "low": 2}
    out = {}
    for e in json.loads(p.read_text(encoding="utf-8")):
        causes = sorted(e.get("common_causes") or [], key=lambda c: rank.get(c.get("likelihood"), 3))
        out[e["code"]] = {
            "title": (e.get("title") or {}).get("en", ""),
            "causes": [(c.get("label") or {}).get("en", "") for c in causes][:5],
            "symptoms": [s.get("en", "") for s in (e.get("symptoms") or [])][:4],
            "diy_possible": (e.get("repair") or {}).get("diy_possible"),
            "limp_mode": (e.get("flags") or {}).get("limp_mode_possible"),
        }
    return out


OWNER_CHECKS = ROOT / "data/raw/owner_checks/owner_checks.json"
SYSTEM_ALIASES = {"electrical_charging": "electrical"}


@lru_cache(maxsize=1)
def owner_checks(path: str = str(OWNER_CHECKS)) -> dict[str, list[dict]]:
    """Safe owner checks per system (Gemini MSG-017): paraphrased from the Kia Sportage 2021 Kuwait owner's
    manual with page numbers, plus one NHTSA item. Empty when the file is not on this machine."""
    p = Path(path)
    if not p.exists():
        return {}
    out: dict[str, list[dict]] = {}
    for c in json.loads(p.read_text(encoding="utf-8")).get("checks", []):
        system = SYSTEM_ALIASES.get(c["system"], c["system"])
        out.setdefault(system, []).append({k: c.get(k, "") for k in
                                           ("check_ar", "conditions", "stop_if", "source_url", "page")})
    return out


def explain_code(code: str) -> dict:
    """A code's generic meaning, labelled generic; a code the table lacks says so instead of guessing."""
    entry = dtc_table().get(code.upper())
    if entry is None:
        return {"code": code, "known": False,
                "note": "not in the generic table: likely a manufacturer code that needs this car's reference"}
    return {"code": code, "known": True, "generic": True, "source": DTC_SOURCE, **entry}


def session_evidence(session) -> dict:
    """What this car's saved session proves: codes per request, MIL, scan scope and state, operating context
    and key readings with units. Unknown stays unknown."""
    from ai.explain import scan_incomplete, scan_parts
    from core.analytics.motion import observed_context
    if session is None:
        return {"connected": False}
    # REV-053: where the data came from decides whether it may speak for the owner's car.
    origin = session.meta.origin.value
    if origin == "synthetic":
        return {"connected": False, "excluded": "synthetic demo data is not evidence about the owner's car"}
    source = ("saved live recording from the owner's adapter" if origin == "live_obd"
              else "imported recording; that it is the owner's car is not confirmed")
    recorded_at = session.meta.start_timestamp or "unknown time"
    scan = session.meta.diagnostic_scan or {}
    codes = sorted({c for _, _, found in scan_parts(scan) for c in found}) if scan else []
    data = session.data
    readings = {}
    for col, unit in (("coolant_temp_c", "°C"), ("control_module_voltage", "V"), ("rpm", "rpm"),
                      ("speed_kmh", "km/h"), ("engine_load_pct", "%"), ("short_fuel_trim_pct", "%"),
                      ("long_fuel_trim_pct", "%")):
        if col in data and data[col].notna().any():
            s = data[col].dropna()
            readings[col] = {"min": round(float(s.min()), 1), "max": round(float(s.max()), 1), "unit": unit}
    context = observed_context(session)
    return {"connected": True, "origin": origin, "source": source, "recorded_at": recorded_at,
            "scan": "not_run" if not scan else ("incomplete" if scan_incomplete(scan) else "complete"),
            "scan_scope": "generic OBD-II code requests reach the engine and transmission modules only",
            "mil": scan.get("mil"), "codes": [explain_code(c) for c in codes], "readings": readings,
            "context_seconds": {k: round(v) for k, v in (context or {}).items() if k.endswith("_s") and v}}


SYSTEM_PROMPT = """You are a careful car mechanic helping an Egyptian car owner who is not a mechanic.
Answer in simple Egyptian Arabic.
Use ONLY the evidence in the user message (the complaint, the likely systems, the similar solved cases, the
code definitions and this car's readings). If the evidence does not settle the cause, say so plainly.
Never say a specific part is broken because of a code or a similar case alone; give likely causes in order.
Each cause must be a different cause; never repeat one in other words.
Rank causes by how well they explain ALL the owner's facts together, including when the problem happens
and when it does not (for example: only when stopped, only when cold, only at speed). A cause that does not
explain one of the facts goes lower or out.
Never add a detail that is not in the evidence: no invented colour, smell, sound, reading or history.
Write in everyday Egyptian Arabic (عامية مصرية), not formal Arabic; keep part names the owner would say.
Do not ask about something the owner already told you; your question must be about what is still unknown.
The "conditions" of an owner check say when to do that check (for example: engine cold); they are not the
state of the car and must not be used as a symptom.
Code definitions and similar cases are general information about other cars: say that they are general.
Safety first: brakes that feel wrong, a temperature gauge near hot, an oil pressure light, a flashing engine
light, a burning smell or smoke mean: stop driving and get help. Say that first when it applies.
Your whole reply must be in Egyptian Arabic, even though some evidence is in English.
Write exactly these parts, each starting with its heading:
الأسباب المحتملة: (up to 3, most likely first, each with the evidence for it)
سؤال يفرق بينهم: (one short question to the owner about something still unknown)
تقدر تتأكد بنفسك من: (only the safe owner checks given in the evidence, with their conditions and page)
امتى تروح لميكانيكي وتقوله إيه: (urgency and the exact things to tell him)"""


@dataclass
class MechanicAnswer:
    complaint: str
    translation: str | None
    systems: list[tuple[str, float]]
    similar: list[dict]
    evidence: dict
    reply: str | None
    status: str                       # ok | chat_unavailable
    note: str = ""
    sources: list[str] = field(default_factory=list)
    ranked_causes: list[str] = field(default_factory=list)

    def system_names_ar(self) -> list[str]:
        return [SYSTEMS[s][0] for s, _ in self.systems if s in SYSTEMS]


def build_user_message(complaint: str, translation: str | None, systems, similar, evidence,
                       patterns: list[dict] | None = None, checks: dict | None = None) -> str:
    """``checks``: owner checks per system; passed only when the table is approved (app) or for research."""
    from ai.knowledge import pattern_lines
    lines = [f"Complaint (Egyptian Arabic): {complaint}"]
    if translation:
        lines.append(f"Complaint (English): {translation}")
    lines.append("Likely systems (model, not proof): " +
                 ", ".join(f"{SYSTEMS.get(s, (s, s))[1]} {p:.0%}" for s, p in systems))
    for s, _ in systems[:2]:
        for check in (checks or {}).get(s, [])[:3]:
            lines.append(f"Safe owner check for {SYSTEMS.get(s, (s, s))[1]} (owner's manual p. {check['page']}): "
                         f"{check['check_ar']} | conditions: {check['conditions']} | stop and get help if: "
                         f"{check['stop_if']}")
    lines.extend(pattern_lines(patterns or []))
    for i, case in enumerate(similar, 1):
        lines.append(f"Similar solved case {i} (general, another car, {case['link']}): {case['title']} | "
                     f"what fixed it: {case['answer'][:500]}")
    if evidence.get("connected"):
        lines.append(f"Evidence source: {evidence['source']}, recorded {evidence['recorded_at']}. "
                     "It is a past recording, not a live reading now.")
        lines.append(f"Scan in that recording: {evidence['scan']} ({evidence['scan_scope']}); MIL: {evidence['mil']}")
        for c in evidence["codes"]:
            if c["known"]:
                lines.append(f"Code {c['code']} (generic definition): {c['title']}; causes by likelihood: "
                             f"{'; '.join(c['causes'])}")
            else:
                lines.append(f"Code {c['code']}: {c['note']}")
        for col, r in evidence["readings"].items():
            lines.append(f"Reading {col}: {r['min']} to {r['max']} {r['unit']}")
        if evidence["context_seconds"]:
            lines.append(f"Operating context (seconds): {evidence['context_seconds']}")
    elif evidence.get("excluded"):
        lines.append(f"No car data used: {evidence['excluded']}.")
    else:
        lines.append("The car is not connected: no codes or readings are available.")
    return "\n".join(lines)


HEADINGS = ("الأسباب المحتملة:", "سؤال يفرق بينهم:", "تقدر تتأكد بنفسك من:", "امتى تروح لميكانيكي وتقوله إيه:")

REWRITE_PROMPT = """Rewrite the draft reply below for an Egyptian car owner who is not a mechanic.
Keep the same causes in the same order and the same question; change nothing about the reasoning.
Use everyday Egyptian Arabic (عامية مصرية) and exactly these four headings, in this order, each on its own line:
""" + "\n".join(HEADINGS) + """
Under "تقدر تتأكد بنفسك من:" keep ONLY the safe owner checks that appear in the evidence (with their page
numbers); drop any step that needs tools, a multimeter, removing a part, heat or opening a hot system.
Add no detail that is not in the draft or the evidence. Output only the rewritten reply."""


def needs_rewrite(reply: str | None) -> bool:
    """True when a reply lacks one of the four headings or is not mostly Arabic script."""
    if not reply:
        return False
    letters = [ch for ch in reply if ch.isalpha()]
    arabic = sum("؀" <= ch <= "ۿ" for ch in letters)
    return any(h not in reply for h in HEADINGS) or (letters and arabic / len(letters) < 0.6)


def _reasoned_chat(messages: list[dict]) -> str:
    """The reply step thinks before answering (qwen3 thinking mode); the translation step does not need to."""
    return ollama_chat(messages, think=True, timeout=600.0)


CAUSE_VARIANT = "vote"           # chosen on the dev scenarios with the pattern table (vote_kb, 2026-12-02)


def ask_mechanic(complaint: str, models, session=None, chat=ollama_chat, k_similar: int = 3,
                 answer_chat=None, ranker=None, vehicle: dict | None = None) -> MechanicAnswer:
    """``models`` is ai.complaint.AveragedComplaintModel (or anything with top/similar). ``chat`` translates;
    ``answer_chat`` writes the reply (thinking mode by default; the same as ``chat`` when a test passes one)."""
    answer_chat = answer_chat or (_reasoned_chat if chat is ollama_chat else chat)
    if ranker is None and chat is ollama_chat:
        from ai.causes import rank_causes
        ranker = lambda msg: rank_causes(msg, variant=CAUSE_VARIANT)      # noqa: E731
    evidence = session_evidence(session)
    try:
        translation = translate_complaint(complaint, chat=chat)
    except OSError:
        translation = None
    query = translation or complaint
    systems = models.top(query, 3)
    similar = models.similar(query, k_similar)
    sources = [c["link"] for c in similar] + ([DTC_SOURCE] if evidence.get("codes") else [])
    index = getattr(models, "patterns", None)
    patterns = index.closest(query, 3, text_ar=complaint) if index is not None else []
    message = build_user_message(complaint, translation, systems, similar, evidence, patterns,
                                 getattr(models, "owner_checks", None))
    lights = getattr(models, "lights", None)
    if lights is not None:
        from ai.knowledge import light_lines
        found = lights.mentioned(complaint)
        if found and lights.applies_to(vehicle):        # REV-059: one car's manual only for that car
            message += "\n" + "\n".join(light_lines(found, lights.vehicle))
        elif found:
            message += ("\nA warning light is mentioned, but the owner's manual instructions were not added: "
                        "this car's make, model and year are unknown or differ from the manual's car.")
    ranked = {"facts": [], "causes": [], "question": ""}
    try:
        if ranker is not None:
            ranked = ranker(message)
    except OSError:
        pass
    if ranked["causes"]:
        # The measured ranking decides the order; the writer explains it, it does not re-rank.
        message += ("\nCauses ranked from the evidence (use exactly these, in this order): "
                    + "; ".join(f"{i}. {c}" for i, c in enumerate(ranked["causes"], 1))
                    + (f"\nSeparating question to ask: {ranked['question']}" if ranked["question"] else ""))
    try:
        reply = answer_chat([{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": message}])
        if needs_rewrite(reply):   # wrong language or missing parts: one rewrite pass, reasoning unchanged
            reply = chat([{"role": "system", "content": REWRITE_PROMPT},
                          {"role": "user", "content": f"Evidence:\n{message}\n\nDraft reply:\n{reply}"}])
        return MechanicAnswer(complaint, translation, systems, similar, evidence, reply, "ok", sources=sources,
                              ranked_causes=ranked["causes"])
    except OSError as exc:
        return MechanicAnswer(complaint, translation, systems, similar, evidence, None, "chat_unavailable",
                              note=f"Local chat model not reachable ({type(exc).__name__}); showing the evidence only.",
                              sources=sources)
