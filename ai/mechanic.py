"""The mechanic assistant (T14, docs/AI-MECHANIC-PLAN-AR.md): complaint + car evidence -> an Egyptian reply.

Everything the chat model may say comes from the evidence assembled here: the likely car system (model 1), real
solved cases (model 2), generic code definitions (OBDex, CC0) and the session's scan and readings. The model is
told to use nothing else. When the local chat model is not running, the evidence is still returned and the
reply says why it is missing; nothing is invented to fill the gap.
"""
from __future__ import annotations

import json
import re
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
    from ai.explain import scan_incomplete, scan_parts, scan_responders, scan_scope_text
    from core.analytics.motion import observed_context
    if session is None:
        return {"connected": False, "has_data": False}
    # REV-053: where the data came from decides whether it may speak for the owner's car.
    origin = session.meta.origin.value
    if origin == "synthetic":
        return {"connected": False, "has_data": False,
                "excluded": "synthetic demo data is not evidence about the owner's car"}
    from core.schema import LIVE_SNAPSHOT_NOTE
    live = origin == "live_obd" and LIVE_SNAPSHOT_NOTE in (session.meta.notes or [])
    source = ("live readings from the owner's adapter on the open connection, read so far and not saved" if live
              else "saved live recording from the owner's adapter" if origin == "live_obd"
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
            if live:
                if data[col].notna().iloc[-1]:
                    readings[col]["now"] = round(float(s.iloc[-1]), 1)
                else:
                    readings[col]["last_value"] = round(float(s.iloc[-1]), 1)
                    last_sample = data.loc[data[col].notna()].iloc[-1]
                    readings[col]["last_t_s"] = float(last_sample["t_s"])
    context = observed_context(session)
    # Guided parked tests finished on this open connection (core/guided_tests.py), carried as snapshot notes.
    from core.guided_tests import EVIDENCE_PREFIX
    guided = [n for n in (session.meta.notes or []) if n.startswith(EVIDENCE_PREFIX)] if live else []
    # REV-053: "has_data" says car data is in the evidence; "connected" only that it is the open connection now.
    return {"connected": live, "has_data": True, "live": live, "origin": origin, "source": source, "recorded_at": recorded_at,
            "scan": "not_run" if not scan else ("incomplete" if scan_incomplete(scan) else "complete"),
            # REV-047: the same scope sentence as the verdict (ai.explain.scan_scope_text): it never says the engine
            # or the transmission answered unless an answering address was recorded.
            "scan_scope": scan_scope_text(scan)[1].strip() if scan else "no code scan was run",
            "scan_scope_ar": scan_scope_text(scan)[0].strip() if scan else "",
            "scan_responders": scan_responders(scan) if scan else [],
            "mil": scan.get("mil"), "codes": [explain_code(c) for c in codes], "readings": readings,
            "context_seconds": {k: round(v) for k, v in (context or {}).items() if k.endswith("_s") and v},
            "guided_tests": guided}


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
Address the owner in the masculine singular (انت، عندك، لاحظت), the usual Egyptian form for a reader you do not know.
Never join Arabic and Latin letters inside one word: write a part's name in Arabic letters, or the English name
alone in parentheses.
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
    question: str = ""                 # the separating question to show with an answer box
    urgency: str = ""                  # stop_now | soon | routine | "" (not decided)
    history: list[dict] = field(default_factory=list)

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
    if evidence.get("has_data"):
        if evidence.get("live"):
            lines.append(f"Evidence source: {evidence['source']}, connected since {evidence['recorded_at']}. "
                         "These are live readings so far; 'now' is the latest value read.")
        else:
            lines.append(f"Evidence source: {evidence['source']}, recorded {evidence['recorded_at']}. "
                         "It is a past recording, not a live reading now.")
        scan_label = "Scan when the connection opened" if evidence.get("live") else "Scan in that recording"
        lines.append(f"{scan_label}: {evidence['scan']} ({evidence['scan_scope']}); MIL: {evidence['mil']}")
        for c in evidence["codes"]:
            if c["known"]:
                lines.append(f"Code {c['code']} (generic definition): {c['title']}; causes by likelihood: "
                             f"{'; '.join(c['causes'])}")
            else:
                lines.append(f"Code {c['code']}: {c['note']}")
        for col, r in evidence["readings"].items():
            now = f", now {r['now']}" if "now" in r else ""
            if "last_t_s" in r:
                now = f", current value unavailable; last observed {r['last_value']} {r['unit']} at t_s={r['last_t_s']}"
            lines.append(f"Reading {col}: {r['min']} to {r['max']} {r['unit']}{now}")
        if evidence["context_seconds"]:
            lines.append(f"Operating context (seconds): {evidence['context_seconds']}")
        for g in evidence.get("guided_tests", []):
            lines.append(f"{g} (the owner ran it parked on this connection; generic limits, not this car's manual)")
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
Add no detail that is not in the draft or the evidence. Never join Arabic and Latin letters inside one word
(write «الحرارة», not «التمperature»). Output only the rewritten reply."""


STOP_NOW_AR = ("وقّف العربية في أول مكان آمن واطفي الموتور. ما تكملش سواقة بالحالة دي؛ "
               "اطلب ونش أو فني يجيلك.")


_AR_LETTER = "ء-غف-ي"          # Arabic letters; the tatweel (U+0640) is left out on purpose
_MIXED = re.compile(f"[{_AR_LETTER}][A-Za-z]|[A-Za-z][{_AR_LETTER}]")


def mixed_words(text: str | None) -> list[str]:
    """Words that join Arabic and Latin letters (seen in real replies: «التمperature»); the owner cannot read
    them. «لمبة الـABS», with the tatweel, is the usual way to write a light or code name and is not counted."""
    return [w for w in (text or "").split() if _MIXED.search(w)]


# English part words -> the Egyptian name. Used twice (5 Dec 2026: a packaged reply kept «التمperature» after both
# rewrite passes and called the radiator «المكثف», the A/C condenser): the writer is told the names of the parts its
# evidence mentions, and a mixed word still left at the end is replaced by the name of the part it spells.
PART_AR = {
    "temperature": "الحرارة", "radiator": "الرادياتير", "thermostat": "الثرموستات", "coolant": "مية التبريد",
    "gasket": "الجوان", "sensor": "الحساس", "fan": "المروحة", "pump": "الطرمبة", "relay": "الكتاوت",
    "fuse": "الفيوز", "battery": "البطارية", "alternator": "الدينامو", "starter": "المارش",
    "compressor": "الكمبروسر", "condenser": "سربنتينة التكييف", "pressure": "الضغط", "clutch": "الدبرياج",
    "brake": "الفرامل", "belt": "السير", "hose": "الخرطوم", "valve": "البلف", "injector": "البخاخ",
}
UNCLEAR_WORD = "(كلمة مش واضحة)"
_DTC = "[PBCUpbcu][0-9][0-9A-Fa-f]{3}"      # a trouble code: system letter and four characters (SAE J2012)


def part_names(text: str) -> list[tuple[str, str]]:
    """The parts in ``PART_AR`` that the text names, as (English, Egyptian)."""
    low = (text or "").lower()
    return [(en, ar) for en, ar in PART_AR.items() if re.search(rf"\b{en}s?\b", low)]


def repair_mixed(text: str | None) -> str | None:
    """Last guard after the rewrite passes: a word that still joins Arabic and Latin letters becomes the Egyptian
    name of the part its Latin letters spell («التمperature» -> «الحرارة», «وجasket» -> «والجوان»), or
    «(كلمة مش واضحة)» when no part matches. Punctuation around the word stays."""
    if not text:
        return text

    def fix(m: re.Match) -> str:
        word = m.group()
        if not _MIXED.search(word):
            return word
        latin = "".join(re.findall("[A-Za-z]+", word)).lower()
        arabic = re.match(f"[{_AR_LETTER}]*", word).group(0)
        name = next((ar for en, ar in PART_AR.items()
                     if len(latin) >= 3 and (en.endswith(latin) or en.startswith(latin) or latin == en)), None)
        if name is None:
            return UNCLEAR_WORD
        conj = arabic[0] if arabic[:1] in ("و", "ف", "ب") and len(arabic) <= 2 else ""
        return conj + name

    # REV-071: a trouble code stuck to an Arabic word («كودP0420», «P0420دا») is split off with a space, so its
    # letter is never taken for half of a mixed word.
    text = re.sub(f"(?<=[{_AR_LETTER}])(?={_DTC})", " ", text)
    text = re.sub(f"(?<={_DTC})(?=[{_AR_LETTER}])", " ", text)
    return re.sub(f"[{_AR_LETTER}A-Za-z]+", fix, text)


# A manual page reference in a reply: «(ص 12)», «صفحة 8-41», «الصفحة ١٢», «(page 3)», «p. 12», with or without
# parentheses; a following «في» goes with it («راجع صفحة 999 في الدليل» -> «راجع الدليل»). REV-063: the dual and
# plural with a list of pages too, «الصفحتين ٩٩٨ و٩٩٩», «صفحات 12، 13 و14», «pages 3 and 4», each page checked.
_PAGE_NUM = r"[\d٠-٩]+(?:\s*[-–]\s*[\d٠-٩]+)?"
_PAGE_SEP = r"(?:\s*[,،]\s*(?:و\s*|and\s+|&\s*)?|[ \t]*[و&][ \t]*|[ \t]+and[ \t]+)"
_PAGE_REF = re.compile(r"(?P<lead>[ \t]*\(\s*)?(?<!\w)(?:(?P<pre>[وبف])(?=ال))?(?P<al>ال)?"
                       r"(?P<word>صفحتين|صفحتان|صفحتي|صفحات|صفحة|صفحه|ص|pages?|pp?\.)\s*\.?\s*"
                       r"(?:(?:رقم|أرقام|ارقام|numbers?|nos?\.|#)\s*)?"
                       rf"(?P<num>{_PAGE_NUM}(?:{_PAGE_SEP}{_PAGE_NUM})*)"
                       r"(?P<close>\s*\))?(?P<tail>[ \t]+في(?=[ \t]))?",
                       re.IGNORECASE)
# Pages the evidence really cites: the owner checks and the dashboard lights from one car's manual.
_CITED_PAGE = re.compile(r"^(?:Safe owner check|Warning light in the).*?manual p\. ([\d٠-٩][\d٠-٩\-–]*)", re.MULTILINE)
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩–", "0123456789-")


def _page_key(text: str) -> str:
    return re.sub(r"\s+", "", text.translate(_ARABIC_DIGITS))


def keep_supported_pages(reply: str | None, evidence: str = "") -> str | None:
    """Keep a manual page reference only when the evidence cites that page; remove every other one, in parentheses
    or not (REV-063: «راجع صفحة 999 في دليل العربية» stayed in a reply with no manual in the evidence)."""
    if not reply:
        return reply
    cited = {_page_key(p) for p in _CITED_PAGE.findall(evidence or "")}

    def fix(m: re.Match) -> str:
        pages = [p.strip() for p in re.split(_PAGE_SEP, m.group("num"))]
        keep = [p for p in pages if _page_key(p) in cited]
        if len(keep) == len(pages):
            return m.group(0)
        if not keep:
            if m.group("lead") and not m.group("close"):    # an opening bracket alone: keep it balanced
                return "("
            return " " if m.group("tail") else ""
        # Some pages are cited: name those alone, singular or plural, in the reference's own language.
        if m.group("word")[0].isascii():
            words = ("p. " if m.group("word").lower().startswith("p") and len(m.group("word")) <= 3 else "page ",
                     "pages ")
            joined = " and ".join(keep)
        else:
            words = ("صفحة ", "صفحات ")
            joined = " و".join(keep)
        word = (m.group("al") or "") + words[0 if len(keep) == 1 else 1]
        return f"{m.group('lead') or ''}{m.group('pre') or ''}{word}{joined}{m.group('close') or ''}{m.group('tail') or ''}"
    out = _PAGE_REF.sub(fix, reply)
    return re.sub(r"[ \t]+$", "", re.sub(r"[ \t]{2,}", " ", out), flags=re.MULTILINE)


# The writer sometimes fills the page slot with a placeholder when the evidence cites no page (EXE check, 5 Dec 2026:
# «(التحقق: المحرك بارد، صفحة: لا صفحة)»). The slot goes; a real page number is left to keep_supported_pages.
_NO_PAGE = r"(?:لا|مفيش|مافيش|بدون|مش[ \t]+موجود[ةه]?|غير[ \t]+(?:متاح|موجود|معروف)[ةه]?|none|no|n/?a|-)"
_EMPTY_PAGE = re.compile(r"[ \t]*[،,؛;][ \t]*(?:ال)?(?:صفحة|صفحه|page)[ \t]*:[ \t]*" + _NO_PAGE +
                         r"(?:[ \t]+(?:صفحة|صفحه|page))?(?=[ \t]*(?:[).\n]|$))", re.IGNORECASE)
_ONLY_EMPTY_PAGE = re.compile(r"[ \t]*\([ \t]*(?:ال)?(?:صفحة|صفحه|page)[ \t]*:[ \t]*" + _NO_PAGE +
                              r"(?:[ \t]+(?:صفحة|صفحه|page))?[ \t]*\)", re.IGNORECASE)


def drop_empty_page_fields(text: str | None) -> str | None:
    """Remove «صفحة: لا صفحة» / "page: none" left by the writer; nothing else changes."""
    if not text:
        return text
    return _ONLY_EMPTY_PAGE.sub("", _EMPTY_PAGE.sub("", text))


def strip_page_refs(reply: str | None) -> str | None:
    """Remove every manual page reference: for a reply whose evidence cites no manual page."""
    return keep_supported_pages(reply, "")


def needs_rewrite(reply: str | None) -> bool:
    """True when a reply lacks one of the four headings, is not mostly Arabic script, or has mixed words."""
    if not reply:
        return False
    letters = [ch for ch in reply if ch.isalpha()]
    arabic = sum("؀" <= ch <= "ۿ" for ch in letters)
    return (any(h not in reply for h in HEADINGS) or bool(letters and arabic / len(letters) < 0.6)
            or bool(mixed_words(reply)))


def _reasoned_chat(messages: list[dict]) -> str:
    """The reply step thinks before answering (qwen3 thinking mode); the translation step does not need to."""
    return ollama_chat(messages, think=WRITER_THINK, timeout=600.0)


CAUSE_VARIANT = "vote"           # chosen on the dev scenarios with the pattern table (vote_kb, 2026-12-02)
# Thinking off for ranking and writing (dev, 2026-12-02): vote_kb_fast 62.5 % / 66.7 % / ruled-out first 4.2 %
# in 54 s per question, against 62.5 % / 70.8 % / 8.3 % in several minutes with thinking.
CAUSE_THINK = False
WRITER_THINK = False


def question_from_reply(reply: str | None) -> str:
    """The separating question the reply asks the owner (text under its heading), or "" when there is none."""
    if not reply or HEADINGS[1] not in reply:
        return ""
    rest = reply.split(HEADINGS[1], 1)[1]
    for heading in HEADINGS[2:]:
        rest = rest.split(heading, 1)[0]
    return " ".join(rest.replace("*", "").split()).strip()


def history_lines(history: list[dict], translated: list[str | None]) -> list[str]:
    """The owner's answers to earlier questions, given to the ranker and the writer as facts."""
    lines = ["Owner's answers to your earlier questions (these are facts about this car; re-rank with them):"]
    for turn, en in zip(history, translated):
        lines.append(f"- You asked: {turn['question']} | the owner answered: {turn['answer']}"
                     + (f" (English: {en})" if en else ""))
    return lines


def app_ranker(models):
    """The cause ranker exactly as the app runs it (CAUSE_VARIANT, CAUSE_THINK). experiments/eval_causes.py
    measures this same function with its "app" setting, so the number it reports is the app's (REV-054)."""
    from ai.causes import meaning_same, rank_causes
    encoder = getattr(getattr(models, "embedding", None), "encoder", None)
    # Votes are merged by meaning, as in the measurement; exact text alone splits «fan relay» variants.
    same = meaning_same(lambda t: encoder.encode(list(t), normalize_embeddings=True,
                                                convert_to_numpy=True)) if encoder is not None else None
    return lambda msg: rank_causes(msg, variant=CAUSE_VARIANT, think=CAUSE_THINK, same=same)


PROGRESS_STEPS = ("understand", "search", "rank", "urgency", "write")   # what ask_mechanic reports, in order
SIMILAR_CASES = 5   # what every measurement used (experiments/eval_causes.py, eval_followup.py, dev_urgency.py)


def ask_mechanic(complaint: str, models, session=None, chat=ollama_chat, k_similar: int = SIMILAR_CASES,
                 answer_chat=None, ranker=None, vehicle: dict | None = None,
                 history: list[dict] | None = None, urgency_judge=None, progress=None) -> MechanicAnswer:
    """``models`` is ai.complaint.AveragedComplaintModel (or anything with top/similar). ``chat`` translates;
    ``progress(step, info)``: told as each step starts (PROGRESS_STEPS, in order), so the page can show the wait;
    it changes nothing in the reply.
    ``answer_chat`` writes the reply (thinking mode by default; the same as ``chat`` when a test passes one).
    ``history``: earlier turns of this conversation, [{"question": ..., "answer": ...}], oldest first.
    ``urgency_judge(message) -> level``: decides urgency (ai.causes.judge_urgency in the app); without one, the
    ranker's own level stands."""
    history = [t for t in (history or []) if t.get("answer", "").strip()]
    answer_chat = answer_chat or (_reasoned_chat if chat is ollama_chat else chat)
    if urgency_judge is None and ranker is None and chat is ollama_chat:
        from ai.causes import judge_urgency
        urgency_judge = judge_urgency
    if ranker is None and chat is ollama_chat:
        ranker = app_ranker(models)
    step = progress or (lambda name, info=None: None)
    evidence = session_evidence(session)
    step("understand")
    try:
        translation = translate_complaint(complaint, chat=chat)
    except OSError:
        translation = None
    answers_en: list[str | None] = []
    for turn in history:
        try:
            answers_en.append(translate_complaint(turn["answer"], chat=chat))
        except OSError:
            answers_en.append(None)
    # The owner's answers sharpen the search for the system, the cases and the patterns too.
    query = " ".join([translation or complaint, *[a or t["answer"] for a, t in zip(answers_en, history)]])
    step("search")
    systems = models.top(query, 3)
    similar = models.similar(query, k_similar)
    sources = [c["link"] for c in similar] + ([DTC_SOURCE] if evidence.get("codes") else [])
    index = getattr(models, "patterns", None)
    withheld: list = []                     # REV-064: patterns for vehicles or equipment this car may not have
    patterns = (index.closest(query, 3, text_ar=complaint, vehicle=vehicle, withheld=withheld)
                if index is not None else [])
    checks = getattr(models, "owner_checks", None)
    checks_vehicle = getattr(models, "owner_checks_vehicle", None)
    from ai.knowledge import same_vehicle
    checks_apply = bool(checks) and same_vehicle(checks_vehicle, vehicle)      # REV-060: one car's manual only
    message = build_user_message(complaint, translation, systems, similar, evidence, patterns,
                                 checks if checks_apply else None)
    if not checks_apply:
        message += "\nNo owner's-manual checks are in this evidence: cite no manual page."
    if checks and not checks_apply:
        message += ("\nOwner checks from one car's manual were not added: this car's make, model, year or market "
                    "is unknown or differs from that manual's car.")
    if withheld:
        message += ("\nSome close fault patterns were left out: they apply only to certain cars, gearboxes or "
                    "equipment, and this car is not known to match them. Do not assume this car has them.")
    lights = getattr(models, "lights", None)
    if lights is not None:
        from ai.knowledge import light_lines
        found = lights.mentioned(complaint)
        if found and lights.applies_to(vehicle):        # REV-059: one car's manual only for that car
            message += "\n" + "\n".join(light_lines(found, lights.vehicle))
        elif found:
            message += ("\nA warning light is mentioned, but the owner's manual instructions were not added: "
                        "this car's make, model and year are unknown or differ from the manual's car.")
    if history:
        message += "\n" + "\n".join(history_lines(history, answers_en))
    ranked = {"facts": [], "causes": [], "question": "", "urgency": ""}
    step("rank", {"cases": len(similar)})
    try:
        if ranker is not None:
            ranked = ranker(message)
    except OSError:
        pass
    step("urgency")
    try:
        judged = urgency_judge(message) if urgency_judge is not None else ""
        if judged:                      # the separate question decides; the ranker's level is only a fallback
            ranked["urgency"] = judged
    except OSError:
        pass
    # Core stop-now signs written in code (ai.safety.CORE_STOP_NOW, the same line SYSTEM_PROMPT carries): always on,
    # they only raise urgency. Found by the owner's words, each text on its own, with the REV-061 context check.
    from ai.safety import core_resolved, core_stop_now, most_severe
    texts = [complaint, *[t["answer"] for t in history]]
    core = sorted({name for text in texts for name in core_stop_now(text)})
    if core:
        ranked["urgency"] = "stop_now"
        message += "\nThe owner's words state a core stop-now sign: " + "; ".join(core) + "."
    # REV-075: a temperature the owner says was high and is normal now is not a stop_now, but it is never routine.
    over = sorted({name for text in texts for name in core_resolved(text)} - set(core))
    if over:
        ranked["urgency"] = most_severe(ranked.get("urgency", ""), "soon")
        message += "\nThe owner says this was high before and is normal now; check it soon: " + "; ".join(over) + "."
    flags = getattr(models, "red_flags", None)
    if flags is not None:                 # the owner's own words can only raise the urgency, never lower it
        from ai.safety import most_severe
        # The complaint and each answer are read on their own: a denial in an answer to another question must not
        # cancel a symptom the complaint states (REV-061). A later correction of a stated stop_now symptom is
        # left standing on purpose: an extra warning is safer than a missed one.
        said, seen_ids = [], set()
        for text in [complaint, *[t["answer"] for t in history]]:
            for p in flags.found(text):
                if p.get("id") not in seen_ids:
                    seen_ids.add(p.get("id"))
                    said.append(p)
        said.sort(key=lambda p: ("stop_now", "soon").index(p["urgency"]))
        if said:
            ranked["urgency"] = most_severe(ranked.get("urgency", ""), said[0]["urgency"])
            message += ("\nThe owner's own words match official warning guidance: "
                        + "; ".join(f"«{p['phrase_ar']}» ({p['urgency']}, {p['source_url']})" for p in said[:3]))
    if ranked["causes"]:
        # The measured ranking decides the order; the writer explains it, it does not re-rank.
        message += ("\nCauses ranked from the evidence (use exactly these, in this order): "
                    + "; ".join(f"{i}. {c}" for i, c in enumerate(ranked["causes"], 1))
                    + (f"\nSeparating question to ask: {ranked['question']}" if ranked["question"] else "")
                    + (f"\nUrgency decided from the evidence: {ranked['urgency']}" if ranked.get("urgency") else ""))
    names = part_names(message)
    if names:   # 5 Dec 2026: «radiator» came back as «المكثف» (the A/C condenser)
        message += ("\nEgyptian names of the parts named here (use these words): "
                    + "; ".join(f"{en} = {ar}" for en, ar in names))
    step("write")
    try:
        reply = answer_chat([{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": message}])
        if needs_rewrite(reply):   # wrong language or missing parts: one rewrite pass, reasoning unchanged
            reply = chat([{"role": "system", "content": REWRITE_PROMPT},
                          {"role": "user", "content": f"Evidence:\n{message}\n\nDraft reply:\n{reply}"}])
            if mixed_words(reply):   # a word like «جasket» survived (seen 2026-12-03): one more pass, no more
                bad = "، ".join(f"«{w}»" for w in mixed_words(reply))
                reply = chat([{"role": "system", "content": REWRITE_PROMPT},
                              {"role": "user", "content": f"These words join Arabic and Latin letters; write each "
                                                          f"one in Arabic letters: {bad}\n\nEvidence:\n{message}"
                                                          f"\n\nDraft reply:\n{reply}"}])
        reply = repair_mixed(reply)                      # whatever is still mixed: the part's name, never the glitch
        reply = drop_empty_page_fields(reply)            # «صفحة: لا صفحة» when the evidence has no page
        reply = keep_supported_pages(reply, message)     # REV-063: only pages the evidence itself cites stay
        if ranked.get("urgency") == "stop_now" and not reply.startswith(STOP_NOW_AR):
            reply = STOP_NOW_AR + "\n\n" + reply       # fixed wording: the model cannot soften or drop it
        return MechanicAnswer(complaint, translation, systems, similar, evidence, reply, "ok", sources=sources,
                              ranked_causes=ranked["causes"], urgency=ranked.get("urgency", ""),
                              question=question_from_reply(reply) or ranked["question"], history=list(history))
    except OSError as exc:
        return MechanicAnswer(complaint, translation, systems, similar, evidence, None, "chat_unavailable",
                              note=f"Local chat model not reachable ({type(exc).__name__}); showing the evidence only.",
                              sources=sources)
