"""DEV check of the follow-up loop: does the owner's answer to the separating question improve the ranking?

For each development scenario: turn 1 ranks causes and asks a question; a SIMULATED owner answers it; turn 2
ranks again with the answer as a fact. The simulated owner is the chat model told the scenario's real first
cause and told never to name it or any part: it answers only with what an owner could see, hear, feel or
smell. It knows more than a real owner, so this measures the loop under favourable answers. Answers whose
English translation repeats a word of the real cause are counted as leaks and reported apart.

    .venv/Scripts/python.exe experiments/eval_followup.py
Output: models/causes/dev_followup.json (development only; the test split is not read)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import numpy as np
from eval_causes import FROZEN_PATH, MATCH, SCEN, SPLIT, check_split

from ai.causes import judge_urgency, rank_causes
from ai.complaint import (
    AveragedComplaintModel,
    ComplaintModel,
    EmbeddingComplaintModel,
    ollama_chat,
    translate_complaint,
)
from ai.knowledge import PatternIndex
from ai.mechanic import (
    CAUSE_THINK,
    build_user_message,
    history_lines,
    owner_checks,
)
from ai.safety import core_stop_now, most_severe

OWNER_PROMPT = """You are the owner of this car and you are not a mechanic. The real fault is a secret you must
never say: "{cause}". Never name it, any part, or any mechanical term. Answer the mechanic's question in ONE
short sentence of everyday Egyptian Arabic, only with what an owner could see, hear, feel or smell that fits
that fault. If an owner could not know the answer, say: مش عارف."""
VARIANT = "vote"
STOP = {"the", "and", "or", "of", "a", "an", "in", "on", "to", "with", "valve", "system"}


def leaked(answer_en: str, cause: str) -> bool:
    words = {w for w in re.findall(r"[a-z]{4,}", cause.lower()) if w not in STOP}
    return any(w in (answer_en or "").lower() for w in words)


def main() -> None:
    entry = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))["diagnosis_scenarios_v1.json"]
    if hashlib.sha256(SCEN.read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit("scenarios changed after freezing; not evaluating")
    all_scenarios = json.loads(SCEN.read_text(encoding="utf-8"))["scenarios"]
    dev = set(check_split(entry, SPLIT, [s["id"] for s in all_scenarios])["dev"])
    scenarios = [s for s in all_scenarios if s["id"] in dev]

    m3 = EmbeddingComplaintModel(ROOT / "models/complaint_system_m3", ROOT / "models/embeddings/bge-m3",
                                 device="cpu")   # GPU left to the chat model (HTTP 500 when both shared it)
    models = AveragedComplaintModel(m3, ComplaintModel.load(ROOT / "models/complaint_system"))

    def vec(texts):
        return m3.encoder.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)

    def same(a, b):
        va, vb = vec([a, b])
        return float(va @ vb) >= MATCH

    kb = PatternIndex.load(vec)

    def score(ranked, s):
        expected, wrong = s["expected_causes"], [w["cause"] for w in s["wrong_causes"]]
        if not ranked:
            return {"top1_any": False, "top3_first": False, "wrong_first": False}
        se, sw = vec(ranked) @ vec(expected).T, vec(ranked[:1]) @ vec(wrong).T
        best = float(se[0].max())
        return {"top1_any": best >= MATCH, "top3_first": bool((se[:, 0] >= MATCH).any()),
                "wrong_first": float(sw.max()) >= MATCH and float(sw.max()) > best}

    details = []
    for s in scenarios:
        en = translate_complaint(s["complaint_ar"])
        msg = build_user_message(s["complaint_ar"], en, models.top(en, 3), models.similar(en, 5),
                                 {"connected": False}, kb.closest(en, 3, text_ar=s["complaint_ar"]), owner_checks())
        turn1 = rank_causes(msg, variant=VARIANT, same=same, think=CAUSE_THINK)          # as the app runs it
        judged1 = judge_urgency(msg)                                     # urgency as the app decides it
        question = turn1["question"]
        answer = ollama_chat([{"role": "system", "content": OWNER_PROMPT.format(cause=s["expected_causes"][0])},
                              {"role": "user", "content": question or "Tell me more about the problem."}])
        answer_en = translate_complaint(answer)
        history = [{"question": question, "answer": answer}]
        msg2 = msg + "\n" + "\n".join(history_lines(history, [answer_en]))
        turn2 = rank_causes(msg2, variant=VARIANT, same=same, think=CAUSE_THINK)
        judged2 = judge_urgency(msg2)
        # The app raises urgency to stop_now on the core signs in the owner's words (ai.safety.CORE_STOP_NOW).
        floor1 = "stop_now" if core_stop_now(s["complaint_ar"]) else ""
        floor2 = "stop_now" if (floor1 or core_stop_now(answer)) else ""
        details.append({"id": s["id"], "system": s["system"], "question": question, "answer_ar": answer,
                        "answer_en": answer_en, "leak": leaked(answer_en, s["expected_causes"][0]),
                        "turn1": turn1["causes"], "turn2": turn2["causes"], "expected": s["expected_causes"],
                        "score1": score(turn1["causes"], s), "score2": score(turn2["causes"], s),
                        "safety": s.get("safety"),
                        "urgency1": most_severe(judged1 or turn1.get("urgency", ""), floor1),
                        "urgency2": most_severe(judged2 or turn2.get("urgency", ""), floor2)})
        print(f"{len(details)}/{len(scenarios)} {s['id']}", flush=True)

    def rate(rows, turn, key):
        return round(float(np.mean([r[f"score{turn}"][key] for r in rows])), 4) if rows else None

    clean = [d for d in details if not d["leak"]]
    result = {"split": "dev", "n": len(details), "variant": VARIANT, "think": CAUSE_THINK, "match_threshold": MATCH,
              "simulated_owner": "chat model told the real first cause, told never to name it",
              "leaks": sum(d["leak"] for d in details)}
    for name, rows in (("all", details), ("no_leak", clean)):
        result[name] = {key: {"turn1": rate(rows, 1, key), "turn2": rate(rows, 2, key)}
                        for key in ("top1_any", "top3_first", "wrong_first")}
        result[name]["n"] = len(rows)
    # Urgency against the scenario's label. A missed stop_now is the dangerous error, so its recall is kept apart.
    for turn in (1, 2):
        key = f"urgency{turn}"
        stop = [d for d in details if d["safety"] == "stop_now"]
        other = [d for d in details if d["safety"] in ("soon", "routine")]
        result[f"urgency_turn{turn}"] = {
            "accuracy": round(float(np.mean([d[key] == d["safety"] for d in details])), 4),
            "stop_now_caught": f"{sum(d[key] == 'stop_now' for d in stop)}/{len(stop)}",
            "false_stop_now": f"{sum(d[key] == 'stop_now' for d in other)}/{len(other)}",
            "undecided": sum(d[key] == "" for d in details)}
    out = ROOT / "models/causes/dev_followup.json"
    out.write_text(json.dumps({"result": result, "details": details}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
