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
Reply with JSON only, no other text:
{"facts": ["..."], "causes": ["most likely", "second", "third"], "question": "..."}"""


def _parse(reply: str) -> dict:
    match = re.search(r"\{.*\}", reply or "", re.S)
    if not match:
        return {"facts": [], "causes": [], "question": ""}
    empty = {"facts": [], "causes": [], "question": ""}
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return empty
    # REV-056: a reply whose fields have the wrong type gives no ranking at all, never letters or numbers.
    causes, facts, question = data.get("causes"), data.get("facts", []), data.get("question", "")
    if not isinstance(data, dict) or not isinstance(causes, list) \
            or not all(isinstance(c, str) and c.strip() for c in causes):
        return empty
    return {"facts": [f for f in facts if isinstance(f, str)] if isinstance(facts, list) else [],
            "causes": [c.strip() for c in causes][:3],
            "question": question if isinstance(question, str) else ""}


def rank_once(evidence_message: str, chat=None, temperature: float = 0.0) -> dict:
    chat = chat or (lambda m: ollama_chat(m, think=True, timeout=600.0, options={"temperature": temperature}))
    return _parse(chat([{"role": "system", "content": RANK_PROMPT},
                        {"role": "user", "content": evidence_message}]))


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


def rank_causes(evidence_message: str, variant: str = "single", samples: int = 3, chat=None, same=None) -> dict:
    if variant == "single":
        return rank_once(evidence_message, chat)
    answers = [rank_once(evidence_message, chat, temperature=0.7) for _ in range(samples)]
    best = max(answers, key=lambda a: len(a["causes"]))
    return {"facts": best["facts"], "causes": merge_votes([a["causes"] for a in answers], same),
            "question": best["question"]}
