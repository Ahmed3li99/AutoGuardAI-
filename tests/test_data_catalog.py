"""Data catalog (plan §3, rules R06, R07, R28): every source has a license, fingerprints and allowed uses."""
import copy
import hashlib
import json

import pytest

from evaluation.catalog import CATALOG_PATH, USES, load_catalog, validate


def _source(tmp_path, **overrides):
    raw = tmp_path / "raw.csv"
    raw.write_text("t,rpm\n0,800\n", encoding="utf-8")
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({"inventory": [{"file": str(raw), "bytes": raw.stat().st_size,
                                                "sha256": hashlib.sha256(raw.read_bytes()).hexdigest()}]}),
                     encoding="utf-8")
    source = {"id": "demo", "name": "Demo", "source_url": "https://example.org/demo", "version": "v1",
              "license": {"status": "clear", "stated": "CC BY 4.0", "evidence": "README"},
              "obtained": True, "fingerprints": str(audit), "coverage": {"vehicles": 70}, "splits": [],
              "allowed": {use: "no" for use in USES}, "exposed": False, "exposure": "never read", "notes": ""}
    source.update(overrides)
    return {"catalog_version": 1, "uses": {u: u for u in USES}, "sources": [source]}, raw


def test_the_project_catalog_passes_and_lists_the_bundling_question():
    report = validate(load_catalog(CATALOG_PATH), verify_files=False)
    assert report["ok"], report["problems"]
    # the bundled Toyota trips depend on a permission that is not yet on file
    assert any("toyota_carobd" in w and "bundle_sample" in w for w in report["warnings"])
    ids = {s["id"] for s in load_catalog(CATALOG_PATH)["sources"]}
    assert {"toyota_carobd", "ved", "dieselobd", "apmonitor_automotive", "kit_obd", "user_recordings"} <= ids


def test_no_project_source_may_serve_as_final_test_today():
    for source in load_catalog(CATALOG_PATH)["sources"]:
        assert source["allowed"]["final_test"] != "yes", source["id"]


def test_a_clean_source_passes_with_its_fingerprints(tmp_path):
    catalog, _ = _source(tmp_path)
    report = validate(catalog, verify_files=True, samples=None)
    assert report["ok"] and report["checked_files"] == 1


def test_changed_raw_file_is_a_problem(tmp_path):
    catalog, raw = _source(tmp_path)
    raw.write_text("t,rpm\n0,900\n", encoding="utf-8")
    report = validate(catalog, verify_files=True, samples=None)
    assert not report["ok"] and any("sha256" in p for p in report["problems"])


def test_missing_raw_file_is_only_a_warning(tmp_path):
    catalog, raw = _source(tmp_path)
    raw.unlink()
    report = validate(catalog, verify_files=True, samples=None)
    assert report["ok"] and any("not on this machine" in w for w in report["warnings"])


@pytest.mark.parametrize(("change", "message"), [
    (lambda s: s["allowed"].update(final_test="yes", train="yes"), "final_test"),        # same data trains and tests
    (lambda s: (s.update(exposed=True), s["allowed"].update(final_test="yes")), "exposed"),
    (lambda s: (s["license"].update(status="none"), s["allowed"].update(bundle_sample="yes")), "license"),
    (lambda s: s["license"].update(status="informal") or s["allowed"].update(final_test="yes"), "license"),
    (lambda s: s["license"].update(status="none") or s["allowed"].update(train="yes"), "license"),
    (lambda s: s["allowed"].pop("calibrate"), "calibrate"),
    (lambda s: s["allowed"].update(train="maybe"), "train"),
    (lambda s: s["allowed"].update(train="conditional:"), "train"),
    (lambda s: s.update(fingerprints=None), "fingerprints"),
    (lambda s: s.update(splits=["datasets/splits/missing.json"]), "missing.json"),
])
def test_rule_violations_are_problems(tmp_path, change, message):
    catalog, _ = _source(tmp_path)
    change(catalog["sources"][0])
    report = validate(catalog, verify_files=False, samples=None)
    assert not report["ok"] and any(message in p for p in report["problems"]), report["problems"]


