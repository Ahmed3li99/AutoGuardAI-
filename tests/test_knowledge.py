"""Knowledge retrieval: closest pattern by meaning, distant patterns left out, lines keep source and exclusions."""
import json

import numpy as np

from ai.knowledge import PatternIndex, pattern_lines


def fake_encode(texts):
    """Word-presence vectors over a tiny vocabulary, normalised: enough to tell 'traffic' from 'highway'."""
    vocab = ["traffic", "hot", "fan", "steering", "shake", "highway", "brake", "squeal"]
    out = np.array([[float(w in t.lower()) for w in vocab] for t in texts]) + 1e-9
    return out / np.linalg.norm(out, axis=1, keepdims=True)


PATTERNS = [
    {"id": "p1", "system": "cooling", "pattern_en": "Engine runs hot in traffic, fine on the highway, fan quiet",
     "causes": [{"cause": "cooling fan relay", "why": "no airflow when stopped"}, {"cause": "fan motor"}],
     "ruled_out": [{"cause": "thermostat stuck closed", "reason": "would overheat on the highway too"}],
     "first_check": "Does the fan run with A/C on?", "source_url": "https://www.aa1car.com/x"},
    {"id": "p2", "system": "brakes", "pattern_en": "Brake squeal when stopping", "causes": ["worn pads"],
     "first_check": "Look at the pad thickness", "source_url": "https://example.org/brakes"},
]


def test_closest_pattern_is_found_and_far_ones_are_dropped():
    index = PatternIndex(PATTERNS, fake_encode)
    best = index.closest("it gets hot in traffic and the fan is quiet", k=2, min_similarity=0.5)
    assert [p["id"] for p in best] == ["p1"]                    # the brake pattern is too far


def test_lines_say_general_keep_source_order_and_exclusions():
    line = pattern_lines(PATTERNS[:1])[0]
    assert line.startswith("Known fault pattern (general knowledge, https://www.aa1car.com/x)")
    assert "1. cooling fan relay; 2. fan motor" in line and "ruled out by this pattern: thermostat stuck closed" in line


def test_warning_light_is_used_only_when_a_light_is_mentioned():
    from ai.knowledge import WarningLightIndex, light_lines

    def enc(texts):
        vocab = ["زيت", "حرارة", "بطارية"]
        out = np.array([[float(w in t) for w in vocab] for t in texts]) + 1e-9
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    lights = [{"name_en": "Oil pressure", "name_ar": "لمبة ضغط الزيت", "color": "red", "meaning_ar": "ضغط الزيت قليل",
               "manual_action_ar": "وقّف المحرك فورًا", "page": "4-95"},
              {"name_en": "Charging", "name_ar": "لمبة البطارية", "color": "red", "meaning_ar": "الشحن",
               "manual_action_ar": "روح مركز خدمة", "page": "4-94"}]
    index = WarningLightIndex(lights, "Kia Sportage 2021", enc)
    found = index.mentioned("لمبة الزيت نورت وأنا ماشي")
    assert [x["page"] for x in found] == ["4-95"]
    assert index.mentioned("الزيت بينقص بسرعة") == []            # no light mentioned: nothing added
    line = light_lines(found, index.vehicle)[0]
    assert "Kia Sportage 2021 owner's manual p. 4-95" in line and "وقّف المحرك فورًا" in line


def test_sportage_manual_applies_only_to_the_same_car_and_market_rev059():
    from ai.knowledge import WarningLightIndex
    index = WarningLightIndex([], "Kia Sportage 2021 (QLS / Kuwait D08)", lambda t: np.zeros((len(t), 1)))
    assert index.manual_vehicle == {"make": "Kia", "model": "Sportage", "year": "2021", "market": "Kuwait"}
    ok = {"make": "Kia", "model": "Sportage", "year": 2021, "market": "kuwait"}
    assert index.applies_to(ok)
    for bad in ({**ok, "market": "US"}, {**ok, "market": None}, {**ok, "model": "Sport"}, {**ok, "year": 20},
                {**ok, "make": "Kia Motors"}, {**ok, "model": "Rio"}, None):
        assert not index.applies_to(bad), bad
    assert not WarningLightIndex([], "Kia Sportage", lambda t: np.zeros((len(t), 1))).applies_to(ok)


