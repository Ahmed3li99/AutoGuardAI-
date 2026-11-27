"""Evaluation guard: split independence by car (R07, R28) and the protocol freeze lock (R27)."""
import json
import shutil

import pytest

from evaluation.independence import EXPOSED, audit_project_splits, overlaps
from evaluation.lock import ProtocolNotFrozen, freeze, require_frozen, sha256_file, verify_sealed_files

ROOT_PROTOCOL = "docs/evaluation/protocol-expected-range-v1.md"


def test_overlaps_names_every_shared_id():
    found = overlaps({"train": [1, 2, 3], "calibration": [4, 5], "test": [3, 5, 6]})
    assert found == {("calibration", "test"): {5}, ("train", "test"): {3}}
    assert overlaps({"train": [1], "test": [2]}) == {}


def test_project_splits_are_independent_and_exposure_is_reported():
    report = audit_project_splits()
    assert report["ok"], report["problems"]
    assert report["counts"]["multicar"] == {"train": 106, "calibration": 26, "test": 132}
    assert "ved_test" in report["exposed"] and report["exposed"]["ved_test"] == EXPOSED["ved_test"]


def test_audit_catches_a_car_in_two_partitions(tmp_path):
    splits = tmp_path / "splits"
    shutil.copytree("datasets/splits", splits)
    multicar = json.loads((splits / "multicar_split.json").read_text(encoding="utf-8"))
    multicar["cars"]["calibration"].append(multicar["cars"]["test"][0])
    (splits / "multicar_split.json").write_text(json.dumps(multicar), encoding="utf-8")
    report = audit_project_splits(splits)
    assert not report["ok"]
    assert any("calibration" in p and "test" in p for p in report["problems"])


def test_audit_catches_training_cars_outside_ved_dev(tmp_path):
    splits = tmp_path / "splits"
    shutil.copytree("datasets/splits", splits)
    ved = json.loads((splits / "ved_cars_split.json").read_text(encoding="utf-8"))
    multicar = json.loads((splits / "multicar_split.json").read_text(encoding="utf-8"))
    moved = multicar["cars"]["train"][0]
    ved["dev"].remove(moved)
    ved["test"].append(moved)
    (splits / "ved_cars_split.json").write_text(json.dumps(ved), encoding="utf-8")
    report = audit_project_splits(splits)
    assert not report["ok"] and any(str(moved) in p for p in report["problems"])


def _protocol(tmp_path):
    p = tmp_path / "protocol.md"
    p.write_text("# protocol\nthreshold 0.90\n", encoding="utf-8")
    return p, tmp_path / "protocol.lock.json"


def test_unfrozen_protocol_refuses_final_evaluation(tmp_path):
    protocol, lock = _protocol(tmp_path)
    with pytest.raises(ProtocolNotFrozen, match="not frozen"):
        require_frozen(protocol, lock)


def test_freeze_then_edit_is_refused(tmp_path):
    protocol, lock = _protocol(tmp_path)
    sealed = tmp_path / "test_car.csv"
    sealed.write_text("t,rpm\n0,800\n", encoding="utf-8")
    freeze(protocol, lock, frozen_by="owner", sealed_files=[sealed])
    record = require_frozen(protocol, lock)
    assert record["frozen_by"] == "owner" and record["protocol_sha256"]
    with pytest.raises(FileExistsError):
        freeze(protocol, lock, frozen_by="someone else", sealed_files=[sealed])
    protocol.write_text("# protocol\nthreshold 0.85\n", encoding="utf-8")   # moving the bar after freezing
    with pytest.raises(ProtocolNotFrozen, match="changed after"):
        require_frozen(protocol, lock)


def test_sealed_test_files_must_not_change(tmp_path):
    protocol, lock = _protocol(tmp_path)
    sealed = tmp_path / "test_car.csv"
    sealed.write_text("t,rpm\n0,800\n", encoding="utf-8")
    record = freeze(protocol, lock, frozen_by="owner", sealed_files=[sealed])
    assert verify_sealed_files(record) == []
    sealed.write_text("t,rpm\n0,900\n", encoding="utf-8")
    assert verify_sealed_files(record) == [str(sealed)]


