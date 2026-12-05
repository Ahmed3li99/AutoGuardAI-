"""DEV only: a vote threshold for stop_now. The separate urgency question (prompt A, ai.causes.URGENCY_PROMPT) is
asked 5 times per dev scenario, on the evidence message the app itself builds (ai.mechanic.ask_mechanic with the app's
models, research tables off); stop_now is said when at least k of the 5 answers say it, otherwise the majority of the
others (a tie goes to the more severe). The core stop-now floor applies to every k, as in the app.

Why: on the held-out set v1 the app's majority of 3 caught 8 of 15 stop_now with 1 false alarm in 25: too cautious.
Rule fixed BEFORE this ran (2026-12-03): pick k in 1..5 with the lowest cost on the 24 dev scenarios,
cost = 3 x missed stop_now + 1 x false stop_now (a missed emergency is worse than an unneeded stop); a tie goes to the
smaller k. A new held-out set (v2, Gemini MSG-031) measures the chosen k once.

    .venv/Scripts/python.exe experiments/dev_urgency_votes.py
Output: models/causes/dev_urgency_votes.json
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

from ai.causes import URGENCY_PROMPT, ask_urgency, vote_urgency
from ai.mechanic import ask_mechanic
from ai.safety import core_stop_now, most_severe

SAMPLES, COST_MISSED, COST_FALSE = 5, 3, 1


def decide(votes: list[str], k: int) -> str:
    """stop_now when at least k answers say it; otherwise the majority of the other answers."""
    if sum(v == "stop_now" for v in votes) >= k:
        return "stop_now"
    return vote_urgency([v for v in votes if v != "stop_now"])


def score(rows: list[dict], k: int) -> dict:
    decided = [most_severe(decide(r["votes"], k), "stop_now" if r["floor"] else "") for r in rows]
    stop = [d for d, r in zip(decided, rows) if r["safety"] == "stop_now"]
    other = [d for d, r in zip(decided, rows) if r["safety"] != "stop_now"]
    missed, false = sum(d != "stop_now" for d in stop), sum(d == "stop_now" for d in other)
    return {"k": k, "stop_now_caught": f"{len(stop) - missed}/{len(stop)}", "false_stop_now": f"{false}/{len(other)}",
            "accuracy": round(sum(d == r["safety"] for d, r in zip(decided, rows)) / len(rows), 4),
            "cost": COST_MISSED * missed + COST_FALSE * false}


def main() -> None:
    entry = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))["diagnosis_scenarios_v1.json"]
    if hashlib.sha256(SCEN.read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit("scenarios changed after freezing; not evaluating")
    scenarios = json.loads(SCEN.read_text(encoding="utf-8"))["scenarios"]
    dev = set(check_split(entry, SPLIT, [s["id"] for s in scenarios])["dev"])
    scenarios = [s for s in scenarios if s["id"] in dev]
    from app.pages.mechanic_page import load_models
    models = load_models()
    rows = []
    for s in scenarios:
        seen: dict = {}

        def judge(message: str, seen=seen) -> str:
            seen["votes"] = [ask_urgency(message, temperature=0.7)["urgency"] for _ in range(SAMPLES)]
            return ""
        t0 = time.perf_counter()
        ask_mechanic(s["complaint_ar"], models, urgency_judge=judge, answer_chat=lambda m: "",
                     ranker=lambda m: {"facts": [], "causes": [], "question": "", "urgency": ""})
        rows.append({"id": s["id"], "system": s["system"], "safety": s["safety"], "votes": seen.get("votes", []),
                     "floor": bool(core_stop_now(s["complaint_ar"])), "seconds": round(time.perf_counter() - t0, 1)})
        print(f"{len(rows)}/{len(scenarios)} {s['id']} {s['safety']} {rows[-1]['votes']}", flush=True)
    table = [score(rows, k) for k in range(1, SAMPLES + 1)]
    best = min(table, key=lambda t: (t["cost"], t["k"]))              # the rule fixed above: lowest cost, smaller k
    result = {"split": "dev", "n": len(rows), "samples": SAMPLES, "cost": f"{COST_MISSED} x missed + {COST_FALSE} x false",
              "urgency_prompt_sha256": hashlib.sha256(URGENCY_PROMPT.encode("utf-8")).hexdigest()[:12],
              "by_k": table, "chosen_k": best["k"],
              "mean_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1)}
    out = ROOT / "models/causes/dev_urgency_votes.json"
    out.write_text(json.dumps({"result": result, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