def test_duplicate_ids_are_a_problem(tmp_path):
    catalog, _ = _source(tmp_path)
    catalog["sources"].append(copy.deepcopy(catalog["sources"][0]))
    report = validate(catalog, verify_files=False, samples=None)
    assert not report["ok"] and any("duplicate" in p for p in report["problems"])


def test_bundled_sample_needs_a_source_that_allows_bundling(tmp_path):
    catalog, _ = _source(tmp_path)
    sample = tmp_path / "demo_trip.csv"
    sample.write_text("t,rpm\n0,800\n", encoding="utf-8")
    samples = {"samples": [{"file": sample.name, "sha256": hashlib.sha256(sample.read_bytes()).hexdigest()}]}
    index = tmp_path / "SAMPLES.json"
    index.write_text(json.dumps(samples), encoding="utf-8")
    report = validate(catalog, verify_files=False, samples=index)
    assert not report["ok"] and any("demo_trip.csv" in p and "bundle_sample" in p for p in report["problems"])
    catalog["sources"][0]["allowed"]["bundle_sample"] = "yes"
    assert validate(catalog, verify_files=False, samples=index)["ok"]
    sample.write_text("t,rpm\n0,999\n", encoding="utf-8")
    report = validate(catalog, verify_files=False, samples=index)
    assert not report["ok"] and any("demo_trip.csv" in p and "sha256" in p for p in report["problems"])


def test_mechanics_se_33_separates_initial_complaint_codes_and_matches_attribution():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "datasets" / "mechanics_stackexchange_candidates_33.json").read_text(encoding="utf-8"))
    cands = payload["candidates"]
    assert len(cands) == 33

    def dtcs_as_of(case: dict, cutoff: str) -> set[str]:
        codes = set(case["pre_solution"]["initial_dtcs"])
        for entry in case["later_edits"]["later_dtcs"]:
            if entry["date"] <= cutoff:
                codes.add(entry["code"])
        return codes

    q_licenses = {"CC BY-SA 3.0": 0, "CC BY-SA 4.0": 0}
    a_licenses = {"CC BY-SA 3.0": 0, "CC BY-SA 4.0": 0}
    doc_text = (root / "docs" / "datasets" / "mechanics_stackexchange_33_AR.md").read_text(encoding="utf-8")
    attr_text = (root / "ATTRIBUTION.md").read_text(encoding="utf-8")

    for c in cands:
        pre = c["pre_solution"]
        assert pre["input_cutoff_at"] == pre["initial_date"]
        assert isinstance(pre["initial_dtcs"], list)
        assert isinstance(c["later_edits"]["later_dtcs"], list)
        for entry in c["later_edits"]["later_dtcs"]:
            assert entry["post_history_id"] and entry["date"] > pre["initial_date"]
            assert entry["code"] not in pre["initial_dtcs"]
        q_licenses[c["question_license"]] += 1
        a_licenses[c["accepted_answer"]["license"]] += 1
        assert f"https://mechanics.stackexchange.com/questions/{c['question_id']}" in doc_text

    assert q_licenses == {"CC BY-SA 3.0": 18, "CC BY-SA 4.0": 15}
    assert a_licenses == {"CC BY-SA 3.0": 17, "CC BY-SA 4.0": 16}
    assert "mechanics_stackexchange_33_AR.md" in attr_text
    assert "CC BY-SA 3.0" in attr_text and "CC BY-SA 4.0" in attr_text

    c41539 = next(c for c in cands if c["question_id"] == 41539)
    assert "P2647" in c41539["dtcs"]
    assert "P2647" not in dtcs_as_of(c41539, c41539["pre_solution"]["input_cutoff_at"])
    arrival = next(e["date"] for e in c41539["later_edits"]["later_dtcs"] if e["code"] == "P2647")
    assert "P2647" in dtcs_as_of(c41539, arrival)
