"""DEV only: how should the mechanic decide urgency? On dev the ranker's own urgency missed 7 of 7 stop_now
scenarios (models/causes/dev_followup.json). This compares, on the same 24 dev scenarios and the same evidence:

  rank_majority   the app today: majority of the ranker's 3 samples (ties to the more severe)
  rank_any        stop_now when any ranker sample says stop_now
  ask_majority    a separate urgency question (URGENCY_PROMPT), 3 samples, majority
  ask_any         the separate question, stop_now when any sample says it
  combined        the more severe of rank_majority and ask_majority

Every variant also gets the app's core stop-now floor (ai.safety.core_stop_now on the owner's words). The test
split is not read. A setting chosen here still needs a held-out check before it is called better.

    .venv/Scripts/python.exe experiments/dev_urgency.py        # prompt A (ai.causes.URGENCY_PROMPT) and the ranker
    .venv/Scripts/python.exe experiments/dev_urgency.py b      # prompt B below, the separate question only
    .venv/Scripts/python.exe experiments/dev_urgency.py c      # prompt A without its "choose the more urgent" line
Output: models/causes/dev_urgency.json (A) or models/causes/dev_urgency_<b|c>.json

Prompt B was written AFTER reading A's dev results (A said stop_now for noises, wear and a car that will not
start, and missed temperature rising only at speed). It states general triage knowledge, but because it was
written with dev in view, its dev score is not evidence: a held-out set decides. B caught 2 of 7.
Prompt C drops one general line from A. Rule fixed before C ran: the highest stop_now recall on dev wins, and a
tie goes to fewer false stop_now (a missed stop_now is the dangerous error).

Result (2026-12-02, majority of 3, the app's aggregation): A 5/7 caught, 6/17 false, accuracy 0.667; B 2/7, 1/17;
C 5/7, 6/17, accuracy 0.375. A and C tie under the rule, which named no further tie-break; A is kept because C
called 8 of 17 "soon" cases "routine" (it would tell the owner a needed repair can wait). With "any sample"
counting, C reaches 7/7 but with 7/17 false and the same routine errors, and A 6/7 with 8/17 false. The app uses
A with the majority (ai.causes.judge_urgency); experiments/eval_urgency_holdout.py measures it once on a new set.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from eval_causes import FROZEN_PATH, SCEN, SPLIT, check_split

from ai.causes import URGENCY, URGENCY_PROMPT, ask_urgency, rank_once, vote_urgency
from ai.complaint import AveragedComplaintModel, ComplaintModel, EmbeddingComplaintModel, translate_complaint
from ai.knowledge import PatternIndex
from ai.mechanic import CAUSE_THINK, build_user_message, owner_checks
from ai.safety import core_stop_now, most_severe

URGENCY_PROMPT_B = """You judge how urgent a car problem is, for an owner who is not a mechanic. Decide from what
the owner describes NOW, not from what the fault could turn into if it is left for weeks.
- "stop_now": a danger sign is happening now that can hurt someone or wreck the engine on the very next drive:
  brakes that pull hard, fade or do not hold; steering that is loose, wanders or suddenly goes heavy; engine
  temperature above normal, even if only in some conditions; a warning light with the engine cutting out or the
  lights fading; smoke, fire, a burning or fuel smell; a part getting extremely hot.
- "soon": the car can still be driven carefully to a mechanic within days: noises, vibrations, worn parts,
  uneven tire wear, leaks without a warning light, a car that will not start, poor running without a danger sign.
