"""Cause ranking for the mechanic (plan §5: "ترتيب الأسباب واختيار الفحص").

The chat model reasons (thinking mode) and returns only JSON: the owner's facts, up to three causes in order
and one separating question. The mechanic's reply is then written FROM this list, so the order the owner sees
is the order that was measured on data/eval/diagnosis_scenarios_v1.json.

Variants: "single" (one reasoned answer) and "vote" (several sampled answers merged by rank voting, near-
duplicate causes joined by meaning). The variant is chosen on the development split only.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from ai.complaint import ollama_chat

RANK_PROMPT = """You are an experienced car mechanic. From the complaint and the evidence below, find the most
likely causes. Rules:
- First list the owner's facts, including WHEN the problem happens and when it does NOT.
- Rank causes by how well each one explains ALL the facts together. A cause that a fact rules out goes out.
- Similar solved cases and code definitions are hints from other cars, not proof.
- Use short, plain English part or fault names (for example: "radiator cooling fan relay", "wheel balance").
- The question must ask about something the owner has NOT already said, and it must separate cause 1 from 2.
- When the owner has answered earlier questions, those answers are facts: re-rank with them, and never ask
  the same thing again.
- Urgency: "stop_now" when driving on risks safety or serious damage (brakes that do not hold, temperature
  in the red, oil pressure light, flashing engine light, smoke or burning smell, fuel smell, steering that
  suddenly goes heavy or loose); "soon" when the car can be driven carefully to a mechanic within days;
  "routine" when it can wait for normal service.
Reply with JSON only, no other text:
{"facts": ["..."], "causes": ["most likely", "second", "third"], "question": "...", "urgency": "stop_now|soon|routine"}"""

# A separate urgency question, written from general road-safety principles (what the next drive could cause),
# not from the scenario wording. Measured on dev only by experiments/dev_urgency.py.
URGENCY_PROMPT = """You judge how urgent a car problem is, for an owner who is not a mechanic. Read the owner's
words and the evidence, then answer one question: if the owner keeps driving this car as it is, could the fault
plausibly cause, on the road or soon after: losing brakes, steering or engine power while moving; a fire; an
engine that overheats or runs without oil pressure; or the car cutting out in traffic?
- "stop_now": yes, that risk is plausible from what the owner describes.
- "soon": no such risk, but it needs a mechanic within days.
- "routine": it can wait for the next normal service.
When the evidence fits two levels, choose the more urgent one.
Reply with JSON only: {"risk": "one short sentence", "urgency": "stop_now|soon|routine"}"""

URGENCY = ("stop_now", "soon", "routine")          # most severe first
SAME_CAUSE = 0.68      # BGE-M3 cosine at which two cause names mean the same (set on the dev pairs, REV-058)


def meaning_same(encode, threshold: float = SAME_CAUSE):
    """same(a, b) for merge_votes by meaning, so the app merges votes exactly as the measurement did."""
    def same(a: str, b: str) -> bool:
        va, vb = encode([a, b])
        return float(va @ vb) >= threshold
    return same


def _parse(reply: str) -> dict:
    match = re.search(r"\{.*\}", reply or "", re.DOTALL)
    if not match:
        return {"facts": [], "causes": [], "question": ""}
    empty = {"facts": [], "causes": [], "question": "", "urgency": ""}
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return empty
    # REV-056: a reply whose fields have the wrong type gives no ranking at all, never letters or numbers.
    causes, facts, question = data.get("causes"), data.get("facts", []), data.get("question", "")
    if not isinstance(data, dict) or not isinstance(causes, list) \
            or not all(isinstance(c, str) and c.strip() for c in causes):
        return empty
    urgency = data.get("urgency")
    return {"facts": [f for f in facts if isinstance(f, str)] if isinstance(facts, list) else [],
            "causes": [c.strip() for c in causes][:3],
            "question": question if isinstance(question, str) else "",
            "urgency": urgency if urgency in URGENCY else ""}       # anything else: unknown, never guessed


def rank_once(evidence_message: str, chat=None, temperature: float = 0.0, think: bool = True) -> dict:
    """``think``: qwen3 thinking mode. Off is several times faster; which one the app uses is decided on the
    development scenarios by accuracy AND time per question."""
    chat = chat or (lambda m: ollama_chat(m, think=think, timeout=600.0, options={"temperature": temperature}))
    return _parse(chat([{"role": "system", "content": RANK_PROMPT},
                        {"role": "user", "content": evidence_message}]))


def ask_urgency(evidence_message: str, chat=None, temperature: float = 0.0, prompt: str | None = None) -> dict:
    """The separate urgency question on the same evidence: {"risk": str, "urgency": one of URGENCY or ""}.
    An unreadable reply gives "" (undecided), never a guessed level."""
    chat = chat or (lambda m: ollama_chat(m, think=False, timeout=300.0, options={"temperature": temperature}))
    match = re.search(r"\{.*\}", chat([{"role": "system", "content": prompt or URGENCY_PROMPT},
                                       {"role": "user", "content": evidence_message}]) or "", re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    risk, urgency = data.get("risk"), data.get("urgency")
    return {"risk": risk if isinstance(risk, str) else "", "urgency": urgency if urgency in URGENCY else ""}


URGENCY_SAMPLES = 5
# stop_now when at least this many of the samples say it. Chosen on dev by a rule fixed before the run
# (experiments/dev_urgency_votes.py: lowest 3 x missed + 1 x false): k=1 caught 3 of 7 with 1 false in 17, against
# 1 of 7 for k>=2, on the message the app builds. The majority of 3 had caught 8 of 15 on the held-out set v1.
STOP_VOTES = 1


def judge_urgency(evidence_message: str, chat=None, samples: int = URGENCY_SAMPLES,
                  stop_votes: int = STOP_VOTES) -> str:
    """The mechanic's urgency from ``samples`` answers to the separate question: stop_now when at least
    ``stop_votes`` of them say it, otherwise the majority of the others (a tie goes to the more severe), or "" when
    none could be read. On dev the ranker's own urgency said "soon" in 72 of 72 samples and missed 7 of 7 stop_now."""
    votes = [ask_urgency(evidence_message, chat=chat, temperature=0.7)["urgency"] for _ in range(samples)]
    if sum(v == "stop_now" for v in votes) >= stop_votes:
        return "stop_now"
    return vote_urgency([v for v in votes if v != "stop_now"])