def test_the_real_protocol_is_still_a_draft():
    from pathlib import Path
    protocol = Path(ROOT_PROTOCOL)
    assert protocol.exists()
    with pytest.raises(ProtocolNotFrozen):
        require_frozen(protocol, protocol.with_suffix(".lock.json"))


# REV-004 (tasks/reviews.md): the entry point itself must refuse unsealed, changed or missing test data.
def test_require_frozen_refuses_changed_missing_or_unsealed_test_files(tmp_path):
    protocol, lock = _protocol(tmp_path)
    sealed = tmp_path / "test_car.csv"
    sealed.write_text("t,rpm\n0,800\n", encoding="utf-8")
    freeze(protocol, lock, frozen_by="owner", sealed_files=[sealed])
    assert require_frozen(protocol, lock)["sealed_files"]            # matching files pass
    sealed.write_text("t,rpm\n0,900\n", encoding="utf-8")
    with pytest.raises(ProtocolNotFrozen, match="changed or missing"):
        require_frozen(protocol, lock)
    sealed.unlink()
    with pytest.raises(ProtocolNotFrozen, match="changed or missing"):
        require_frozen(protocol, lock)


def test_freeze_without_sealed_test_files_is_refused(tmp_path):
    protocol, lock = _protocol(tmp_path)
    with pytest.raises(ValueError, match="sealed"):
        freeze(protocol, lock, frozen_by="owner", sealed_files=[])
    assert not lock.exists()
    hand_written = {"protocol_sha256": sha256_file(protocol), "sealed_files": {}}
    lock.write_text(json.dumps(hand_written), encoding="utf-8")
    with pytest.raises(ProtocolNotFrozen, match="no sealed"):
        require_frozen(protocol, lock)


# REV-005 (tasks/reviews.md): the false-alarm comparison, applied to the protocol's worked examples (§6).
@pytest.mark.parametrize(("baseline", "candidate", "passes"), [
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": 0.2, "stationary": 0.3, "moving": 0.1}, True),
    ({"all": 0.2, "stationary": 0.2, "moving": 0.2}, {"all": 0.4, "stationary": 0.4, "moving": 0.4}, False),
    ({"all": 0.3, "stationary": 0.3, "moving": 0.3}, {"all": 0.3, "stationary": 0.3, "moving": 0.3}, False),
    ({"all": 0.4, "stationary": 0.6, "moving": 0.3}, {"all": 0.3, "stationary": 0.6, "moving": 0.2}, True),
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": 0.3, "stationary": 0.7, "moving": 0.1}, False),
])
def test_false_alarm_comparison_matches_the_protocol_examples(baseline, candidate, passes):
    from evaluation.criteria import false_alarm_comparison
    ok, reasons = false_alarm_comparison(baseline, candidate)
    assert ok is passes and (ok or reasons)


def test_false_alarm_comparison_needs_matching_contexts():
    from evaluation.criteria import false_alarm_comparison
    ok, reasons = false_alarm_comparison({"all": 0.4, "moving": 0.3}, {"all": 0.2})
    assert not ok and "moving" in reasons[0]


# REV-006 (tasks/reviews.md): one denominator for every candidate; missing inputs count as abstention.
def _trip(n=130):
    import numpy as np
    import pandas as pd
    return pd.DataFrame({"t_s": np.arange(n, dtype=float), "rpm": 900.0, "speed_kmh": 40.0})


def test_eligible_seconds_ignore_candidate_inputs_and_exclude_the_warmup():
    from evaluation.criteria import eligible_seconds
    trip = _trip()
    trip.loc[50:54, "rpm"] = None             # invalid reading: not eligible for anyone
    trip.loc[60:62, "rpm"] = 0.0              # engine off: not eligible
    eligible = eligible_seconds(trip)
    assert int(eligible.sum()) == 130 - 30 - 5 - 3
    assert not eligible.iloc[:30].any()        # fixed warm-up, the same for every candidate


