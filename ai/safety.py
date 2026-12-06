"""Red-flag phrases: words an owner uses that mean "stop now" or "see a mechanic soon" (Gemini MSG-024).

They can only RAISE the urgency the cause ranking decided, never lower it: a missed stop_now is the dangerous
error, an extra warning is not. Matching is on the owner's own WORDS only: the normalised phrase inside the
complaint. Each phrase keeps its official source.

Matching by meaning is off. On the 24 development scenarios (2026-12-02) the closest phrase by BGE-M3 to every
one of the 7 stop_now complaints was a "soon" phrase, and soon complaints were often closest to stop_now
phrases (0.60-0.75 cosine either way), so a meaning match would have reversed urgency. Wording alone caught
0 of 7 there and raised no false alarm: it helps only when the owner says the phrase itself.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RED_FLAGS = ROOT / "data/raw/safety/red_flags_ar.json"
RED_FLAGS_V2 = ROOT / "data/raw/safety/red_flags_ar_v2.json"     # 40 more colloquial stop_now phrases (MSG-026)
RED_FLAG_FILES = (RED_FLAGS, RED_FLAGS_V2)                      # each one reaches the app only when approved
LEVELS = ("stop_now", "soon", "routine", "")          # most severe first; "" = undecided
MEANING_MATCH = 0.80                                    # used only with use_meaning=True (off: see above)


def normalise_ar(text: str) -> str:
    """Arabic letter variants and diacritics folded, so «الفرامل مش ماسكه» matches «ماسكة»."""
    text = re.sub(r"[ً-ْـ]", "", text or "")                 # harakat and tatweel
    for a, b in (("[إأآا]", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        text = re.sub(a, b, text)
    return " ".join(text.split())


# Words that make a matched phrase a mention instead of a symptom the owner has now (normalised spelling).
_QUESTION_START = ("يعني ايه", "يعني اية", "ايه معني", "ايه معنى", "هل ", "مين قال")
# «لو الفرامل مش ماسكة أعمل إيه؟» imagines the symptom; «لو سمحت» (please) does not.
_HYPOTHETICAL = re.compile(r"(?:^|\s)و?(?:لو(?!\s*سمحت)|افرض|لنفرض|فرضا|في حاله)(?:\s|$)")
# A question that asks what to do keeps the symptom said before it: «الفرامل مش ماسكة خالص أعمل إيه؟» (REV-061).
_HELP_REQUEST = ("اعمل ايه", "اعمل اي", "اتصرف ازاي", "اتصرف اذاي", "ينفع اكمل", "ينفع اسوق", "اكمل ولا",
                 "اسوق ولا", "اروح فين", "اكلم مين")
_DENIED_AFTER = ("مش حاصل", "مش بيحصل", "مش عندي", "مش موجود", "مش كده", "مش صح", "محصلش", "ما حصلش",
                 "اتصلح", "اتصلحت", "اتظبط", "اتظبطت", "قبل كده بس", "زمان بس",
                 # the owner fixed it himself (Gemini, MSG-027)
                 "صلحتها", "صلحته", "صلحناها", "صلحناه", "اتحل")
# A light described as off, right after its name: «لمبة الزيت مطفية». Only there, because later in the sentence
# «طافي» can mean the engine died: «لمبة الزيت منورة والموتور طافي» is the danger itself (Codex, MSG-029).
_LIGHT_OFF = ("مطفي", "طافي", "مش منور", "مش بتنور", "ما بتنورش", "مبتنورش")
_STATE_WORDS = ("كانت", "بقت", "دلوقتي", "اصلا", "لسه", "خالص")
# Only clear denials before the phrase: «لا»/«مش» are left out on purpose, since «لا الفرامل مش ماسكة خالص!»
# stresses the symptom in Egyptian Arabic. A missed stop_now is worse than an extra warning.
_DENIED_BEFORE = ("مفيش", "ما فيش", "مافيش", "ولا", "مش طالع", "مش بيطلع", "مش شايف", "مش شامم")
_NEG_FILLER = ("اي", "حتي", "خالص", "اصلا", "ابدا")       # «مفيش أي دخان»: words between a denial and the phrase
_POINTS_BACK = ("ده ", "دي ", "الكلام ده", "دا ")
_QUOTES = ("«", "»", '"', "“", "”", "'")
_CLAUSE_END = re.compile(r"[.!؟?\n]|(?:\bبس\b|\bلكن\b|\bبعدين\b)")


_QUOTE_PAIRS = {"«": "»", "“": "”", '"': '"'}


def _quote_spans(text: str) -> list[tuple[int, int]]:
    """Where quoted text sits, from an opening mark to its closing one. An unclosed mark quotes nothing, so a
    stray mark never hides a symptom (a missed stop_now is worse than an extra warning)."""
    spans, i = [], 0
    while i < len(text):
        close = _QUOTE_PAIRS.get(text[i])
        j = text.find(close, i + 1) if close else -1
        if j > i:
            spans.append((i, j))
            i = j + 1
        else:
            i += 1
    return spans


def affirmed(text: str, start: int, end: int) -> bool:
    """True when the phrase at text[start:end] is said as a symptom present now (REV-061): not inside a question
    or quotation marks, not denied right before or after, and not corrected later in the same sentence."""
    before = text[:start]
    clause_start = max(before.rfind(ch) for ch in ".!؟?\n") + 1
    rest = text[end:]
    nxt = _CLAUSE_END.search(rest)
    clause_end = end + (nxt.start() if nxt else len(rest))
    sentence_end = end + next((i for i, ch in enumerate(rest) if ch in ".!؟?\n"), len(rest))
    lead = text[clause_start:start].strip()
    # A question mark counts only for the clause that holds the phrase, and not when the question asks what to do:
    # «الفرامل مش ماسكة خالص، أعمل إيه؟» states the symptom; «يعني إيه الفرامل مش ماسكة؟» asks about words.
    clause_mark = end + next((i for i, ch in enumerate(rest) if ch in ".!؟?\n،,"), len(rest))
    asks_help = any(h in text[end:sentence_end] for h in _HELP_REQUEST)
    if text[clause_mark:clause_mark + 1] in ("؟", "?") and not asks_help:          # a question about it
        return False
    if any(lead.startswith(q) or f" {q}" in f" {lead}" for q in _QUESTION_START):
        return False
    if _HYPOTHETICAL.search(lead):                                                 # imagined, not happening now
        return False
    if any(q in text[max(0, start - 2):start] for q in _QUOTES) or any(q in text[end:end + 2] for q in _QUOTES):
        return False                                                               # quoted: a mention
    if any(a < start and end <= b for a, b in _quote_spans(text)):                 # inside a longer quote (MSG-032)
        return False
    lead_words = lead.split()
    while lead_words and lead_words[-1] in _NEG_FILLER:
        lead_words.pop()
    if any(" ".join(lead_words).endswith(neg) for neg in _DENIED_BEFORE):          # «مفيش (أي) دخان»
        return False
    if any(d in text[end:sentence_end] for d in _DENIED_AFTER):                    # same sentence: «… واتصلح»
        return False
    after = text[end:].split()
    while after and after[0] in _STATE_WORDS:
        after.pop(0)
    if " ".join(after[:2]).startswith(_LIGHT_OFF):                                 # «لمبة الزيت مطفية»
        return False
    # The next sentence counts only when it points back at this one: «… . ده مش حاصل عندي».
    following = text[sentence_end + 1:].lstrip()
    nxt_end = next((i for i, ch in enumerate(following) if ch in ".!؟?\n"), len(following))
    nxt_sentence = following[:nxt_end]
    if nxt_sentence.startswith(_POINTS_BACK) and any(d in nxt_sentence for d in _DENIED_AFTER):
        return False
    return clause_end >= end


# Core stop-now rules written in the code (not a data table): the same safety line the mechanic's own
# instructions carry (ai.mechanic.SYSTEM_PROMPT). They only RAISE urgency and use the same context check as the
# phrases, so a question, quote, denial or correction does not trigger them. Patterns are on normalised text.
# Each rule needs the danger itself, not only the part's name: «ضغط الزيت طبيعي» is a normal reading, and «مش»
# right before the danger word («الحرارة مش في الأحمر») denies it (REV-061, Codex 19:47).
_NOT = r"(?<!مش )(?<!مش في )(?<!مش علي )"
_LIGHT = r"(لمب[هة]|نور|علام[هة]|اشار[هة])"
_RED = r"(ال)?(حمرا|حمراء|احمر)"
_GEARBOX = r"(ال|لل)?(فتيس|قير|نقلات|جير)"
_HOT = r"(عالي[هة]?|مرتفع[هة]?|زايد[هة]?|زياد[هة]|(في\s*)?(ال)?احمر|علي ?الاخر)"
CORE_STOP_NOW = [
    # «علامة إبريق الزيت الحمرا»: up to two words between the light and «الزيت», but never the service reminder
    # («لمبة تغيير الزيت», «ميعاد الزيت»).
    ("oil pressure light", _LIGHT + r"\s*(?:(?!تغيير|ميعاد|صيان)\S+\s+){0,2}(ضغط\s*)?(ال)?زيت(?!\s*(تغيير|ميعاد))"
                           r"|ضغط\s*(ال)?زيت\s*(\S+\s+){0,2}" + _NOT + r"(واطي|وقع|نازل|نزل|قليل|ضعيف|صفر|بيقع)"),
    # «حرارة الموتور في الأحمر» has no «ال» on the heat word; it was missed until 6 Dec 2026 (found with REV-075).
    ("temperature in the red", r"((ال)?حراره(?!\s*" + _GEARBOX + r")|العداد|المؤشر)\S*\s*(\S+\s+){0,3}" + _NOT
                               + r"((لل|ال)?احمر|علي ?الاخر|غليان|بتغلي|بيغلي)"
                               r"|المي[هة]\s*(بتغلي|بتفور)|بخار\s*(\S+\s+){0,2}(طالع|بيطلع)"),
    ("brakes not holding", (r"الفرامل\s*(مش|ما)\s*(ماسك|بتمسك|شغال)"
                           r"|(دواس[هة]|بدال)\s*(ال)?فرامل\s*(\S+\s+){0,3}(نزلت|بتنزل|لتحت|للارض|عميق)"
                           r"|رجلي\s*(بتنزل|بتروح|نزلت)\s*(لتحت|للارض|لتحت اكتر)")),
    # The red brake warning (or the red «!» light) on while driving: low fluid or a failed circuit.
    ("red brake warning light", _LIGHT + r"\s*(\S+\s+){0,5}(الفرامل|التعجب)\S*\s*(\S+\s+){0,4}" + _RED
                                + r"|" + _LIGHT + r"\s*" + _RED + r"\s*(\S+\s+){0,4}(الفرامل|التعجب)"),
    # «ولّع» alone also means switching the lights on («ولّعت النور»), so fire needs what is burning.
    ("smoke or burning smell", (r"دخان|ريح[هة]\s*(حريق|شياط|بلاستيك محروق|سلك محروق|سلك سايح|سلك سخن|سلك بيسيح)"
                                r"|(العربي[هة]|الموتور|الكبوت|السلك|الفيش[هة])\s*(\S+\s+)?(ولع|ولعت|بيولع|مولع)"
                                r"|نار\s*(طالع|في|مسك)")),
    ("fuel smell", r"ريح[هة]\s*(ال)?بنزين"),
    ("exhaust inside the car", r"ريح[هة]\s*(ال)?عادم"),
    ("steering suddenly heavy or loose", r"الدركسيون\s*(\S+\s+){0,2}" + _NOT
                                         + r"(اتقل|تقل|قفل|فلت|سايب)\s*(فجا[هة]|مر[هة] واحد[هة])?"),
    ("tyre burst or flat", (r"(كاوتش|فرد[هة]|عجل[هة]|الاستبن)\S*\s*(\S+\s+){0,6}"
                           r"(فرقع|اتفرقع|انفجر|انفجار|نامت|نايم[هة]|علي الجنط|(حت[هة]|جزء|مكان)\s*منفوخ[هة]|بارز[هة]|بروز|فتق)"
                           r"|(فرقع[هة]|انفجار)\s*(\S+\s+){0,4}(ال)?(كاوتش|فرد[هة]|عجل[هة])")),
    ("engine died while driving", (r"(فصلت|فصل|طفت|طفي|سكت|وقفت)\s*(مني\s*)?فجا[هة]"
                                  r"|(الموتور|العربي[هة])\s*(فصل|فصلت|طفي|طفت|سكت)\s*(\S+\s+){0,2}(وانا|وهي)\s*ماشي")),
    # REV-075: the gearbox's temperature named alone («حرارة الفتيس طبيعية») is a reading, not a danger. The rule
    # needs the heat said to be high, a gearbox that overheats, or its warning light on.
    ("gearbox overheating", (r"(حرار[هة]|سخون[هة])\s*" + _GEARBOX + r"\s*(\S+\s+){0,1}" + _NOT + _HOT
                            + r"|(حرار[هة]|سخون[هة])\s*" + _NOT + _HOT + r"\s*(في\s*)?" + _GEARBOX
                            + r"|" + _GEARBOX + r"\s*(\S+\s+){0,4}(حرار|سخون)\S*(?!\s*(ال)?(موتور|محرك|مي[هة]|جو))"
                            + r"\s*(\S+\s+){0,1}" + _NOT + _HOT
                            + r"|" + _GEARBOX + r"\s*(\S+\s+){0,1}" + _NOT + r"(سخن|سخنت|بيسخن|مسخن|ولع|مولع)"
                            + r"|" + _LIGHT + r"\s*(\S+\s+){0,2}(حرار[هة]|سخون[هة])\s*" + _GEARBOX
                            + r"\s*(\S+\s+){0,1}" + _NOT + r"(ولعت|نورت|منور[هة]|طلعت|ظهرت|شغال[هة])")),
    ("the car says do not drive", r"(ما ?تسوقش|متسوقش|لا تقد|لا تقود|ممنوع القياد[هة]|do not drive)"),
    ("coolant leaking fast", (r"(بينقط|بتنقط|نازل|بيخر)\s*(\S+\s+){0,4}بغزار[هة]|بغزار[هة]\s*(\S+\s+){0,3}(علي الارض|تحت)"
                             r"|(القرب[هة]|الرديتير)\s*(\S+\s+){0,2}(فاضي[هة]|فضيت|نشفت)")),
]


# REV-075 (Codex, MSG-049): «حرارة الفتيس كانت عالية امبارح ودلوقتي طبيعية» is a heat that came and went, not one
# present now. Only the two temperature rules can be "over": a light that came on and went off, brakes that failed
# once or smoke stay stop_now, since an intermittent fault there is still the danger. A heat that is over is not
# dropped either: the assistant raises it to "soon" (ai.mechanic), never lower.
_TRANSIENT_RULES = ("gearbox overheating", "temperature in the red")
# Consume from the end of the heat report. Skipping arbitrary words here can
# assign a different component's normal reading to the overheating component.
_NOW_NORMAL = re.compile(
    r"[\s،,]*(?:(?:امبارح|الصبح|جدا|بس|لكن)[\s،,]+)*و?"
    r"(?:(?:دلوقتي|حاليا|النهارده|الوقتي)\s+|(?=رجعت|بقت|نزلت|هديت))"
    r"(?:(?:رجعت|بقت|نزلت|هديت)\s+)?(?:لل|ال)?"
    r"(?:طبيعيه?|تمام|كويسه?|عاديه?|مظبوطه?|علي ?النص|نص)\b"
)
# Anything after «it is normal now» that brings the heat back keeps it a danger: «… ودلوقتي طبيعية بس بتعلى تاني».
_STILL_THERE = ("بس", "لكن", "تاني", "لسه", "بترجع", "بيرجع", "بتعلي", "بيعلي", "ساعات", "احيانا", "كل شويه")


def _over_now(text: str, end: int) -> bool:
    """The danger matched before ``end`` is said, later in the same sentence, to be normal now, with nothing after
    that bringing it back."""
    rest = text[end:]
    sentence = rest[:next((i for i, ch in enumerate(rest) if ch in ".!؟?\n"), len(rest))]
    now = _NOW_NORMAL.match(sentence)
    if now is None:
        return False
    tail = " ".join(sentence[now.end():].split())
    return not any(w in tail for w in _STILL_THERE)


def _core_matches(text: str) -> tuple[list[str], list[str]]:
    """(present now, over now): core rules the owner's words state as a symptom present now, and temperature
    rules said to have been high and to be normal now."""
    norm = normalise_ar(text)
    hits, over = [], []
    for name, pattern in CORE_STOP_NOW:
        said = [m for m in re.finditer(pattern, norm) if affirmed(norm, m.start(), m.end())]
        if not said:
            continue
        if name in _TRANSIENT_RULES and all(_over_now(norm, m.end()) for m in said):
            over.append(name)
        else:
            hits.append(name)
    return hits, over


def core_stop_now(text: str) -> list[str]:
    """Names of the core stop-now rules the owner's words trigger as a symptom present now (REV-061 context)."""
    return _core_matches(text)[0]