def merge_votes(answers: list[list[str]], same=None) -> list[str]:
    """Rank voting (3, 2, 1 points by position) with causes that mean the same thing joined first.
    ``same(a, b)`` says whether two cause names mean the same; exact match (case-insensitive) by default."""
    same = same or (lambda a, b: a.lower() == b.lower())
    groups: list[list[str]] = []
    score: dict[int, float] = defaultdict(float)
    for causes in answers:
        for pos, cause in enumerate(causes[:3]):
            for gi, group in enumerate(groups):
                if same(group[0], cause):
                    group.append(cause)
                    break
            else:
                groups.append([cause])
                gi = len(groups) - 1
            score[gi] += 3 - pos
    order = sorted(score, key=lambda gi: (-score[gi], gi))
    return [groups[gi][0] for gi in order][:3]


def rank_causes(evidence_message: str, variant: str = "single", samples: int = 3, chat=None, same=None,
                think: bool = True) -> dict:
    if variant == "single":
        return rank_once(evidence_message, chat, think=think)
    answers = [rank_once(evidence_message, chat, temperature=0.7, think=think) for _ in range(samples)]
    best = max(answers, key=lambda a: len(a["causes"]))
    return {"facts": best["facts"], "causes": merge_votes([a["causes"] for a in answers], same),
            "question": best["question"], "urgency": vote_urgency([a.get("urgency", "") for a in answers])}


def vote_urgency(votes: list[str]) -> str:
    """Majority of the known urgencies; a tie goes to the more severe one (safety first); none known: ""."""
    known = [v for v in votes if v in URGENCY]
    if not known:
        return ""
    top = max(known.count(u) for u in URGENCY)
    return next(u for u in URGENCY if known.count(u) == top)