def test_candidate_answering_80_of_100_eligible_seconds_abstains_20_percent():
    import pandas as pd
    from evaluation.criteria import abstention_rate, eligible_seconds
    trip = _trip()                             # 100 eligible seconds after the 30 s warm-up
    eligible = eligible_seconds(trip)
    assert int(eligible.sum()) == 100
    first = pd.Series(eligible.to_numpy(), index=trip.index)
    second = first.copy()
    second[second[second].index[:20]] = False  # inputs missing in 20 eligible seconds
    assert abstention_rate(eligible, first) == 0.0
    assert abstention_rate(eligible, second) == pytest.approx(0.20)
    warmup_answers = second | (trip["t_s"] < 30)   # answering during the warm-up does not help
    assert abstention_rate(eligible, warmup_answers) == pytest.approx(0.20)


def test_no_eligible_seconds_is_insufficient_evidence():
    from evaluation.criteria import abstention_rate, eligible_seconds
    trip = _trip(20)                           # shorter than the warm-up
    with pytest.raises(ValueError, match="insufficient evidence"):
        abstention_rate(eligible_seconds(trip), eligible_seconds(trip))


# REV-005 (reopened): passing needs the pooled rate AND both contexts, each a valid comparable rate.
@pytest.mark.parametrize(("baseline", "candidate"), [
    ({"all": 0.4}, {"all": 0.2}),                                                      # no context evidence
    ({"all": 0.4, "stationary": 0.5}, {"all": 0.2, "stationary": 0.3}),                # one context missing
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": 0.2, "stationary": float("nan"), "moving": 0.1}),
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": 0.2, "stationary": None, "moving": 0.1}),
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": 0.2, "stationary": -0.1, "moving": 0.1}),
    ({"all": float("inf"), "stationary": 0.5, "moving": 0.3}, {"all": 0.2, "stationary": 0.3, "moving": 0.1}),
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": "0.2", "stationary": 0.3, "moving": 0.1}),
    ({"all": 0.4, "stationary": 0.5, "moving": 0.3}, {"all": True, "stationary": 0.3, "moving": 0.1}),
])
def test_false_alarm_comparison_withholds_a_pass_without_full_valid_evidence(baseline, candidate):
    from evaluation.criteria import false_alarm_comparison
    ok, reasons = false_alarm_comparison(baseline, candidate)
    assert not ok and reasons


# REV-006 (reopened): the denominator is the eligible mask; answers are aligned to it, missing = not answered.
def test_abstention_aligns_answers_and_treats_missing_as_unanswered():
    import pandas as pd
    from evaluation.criteria import abstention_rate, eligible_seconds
    trip = _trip()
    eligible = eligible_seconds(trip)
    idx = eligible[eligible].index
    assert abstention_rate(eligible, pd.Series(True, index=idx[:80])) == pytest.approx(0.20)   # 80 indexes only
    na = pd.Series(True, index=idx, dtype=object)
    na[idx[80:]] = pd.NA
    assert abstention_rate(eligible, na) == pytest.approx(0.20)                                # 20 pd.NA
    nullable = pd.Series(True, index=idx, dtype="boolean")
    nullable[idx[80:]] = pd.NA
    assert abstention_rate(eligible, nullable) == pytest.approx(0.20)
    floats = pd.Series(1.0, index=idx)
    floats[idx[80:]] = float("nan")
    assert abstention_rate(eligible, floats) == pytest.approx(0.20)                            # NaN = no answer
    extra = pd.Series(True, index=trip.index)                                                  # outside answers ignored
    assert abstention_rate(eligible, extra) == 0.0


def test_abstention_refuses_answers_it_cannot_align():
    import numpy as np
    from evaluation.criteria import abstention_rate, eligible_seconds
    eligible = eligible_seconds(_trip())
    with pytest.raises(ValueError, match="align"):
        abstention_rate(eligible, np.ones(5, dtype=bool))       # wrong length, no index