def core_resolved(text: str) -> list[str]:
    """Temperature rules the owner says were high before and are normal now (REV-075): at least "soon"."""
    return _core_matches(text)[1]


def most_severe(*levels: str) -> str:
    known = [lv for lv in levels if lv in LEVELS[:3]]
    return min(known, key=LEVELS.index) if known else ""


class RedFlags:
    def __init__(self, phrases: list[dict], encode=None, use_meaning: bool = False):
        self.phrases = [p for p in phrases if isinstance(p, dict) and isinstance(p.get("phrase_ar"), str)
                        and p["phrase_ar"].strip() and p.get("urgency") in ("stop_now", "soon")
                        and str(p.get("source_url", "")).startswith(("https://", "http://"))]
        self.encode = encode if use_meaning else None
        self._norm = [normalise_ar(p["phrase_ar"]) for p in self.phrases]
        self._vectors = self.encode([p["phrase_ar"] for p in self.phrases]) if (self.encode and self.phrases) else None

    @classmethod
    def load(cls, encode=None, path: Path = RED_FLAGS, use_meaning: bool = False) -> RedFlags | None:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("phrases", []) if isinstance(data, dict) else data, encode, use_meaning)

    @classmethod
    def load_many(cls, paths, encode=None, use_meaning: bool = False) -> RedFlags | None:
        """The phrases of every given file that exists, as one table; None when there are none."""
        phrases = []
        for path in paths:
            if Path(path).exists():
                data = json.loads(Path(path).read_text(encoding="utf-8"))
                phrases += data.get("phrases", []) if isinstance(data, dict) else data
        return cls(phrases, encode, use_meaning) if phrases else None

    def found(self, complaint: str) -> list[dict]:
        """Phrases the owner says he has NOW, most severe first. A phrase inside a question, a quote, a denial or
        a later correction is a mention, not a symptom, and does not count (REV-061)."""
        text = normalise_ar(complaint)
        hits = {i for i, n in enumerate(self._norm) if n and any(affirmed(text, m.start(), m.end())
                                                                    for m in re.finditer(re.escape(n), text))}
        if self._vectors is not None and complaint.strip():
            # Compare against each clause of the complaint, so one short warning inside a long story counts.
            clauses = [c for c in re.split(r"[،,.؟?!\n]|\bو(?=\S)", complaint) if len(c.strip()) > 3] or [complaint]
            scores = self.encode(clauses) @ self._vectors.T
            hits |= {int(j) for j in range(scores.shape[1]) if float(scores[:, j].max()) >= MEANING_MATCH}
        found = [self.phrases[i] for i in hits]
        return sorted(found, key=lambda p: LEVELS.index(p["urgency"]))

    def floor(self, complaint: str) -> str:
        """The urgency the owner's words alone demand ("" when none)."""
        found = self.found(complaint)
        return found[0]["urgency"] if found else ""