- "routine": comfort or convenience faults that can wait for the next normal service.
Reply with JSON only: {"risk": "one short sentence", "urgency": "stop_now|soon|routine"}"""
URGENCY_PROMPT_C = URGENCY_PROMPT.replace("When the evidence fits two levels, choose the more urgent one.\n", "")
assert URGENCY_PROMPT_C != URGENCY_PROMPT, "prompt A changed: C is no longer A minus one line"


def any_stop(votes: list[str]) -> str:
    return "stop_now" if "stop_now" in votes else vote_urgency(votes)


def metrics(rows: list[dict], key: str) -> dict:
    stop = [r for r in rows if r["safety"] == "stop_now"]
    other = [r for r in rows if r["safety"] in ("soon", "routine")]
    return {"accuracy": round(sum(r[key] == r["safety"] for r in rows) / len(rows), 4),
            "stop_now_caught": f"{sum(r[key] == 'stop_now' for r in stop)}/{len(stop)}",
            "false_stop_now": f"{sum(r[key] == 'stop_now' for r in other)}/{len(other)}",
            "routine_called_soon_or_worse": sum(r["safety"] == "routine" and r[key] != "routine" for r in rows)}


def main() -> None:
    variant = sys.argv[1] if len(sys.argv) > 1 else "a"
    prompt = {"b": URGENCY_PROMPT_B, "c": URGENCY_PROMPT_C}.get(variant, URGENCY_PROMPT)
    entry = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))["diagnosis_scenarios_v1.json"]
    if hashlib.sha256(SCEN.read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit("scenarios changed after freezing; not evaluating")
    scenarios = json.loads(SCEN.read_text(encoding="utf-8"))["scenarios"]
    dev = set(check_split(entry, SPLIT, [s["id"] for s in scenarios])["dev"])
    scenarios = [s for s in scenarios if s["id"] in dev]

    m3 = EmbeddingComplaintModel(ROOT / "models/complaint_system_m3", ROOT / "models/embeddings/bge-m3", device="cpu")
    models = AveragedComplaintModel(m3, ComplaintModel.load(ROOT / "models/complaint_system"))

    def vec(texts):
        return m3.encoder.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)

    kb = PatternIndex.load(vec)
    rows = []
    for s in scenarios:
        en = translate_complaint(s["complaint_ar"])
        msg = build_user_message(s["complaint_ar"], en, models.top(en, 3), models.similar(en, 5),
                                 {"connected": False}, kb.closest(en, 3, text_ar=s["complaint_ar"]), owner_checks())
        t0 = time.perf_counter()
        rank_votes = ([] if variant in ("b", "c") else       # A showed the ranker says "soon" every time (72 of 72)
                      [rank_once(msg, temperature=0.7, think=CAUSE_THINK).get("urgency", "") for _ in range(3)])
        t_rank = time.perf_counter() - t0
        t0 = time.perf_counter()
        asked = [ask_urgency(msg, temperature=0.7, prompt=prompt) for _ in range(3)]
        t_ask = time.perf_counter() - t0
        ask_votes = [a["urgency"] for a in asked]
        floor = "stop_now" if core_stop_now(s["complaint_ar"]) else ""
        row = {"id": s["id"], "system": s["system"], "safety": s["safety"], "rank_votes": rank_votes,
               "ask_votes": ask_votes, "ask_risks": [a["risk"] for a in asked], "core_floor": bool(floor),
               "seconds": {"rank3": round(t_rank, 1), "ask3": round(t_ask, 1)}}
        row["rank_majority"] = most_severe(vote_urgency(rank_votes), floor)
        row["rank_any"] = most_severe(any_stop(rank_votes), floor)
        row["ask_majority"] = most_severe(vote_urgency(ask_votes), floor)
        row["ask_any"] = most_severe(any_stop(ask_votes), floor)
        row["combined"] = most_severe(row["rank_majority"], row["ask_majority"])
        rows.append(row)
        print(f"{len(rows)}/{len(scenarios)} {s['id']} {s['safety']} rank={rank_votes} ask={ask_votes}", flush=True)

    variants = (("ask_majority", "ask_any") if variant in ("b", "c") else
                ("rank_majority", "rank_any", "ask_majority", "ask_any", "combined"))
    result = {"split": "dev", "n": len(rows), "levels": list(URGENCY), "prompt": variant,
              "urgency_prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12],
              "variants": {v: metrics(rows, v) for v in variants},
              "mean_seconds": {k: round(sum(r["seconds"][k] for r in rows) / len(rows), 1) for k in ("rank3", "ask3")}}
    out = ROOT / (f"models/causes/dev_urgency_{variant}.json" if variant in ("b", "c") else "models/causes/dev_urgency.json")
    out.write_text(json.dumps({"result": result, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
