"""REV-054: version 2 of the diagnosis scenarios carries exactly the owner's two reviews, nothing more."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
from diagnosis_v2_corrections import CONFIRM, CORRECTIONS, REVIEW, SPLITS, V1, V1_SPLIT, V2, V2_SPLIT, build, v2_split

ROOT = Path(__file__).resolve().parents[1]


def _codes(path):
    return {c["id"]: c["code"] for c in json.loads(path.read_text(encoding="utf-8"))["cases"]}


def test_v2_holds_the_confirmed_cases_unchanged_and_the_corrected_ones_as_corrected():
    v1 = {s["id"]: s for s in json.loads(V1.read_text(encoding="utf-8"))["scenarios"]}
    v2 = {s["id"]: s for s in build()["scenarios"]}
    codes = _codes(REVIEW)
    kept = {i for i, c in codes.items() if c != "isolate"}
    assert {s.get("split_from", i) for i, s in v2.items()} == kept and len(v2) == 41
    for i, s in v2.items():
        if codes.get(i) == "confirmed":
            assert {k: v for k, v in s.items() if k not in ("review", "unordered")} == v1[i]
        elif i in CORRECTIONS:
            exp, ar, drop, urg, _ = CORRECTIONS[i]
            assert s["expected_causes"] == exp and len(ar) == len(exp)
            assert not {w["cause"] for w in s["wrong_causes"]} & set(drop) and s["wrong_causes"]
            assert s["safety"] == (urg or v1[i]["safety"]) and s["complaint_ar"] == v1[i]["complaint_ar"]


def test_the_second_review_edits_are_applied():
    v2 = {s["id"]: s for s in build()["scenarios"]}
    assert set(_codes(CONFIRM)) == set(CORRECTIONS) | set(SPLITS)
    assert v2["diag_scen_009"]["safety"] == "stop_now" and len(v2["diag_scen_009"]["expected_causes"]) == 3
    assert v2["diag_scen_023"]["safety"] == "stop_now" and len(v2["diag_scen_023"]["expected_causes"]) == 1
    assert len(v2["diag_scen_036"]["expected_causes"]) == 2
    assert v2["diag_scen_050"].get("unordered") is True
    assert "diag_scen_060" not in v2


def test_060_is_split_into_its_two_complaints_in_the_original_words():
    v1 = {s["id"]: s for s in json.loads(V1.read_text(encoding="utf-8"))["scenarios"]}
    v2 = {s["id"]: s for s in build()["scenarios"]}
    a, b = v2["diag_scen_060a"], v2["diag_scen_060b"]
    original = v1["diag_scen_060"]["complaint_ar"]
    assert a["complaint_ar"].rstrip(".") in original and "استبن" not in a["complaint_ar"]
    assert "استبن من غير حساس فضلت تومض دقيقة وتثبت" in b["complaint_ar"] and "الصبح" not in b["complaint_ar"]
    assert a["safety"] == b["safety"] == "soon"
    split = json.loads(V1_SPLIT.read_text(encoding="utf-8"))
    home = "dev" if "diag_scen_060" in split["dev"] else "test"
    assert {"diag_scen_060a", "diag_scen_060b"} <= set(v2_split(build())[home])


def test_the_written_files_match_the_build_and_the_frozen_record():
    assert json.loads(V2.read_text(encoding="utf-8")) == build()
    assert json.loads(V2_SPLIT.read_text(encoding="utf-8")) == v2_split(build())
    entry = json.loads((ROOT / "data/eval/FROZEN.json").read_text(encoding="utf-8"))["diagnosis_scenarios_v2.json"]
    assert entry["sha256"] == hashlib.sha256(V2.read_bytes()).hexdigest()
    assert entry["split_sha256"] == hashlib.sha256(V2_SPLIT.read_bytes()).hexdigest()
    assert entry["status"].startswith("frozen") and "not a blind test" in entry["status"]


def test_any_order_scoring_counts_a_later_expected_cause_as_first():
    from eval_causes import MATCH, score_row
    hit, miss = MATCH + 0.05, MATCH - 0.2
    sim_exp = np.array([[miss, hit], [miss, miss], [miss, miss]])       # rank 1 matches expected cause 2
    sim_wrong = np.array([[miss]])
    ordered, unordered = score_row(sim_exp, sim_wrong), score_row(sim_exp, sim_wrong, unordered=True)
    assert ordered["top1_any"] and not ordered["top1_first"] and not ordered["top3_first"]
    assert unordered["top1_first"] and unordered["top3_first"]


def test_a_draft_set_is_refused_before_any_model_loads(monkeypatch, tmp_path):
    import eval_causes
    frozen = json.loads((ROOT / "data/eval/FROZEN.json").read_text(encoding="utf-8"))
    frozen["diagnosis_scenarios_v2.json"]["status"] = "draft: not confirmed"
    path = tmp_path / "FROZEN.json"
    path.write_text(json.dumps(frozen), encoding="utf-8")
    monkeypatch.setattr(eval_causes, "FROZEN_PATH", path)

    def no_model(*_a, **_k):
        raise AssertionError("a model was loaded for a draft set")

    monkeypatch.setattr(eval_causes, "EmbeddingComplaintModel", no_model)
    with pytest.raises(SystemExit, match="draft"):
        eval_causes.main("dev", "single", "v2")


def test_the_app_setup_is_read_from_the_app_and_the_research_runs_are_not_it():
    """REV-054: the 71 % v2 run used the pattern table, owner checks and thinking; the app uses none of them."""
    from eval_causes import app_setup, research_setup

    from ai.mechanic import CAUSE_THINK, CAUSE_VARIANT
    app = app_setup()
    assert app["cause_variant"] == CAUSE_VARIANT and app["think"] == CAUSE_THINK
    assert research_setup("vote_kb") != app
    assert research_setup("vote_kb")["patterns"] and research_setup("vote_kb")["think"]


def test_ask_mechanic_ranks_with_the_shared_app_ranker(monkeypatch):
    """The measurement's "app" setting calls app_ranker; the app must rank through the same function."""
    import ai.causes
    import ai.mechanic as mech

    calls = []

    def fake_app_ranker(models):
        def rank(message):
            calls.append(message)
            return {"facts": [], "causes": ["worn ball joint"], "question": "", "urgency": ""}
        return rank

    def offline(*_a, **_k):
        raise OSError("offline in tests")

    class Models:
        def top(self, *_a):
            return []

        def similar(self, *_a):
            return []

    monkeypatch.setattr(mech, "app_ranker", fake_app_ranker)
    monkeypatch.setattr(mech, "translate_complaint", offline)
    monkeypatch.setattr(ai.causes, "judge_urgency", lambda _m: "")
    mech.ask_mechanic("صوت طقطقة من قدام", Models(), answer_chat=offline)
    assert len(calls) == 1
