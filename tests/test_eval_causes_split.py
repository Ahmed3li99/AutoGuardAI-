"""REV-055: the cause-ranking split is refused when unfrozen, changed, duplicated, overlapping or incomplete."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
from eval_causes import check_split  # noqa: E402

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
