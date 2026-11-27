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
