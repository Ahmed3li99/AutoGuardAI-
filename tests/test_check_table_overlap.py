"""REV-065: the knowledge-table overlap check reads nested text (a pattern's causes are a list of dicts) and says
which fields it checked. Synthetic tables only; no real table, scenario or encoder is read here."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))

from check_table_overlap import APP_FIELDS, check, table_texts

COMPLAINTS = ["العربية بتسخن في الزحمة والمروحة مش بتلف", "الفرامل بتصفر لما أدوس"]


def fake_encode(texts):
    """Word-presence vectors: a text sharing the complaint's words lands next to it."""
    vocab = ["بتسخن", "الزحمة", "المروحة", "الفرامل", "بتصفر", "overheat", "pads"]
    out = np.array([[float(w in t) for w in vocab] for t in texts]) + 1e-9
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def _pattern(**extra):
    base = {"id": "p1", "system": "cooling", "pattern_en": "Engine runs hot in traffic",
            "pattern_ar": "الموتور بيسخن في الزحمة",
            "causes": [{"cause": "cooling fan relay", "why": "no airflow when stopped"}],
            "ruled_out": [{"cause": "thermostat", "reason": "would overheat on the highway too"}],
            "first_check": "Does the fan run with A/C on?", "source_url": "https://example.org/x",
            "vehicle_scope": "General passenger vehicles", "equipment_scope": "Standard cooling components"}
    return {**base, **extra}


def test_nested_texts_are_collected_with_their_field_paths():
    texts, coverage = table_texts({"patterns": [_pattern()]})
    fields = {field for _, field, _ in texts}
    assert {"causes[].cause", "causes[].why", "ruled_out[].reason", "pattern_ar"} <= fields
    assert "id" not in fields and "source_url" not in fields and "system" not in fields
    assert coverage["causes[].cause"] == 1


def test_a_complaint_hidden_inside_a_cause_is_found(tmp_path):
    hidden = _pattern(causes=[{"cause": COMPLAINTS[0], "why": "copied"}])
    path = tmp_path / "patterns_test.json"
    path.write_text(json.dumps({"patterns": [hidden]}, ensure_ascii=False), encoding="utf-8")
    result = check(path, COMPLAINTS, fake_encode)
    assert "p1:causes[].cause" in result["literal"]
    assert "p1:causes[].cause" in result["at_or_above_0.85"]
    assert result["app_fields_unchecked"] == []


def test_a_missing_app_field_is_reported(tmp_path):
    path = tmp_path / "patterns_thin.json"
    thin = {k: v for k, v in _pattern().items() if k not in ("first_check", "ruled_out")}
    path.write_text(json.dumps({"patterns": [thin]}, ensure_ascii=False), encoding="utf-8")
    result = check(path, COMPLAINTS, fake_encode)
    assert set(result["app_fields_unchecked"]) == {"first_check", "ruled_out[].cause"}
    assert set(APP_FIELDS["patterns"]) - set(result["app_fields_unchecked"]) <= set(result["fields"])
