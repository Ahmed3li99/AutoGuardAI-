"""Measure cause ranking on the frozen diagnosis scenarios (data/eval/diagnosis_scenarios_v1.json).

    .venv/Scripts/python.exe experiments/eval_causes.py dev single
    .venv/Scripts/python.exe experiments/eval_causes.py test vote      # once, after choosing on dev
    .venv/Scripts/python.exe experiments/eval_causes.py dev vote v2    # the owner-reviewed set (REV-054)
    .venv/Scripts/python.exe experiments/eval_causes.py dev app v2     # the app's own path and settings
    .venv/Scripts/python.exe experiments/eval_causes.py dev app_patterns_v3 v2   # the same with patterns_v3 loaded
    .venv/Scripts/python.exe experiments/eval_causes.py dev app_patterns_v1 v2   # the same with patterns.json (v1)
Every result records the setup it ran and whether that equals the app's (same_as_app); only then is it the app's.

A ranked cause counts as a given expected/wrong cause when their BGE-M3 cosine similarity is at least MATCH.
Metrics: top1_any (cause 1 is one of the expected causes), top1_first (cause 1 is the expected first cause),
top3_first (the expected first cause is in the top 3), wrong_first (cause 1 is closer to a ruled-out cause
than to every expected cause). Dev writes per-scenario details; test writes aggregates only, once.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from ai.causes import rank_causes
from ai.complaint import (
    AveragedComplaintModel,
    ComplaintModel,
    EmbeddingComplaintModel,
    translate_complaint,
    translation_version,
)
from ai.knowledge import PATTERNS, PATTERNS_V2, PatternIndex
from ai.mechanic import build_user_message, owner_checks

SCEN = ROOT / "data/eval/diagnosis_scenarios_v1.json"
SPLIT = ROOT / "data/eval/diagnosis_split_v1.json"
# v2 (REV-054): the owner-reviewed version; a reviewed benchmark, not a blind test
DATASETS = {"v1": (SCEN, SPLIT, "diagnosis_scenarios_v1.json", ""),
            "v2": (ROOT / "data/eval/diagnosis_scenarios_v2.json", ROOT / "data/eval/diagnosis_split_v2.json",
                   "diagnosis_scenarios_v2.json", "v2_")}
FROZEN_PATH = ROOT / "data/eval/FROZEN.json"
OUT = ROOT / "models/causes"
from ai.causes import SAME_CAUSE

MATCH = SAME_CAUSE    # 0.68, set on the dev pairs (2026-12-02): "slipping clutch" ~ "worn clutch friction disc" 0.698 is a match,
                      # "weak battery" vs "failed starter solenoid" 0.646 is not. Fixed before any test run.


def check_split(entry: dict, split_path: Path, scenario_ids: list[str]) -> dict:
    """REV-055: the split is frozen like the scenarios. Its SHA-256 must match the frozen record, ids must be
    unique, dev and test disjoint, and together they must cover every scenario. Checked before any model loads."""
    recorded = entry.get("split_sha256")
    digest = hashlib.sha256(split_path.read_bytes()).hexdigest()
    if not recorded or digest != recorded:
        raise SystemExit(f"split file not frozen or changed ({digest}); not evaluating")
    split = json.loads(split_path.read_text(encoding="utf-8"))
    dev, test = split.get("dev", []), split.get("test", [])
    if len(set(dev)) != len(dev) or len(set(test)) != len(test):
        raise SystemExit("split has duplicate ids")
    if set(dev) & set(test):
        raise SystemExit("dev and test overlap")
    if set(dev) | set(test) != set(scenario_ids):
        raise SystemExit("split does not cover exactly the frozen scenarios")
    return split


def select_scenarios(entry: dict, all_scenarios: list[dict], ids: set[str]) -> list[dict]:
    """Scenarios in the split, minus the ids the owner isolated or whose reference he marked wrong (REV-054)."""
    excluded = set(entry.get("excluded_ids") or []) | set(entry.get("needs_correction_ids") or [])
    return [s for s in all_scenarios if s["id"] in ids and s["id"] not in excluded]


def app_setup() -> dict:
    """What the app runs today, read from its own settings and the approval registry (REV-054: a number is the
    app's only when the measured setup equals this)."""
    from ai.knowledge import WARNING_LIGHTS, approved_pattern_table, knowledge_approved
    from ai.mechanic import CAUSE_THINK, CAUSE_VARIANT, OWNER_CHECKS
    from ai.safety import RED_FLAG_FILES
    table = approved_pattern_table()
    return {"cause_variant": CAUSE_VARIANT, "think": CAUSE_THINK, "patterns": table.name if table else None,
            "owner_checks": knowledge_approved(OWNER_CHECKS), "lights": knowledge_approved(WARNING_LIGHTS),
            "red_flags": any(knowledge_approved(f) for f in RED_FLAG_FILES)}


def research_setup(variant: str) -> dict:
    """The setup a research variant "<single|vote>[_kb|_kb2|_kb12][_fast]" runs: tables on, owner checks always."""
    base = variant.removesuffix("_fast")
    suffix = next((s for s in ("_kb12", "_kb2", "_kb") if base.endswith(s)), "")
    return {"cause_variant": base.removesuffix(suffix) if suffix else base, "think": not variant.endswith("_fast"),
            "patterns": {"": None, "_kb": "patterns.json", "_kb2": "patterns_v2.json",
                         "_kb12": "patterns.json+patterns_v2.json"}[suffix],
            "owner_checks": True, "lights": False, "red_flags": False}


def score_row(sim_exp, sim_wrong, unordered: bool = False) -> dict:
    """One scenario's marks from ranked x expected and rank-1 x ruled-out similarities.

    For a scenario whose causes count in any order (the owner's note on v2 case 050), "the first expected cause"
    is any expected cause."""
    best_exp1 = float(sim_exp[0].max())
    first = sim_exp if unordered else sim_exp[:, :1]
    return {"top1_any": best_exp1 >= MATCH, "top1_first": bool((first[0] >= MATCH).any()),
            "top3_first": bool((first >= MATCH).any()),
            "wrong_first": float(sim_wrong.max()) >= MATCH and float(sim_wrong.max()) > best_exp1,
            "empty": False}


def main(split: str, variant: str, dataset: str = "v1") -> None:
    scen_path, split_path, key, prefix = DATASETS[dataset]
    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    entry = frozen[key]
    if str(entry.get("status", "")).startswith("draft"):
        raise SystemExit(f"{key} is still a draft, not frozen; not evaluating")
    if hashlib.sha256(scen_path.read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit("scenarios changed after freezing; not evaluating")
    if split == "test" and any(e.get("split") == "test" for e in entry["evaluations"]):
        raise SystemExit("the test split was already used; a new frozen set is needed")
    all_scenarios = json.loads(scen_path.read_text(encoding="utf-8"))["scenarios"]
    ids = set(check_split(entry, split_path, [s["id"] for s in all_scenarios])[split])
    scenarios = select_scenarios(entry, all_scenarios, ids)

    m3 = EmbeddingComplaintModel(ROOT / "models/complaint_system_m3", ROOT / "models/embeddings/bge-m3",
                                 device="cpu")   # GPU left to the chat model (HTTP 500 when both shared it)
    models = AveragedComplaintModel(m3, ComplaintModel.load(ROOT / "models/complaint_system"))

    def vec(texts):
        return m3.encoder.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)

    def same(a, b):
        va, vb = vec([a, b])
        return float(va @ vb) >= MATCH

    # "<single|vote>[_kb][_fast]": _kb adds the closest known fault patterns (ai.knowledge) to the evidence;
    # _fast turns qwen3 thinking off. Seconds per scenario are recorded, since the owner waits for the answer.
    think = not variant.endswith("_fast")
    base = variant.removesuffix("_fast")
    # _kb: patterns.json (264), _kb2: patterns_v2.json (400), _kb12: both
    tables = {"_kb": [PATTERNS], "_kb2": [PATTERNS_V2], "_kb12": [PATTERNS, PATTERNS_V2]}
    suffix = next((s for s in ("_kb12", "_kb2", "_kb") if base.endswith(s)), "")
    rank_variant = base.removesuffix(suffix) if suffix else base
    kb = PatternIndex.load_many(vec, tables[suffix]) if suffix else None
    if suffix and kb is None:
        raise SystemExit("the pattern table is not on this machine")
    setup = research_setup(variant)

    def rank_one(s: dict) -> list[str]:
        en = translate_complaint(s["complaint_ar"])
        patterns = kb.closest(en, 3, text_ar=s["complaint_ar"]) if kb is not None else []
        message = build_user_message(s["complaint_ar"], en, models.top(en, 3), models.similar(en, 5),
                                     {"connected": False}, patterns, owner_checks())   # research use
        return rank_causes(message, variant=rank_variant, same=same, think=think)["causes"]

    if variant in ("app", "app_patterns_v1", "app_patterns_v3"):
        # The app's own path: its model loader (only approved tables), ask_mechanic, and its ranker. The urgency
        # judge and the reply writer are skipped; neither changes the ranked causes.
        from ai.mechanic import app_ranker, ask_mechanic
        from app.pages.mechanic_page import load_models
        app_models = load_models()
        setup = app_setup()
        if variant != "app":                 # the app as it would run once that table is approved (dev evidence)
            from ai.knowledge import PATTERNS_V3
            table = PATTERNS_V3 if variant.endswith("v3") else PATTERNS
            enc = app_models.embedding.encoder            # the app's own encoder, as load_models uses
            app_models.patterns = PatternIndex.load(
                lambda t: enc.encode(list(t), normalize_embeddings=True, convert_to_numpy=True), table)
            setup = {**setup, "patterns": table.name}
        inner = app_ranker(app_models)

        def no_writer(_messages):
            raise OSError("measurement: the reply is not written")

        def rank_one(s: dict) -> list[str]:  # the app's path replaces the research one
            got: list[str] = []

            def ranker(message):
                ranked = inner(message)
                got.extend(ranked["causes"])
                return ranked
            ask_mechanic(s["complaint_ar"], app_models, ranker=ranker, urgency_judge=lambda _m: "",
                         answer_chat=no_writer)
            return got

    rows, details, seconds = [], [], []
    for s in scenarios:
        started = time.perf_counter()
        ranked = rank_one(s)
        seconds.append(time.perf_counter() - started)
        print(f"{len(seconds)}/{len(scenarios)} {s['id']} {seconds[-1]:.0f}s", flush=True)
        expected = s["expected_causes"]
        wrong = [w["cause"] if isinstance(w, dict) else str(w) for w in s["wrong_causes"]]
        if not ranked:
            rows.append({"top1_any": False, "top1_first": False, "top3_first": False, "wrong_first": False,
                         "empty": True})
            continue
        sim_exp = vec(ranked) @ vec(expected).T           # ranked x expected
        sim_wrong = vec(ranked[:1]) @ vec(wrong).T
        best_exp1 = float(sim_exp[0].max())
        rows.append(score_row(sim_exp, sim_wrong, bool(s.get("unordered"))))
        details.append({"id": s["id"], "system": s["system"], "ranked": ranked, "expected": expected,
                        "wrong": wrong, "sim_rank1_best_expected": round(best_exp1, 3)})
    n = len(rows)
    result = {"date": datetime.now(UTC).isoformat(timespec="seconds"), "dataset": dataset, "split": split,
              "variant": variant, "setup": setup, "same_as_app": setup == app_setup(),
              "n": n, "match_threshold": MATCH, "translation_prompt": translation_version(),
              "seconds_per_scenario": {"mean": round(float(np.mean(seconds)), 1), "max": round(float(np.max(seconds)), 1)}
              if seconds else None,
              **{k: round(float(np.mean([r[k] for r in rows])), 4)
                 for k in ("top1_any", "top1_first", "top3_first", "wrong_first", "empty")}}
    OUT.mkdir(parents=True, exist_ok=True)
    if split == "dev":
        (OUT / f"{prefix}dev_{variant}.json").write_text(json.dumps({"result": result, "details": details},
                                                            ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        entry["evaluations"].append(result)
        FROZEN_PATH.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT / f"{prefix}test_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "single", sys.argv[3] if len(sys.argv) > 3 else "v1")