def test_light_instructions_reach_the_model_only_for_the_manuals_car():
    from types import SimpleNamespace

    from ai.knowledge import WarningLightIndex
    from ai.mechanic import HEADINGS, ask_mechanic
    good = "\n".join(f"{h} نص" for h in HEADINGS)

    def enc(texts):
        return np.ones((len(texts), 1))

    lights = WarningLightIndex([{"name_en": "Oil", "name_ar": "لمبة الزيت", "color": "red", "meaning_ar": "ضغط",
                                 "manual_action_ar": "وقّف فورًا", "page": "4-95"}], "Kia Sportage 2021 (QLS / Kuwait D08)", enc)
    models = SimpleNamespace(top=lambda t, k: [("engine", 1.0)], similar=lambda t, k: [], lights=lights)
    for vehicle, expect in (({"make": "Kia", "model": "Sportage", "year": 2021, "market": "Kuwait"}, True),
                            ({"make": "Kia", "model": "Sportage", "year": 2021}, False),
                            ({"make": "Toyota", "model": "Corolla", "year": 2020}, False), (None, False)):
        seen = []
        ask_mechanic("لمبة الزيت نورت", models, chat=lambda m: seen.append(m[-1]["content"]) or good,
                     vehicle=vehicle)
        assert ("وقّف فورًا" in seen[1]) is expect
        assert ("instructions were not added" in seen[1]) is (not expect)


def test_only_an_approved_table_with_its_exact_fingerprint_is_used_rev057(tmp_path):
    import hashlib

    from ai.knowledge import knowledge_approved
    table = tmp_path / "t.json"
    table.write_text('{"patterns": []}', encoding="utf-8")
    digest = hashlib.sha256(table.read_bytes()).hexdigest()
    approvals = tmp_path / "a.json"

    def ledger(status, sha):
        approvals.write_text(json.dumps({"tables": {str(table): {"status": status, "sha256": sha}}}), encoding="utf-8")

    ledger("research", digest)
    assert not knowledge_approved(table, approvals)                       # research: not for the owner
    ledger("approved", digest)
    assert knowledge_approved(table, approvals)
    table.write_text('{"patterns": [{"x": 1}]}', encoding="utf-8")         # changed after approval
    assert not knowledge_approved(table, approvals)
    assert not knowledge_approved(tmp_path / "missing.json", approvals)


def test_real_tables_are_research_today_so_the_app_does_not_load_them():
    from ai.knowledge import PATTERNS, WARNING_LIGHTS, knowledge_approved
    assert not knowledge_approved(PATTERNS) and not knowledge_approved(WARNING_LIGHTS)


def test_incomplete_pattern_records_are_left_out_with_a_reason_rev057():
    good = PATTERNS[0]
    bad = [{**good, "id": "x1", "source_url": ""}, {**good, "id": "x2", "first_check": " "},
           {**good, "id": "x3", "causes": []}, {**good, "id": "x4", "causes": [{"why": "no name"}]},
           {**good, "id": "x5", "system": "spaceship"}, {**good, "id": ""}, "not a record"]
    index = PatternIndex([good, *bad], fake_encode)
    assert [p["id"] for p in index.patterns] == ["p1"]
    reasons = dict(index.rejected)
    assert reasons["x1"] == "no web source" and reasons["x2"] == "no first check"
    assert reasons["x3"] == reasons["x4"] == "no named causes" and reasons["x5"] == "unknown system"


def test_missing_file_means_no_index(tmp_path):
    assert PatternIndex.load(fake_encode, tmp_path / "none.json") is None
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"patterns": PATTERNS}), encoding="utf-8")
    assert len(PatternIndex.load(fake_encode, path).patterns) == 2
