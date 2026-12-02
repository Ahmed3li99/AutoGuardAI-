"""Measure cause ranking on the frozen diagnosis scenarios (data/eval/diagnosis_scenarios_v1.json).

    .venv/Scripts/python.exe experiments/eval_causes.py dev single
    .venv/Scripts/python.exe experiments/eval_causes.py test vote      # once, after choosing on dev

A ranked cause counts as a given expected/wrong cause when their BGE-M3 cosine similarity is at least MATCH.
Metrics: top1_any (cause 1 is one of the expected causes), top1_first (cause 1 is the expected first cause),
top3_first (the expected first cause is in the top 3), wrong_first (cause 1 is closer to a ruled-out cause
than to every expected cause). Dev writes per-scenario details; test writes aggregates only, once.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from ai.causes import rank_causes  # noqa: E402
from ai.complaint import (AveragedComplaintModel, ComplaintModel, EmbeddingComplaintModel,  # noqa: E402
                          translate_complaint, translation_version)
from ai.knowledge import PatternIndex  # noqa: E402
from ai.mechanic import build_user_message, owner_checks  # noqa: E402

SCEN = ROOT / "data/eval/diagnosis_scenarios_v1.json"
SPLIT = ROOT / "data/eval/diagnosis_split_v1.json"
FROZEN_PATH = ROOT / "data/eval/FROZEN.json"
OUT = ROOT / "models/causes"
MATCH = 0.68          # set on the dev pairs (2026-12-02): "slipping clutch" ~ "worn clutch friction disc" 0.698 is a match,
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


def main(split: str, variant: str) -> None:
    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    entry = frozen["diagnosis_scenarios_v1.json"]
    if hashlib.sha256(SCEN.read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit("scenarios changed after freezing; not evaluating")
    if split == "test" and any(e.get("split") == "test" for e in entry["evaluations"]):
        raise SystemExit("the test split was already used; a new frozen set is needed")
    all_scenarios = json.loads(SCEN.read_text(encoding="utf-8"))["scenarios"]
    ids = set(check_split(entry, SPLIT, [s["id"] for s in all_scenarios])[split])
    scenarios = [s for s in all_scenarios if s["id"] in ids]

    m3 = EmbeddingComplaintModel(ROOT / "models/complaint_system_m3", ROOT / "models/embeddings/bge-m3")
    models = AveragedComplaintModel(m3, ComplaintModel.load(ROOT / "models/complaint_system"))

    def vec(texts):
        return m3.encoder.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)

    def same(a, b):
        va, vb = vec([a, b])
        return float(va @ vb) >= MATCH

    # "<single|vote>_kb" adds the closest known fault patterns (ai.knowledge) to the evidence.
    rank_variant = variant.removesuffix("_kb")
    kb = PatternIndex.load(vec) if variant.endswith("_kb") else None
    if variant.endswith("_kb") and kb is None:
        raise SystemExit("patterns.json is not on this machine")
    rows, details = [], []
    for s in scenarios:
        en = translate_complaint(s["complaint_ar"])
        patterns = kb.closest(en, 3, text_ar=s["complaint_ar"]) if kb is not None else []
        message = build_user_message(s["complaint_ar"], en, models.top(en, 3), models.similar(en, 5),
                                     {"connected": False}, patterns, owner_checks())   # research use
        ranked = rank_causes(message, variant=rank_variant, same=same)["causes"]
        expected = s["expected_causes"]
        wrong = [w["cause"] if isinstance(w, dict) else str(w) for w in s["wrong_causes"]]
        if not ranked:
            rows.append({"top1_any": False, "top1_first": False, "top3_first": False, "wrong_first": False,
                         "empty": True})
            continue
        sim_exp = vec(ranked) @ vec(expected).T           # ranked x expected
        sim_wrong = vec(ranked[:1]) @ vec(wrong).T
        best_exp1 = float(sim_exp[0].max())
        rows.append({"top1_any": best_exp1 >= MATCH, "top1_first": float(sim_exp[0, 0]) >= MATCH,
                     "top3_first": bool((sim_exp[:, 0] >= MATCH).any()),
                     "wrong_first": float(sim_wrong.max()) >= MATCH and float(sim_wrong.max()) > best_exp1,
                     "empty": False})
        details.append({"id": s["id"], "system": s["system"], "ranked": ranked, "expected": expected,
                        "wrong": wrong, "sim_rank1_best_expected": round(best_exp1, 3)})
    n = len(rows)
    result = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "split": split, "variant": variant,
              "n": n, "match_threshold": MATCH, "translation_prompt": translation_version(),
              **{k: round(float(np.mean([r[k] for r in rows])), 4)
                 for k in ("top1_any", "top1_first", "top3_first", "wrong_first", "empty")}}
    OUT.mkdir(parents=True, exist_ok=True)
    if split == "dev":
        (OUT / f"dev_{variant}.json").write_text(json.dumps({"result": result, "details": details},
                                                            ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        entry["evaluations"].append(result)
        FROZEN_PATH.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT / "test_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "single")
