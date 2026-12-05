"""REV-055: the cause-ranking split is refused when unfrozen, changed, duplicated, overlapping or incomplete."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
from eval_causes import check_split, select_scenarios  # noqa: E402

IDS = ["a", "b", "c", "d"]


def _write(tmp_path, split):
    path = tmp_path / "split.json"
    path.write_text(json.dumps(split), encoding="utf-8")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_frozen_disjoint_complete_split_passes(tmp_path):
    path, digest = _write(tmp_path, {"dev": ["a", "b"], "test": ["c", "d"]})
    assert check_split({"split_sha256": digest}, path, IDS)["test"] == ["c", "d"]


@pytest.mark.parametrize("split, reason", [
    ({"dev": ["a", "a"], "test": ["c", "d"]}, "duplicate"),
    ({"dev": ["a", "c"], "test": ["c", "d"]}, "overlap"),
    ({"dev": ["a"], "test": ["c", "d"]}, "cover"),
])
def test_bad_splits_are_refused_even_when_their_hash_is_recorded(tmp_path, split, reason):
    path, digest = _write(tmp_path, split)
    with pytest.raises(SystemExit, match=reason):
        check_split({"split_sha256": digest}, path, IDS)


def test_swapped_or_unfrozen_split_is_refused_before_any_model(tmp_path):
    path, digest = _write(tmp_path, {"dev": ["a", "b"], "test": ["c", "d"]})
    path.write_text(json.dumps({"dev": ["c", "d"], "test": ["a", "b"]}), encoding="utf-8")   # dev <-> test
    with pytest.raises(SystemExit, match="changed"):
        check_split({"split_sha256": digest}, path, IDS)
    with pytest.raises(SystemExit, match="not frozen"):
        check_split({}, path, IDS)


def test_owner_isolated_scenarios_are_left_out_of_every_split():
    """REV-054: cases the owner isolated never count, in dev or test."""
    rows = [{"id": i} for i in IDS]
    entry = {"excluded_ids": ["b", "c"]}
    assert [s["id"] for s in select_scenarios(entry, rows, {"a", "b"})] == ["a"]
    assert [s["id"] for s in select_scenarios(entry, rows, {"c", "d"})] == ["d"]
    assert [s["id"] for s in select_scenarios({}, rows, {"c", "d"})] == ["c", "d"]
    fix = {"needs_correction_ids": ["d"]}
    assert [s["id"] for s in select_scenarios(fix, rows, {"c", "d"})] == ["c"]


def test_the_frozen_registry_isolates_the_owners_15_cases():
    root = Path(__file__).resolve().parents[1]
    entry = json.loads((root / "data/eval/FROZEN.json").read_text(encoding="utf-8"))["diagnosis_scenarios_v1.json"]
    assert len(set(entry["excluded_ids"])) == 20 and entry["exclusion_note"].startswith("REV-054")
    review = json.loads((root / entry["owner_review_file"]).read_text(encoding="utf-8"))
    by_code = {}
    for case in review["cases"]:
        by_code.setdefault(case["code"], set()).add(case["id"])
    assert by_code["confirmed"] == set(entry["owner_confirmed_ids"]) and len(by_code["confirmed"]) == 18
    assert by_code["isolate"] <= set(entry["excluded_ids"])
    assert set(entry["needs_correction_ids"]) == by_code["order_wrong"] | by_code["urgency_wrong"] | by_code["other_error"]
    assert not set(entry["needs_correction_ids"]) & set(entry["excluded_ids"])
