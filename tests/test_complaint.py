"""Model 1 (complaint -> car system): label rules, and the trained baseline when it is present."""
from pathlib import Path

import pytest

from ai.complaint import ComplaintModel, clean_text, label_for_tags, parse_tags

MODEL = Path(__file__).resolve().parents[1] / "models" / "complaint_system"


def test_one_system_only_and_no_non_car_questions():
    assert label_for_tags(["brakes", "honda", "brake-rotor"]) == "brakes"
    assert label_for_tags(["overheating", "battery"]) is None          # two systems: no label, no guess
    assert label_for_tags(["honda", "civic"]) is None                  # a make is not a system
    assert label_for_tags(["motorcycle", "brakes"]) is None            # not a car


def test_both_dump_tag_formats_and_html_are_read():
    assert parse_tags("|ac|hvac|") == parse_tags("<ac><hvac>") == ["ac", "hvac"]
    assert clean_text("&lt;p&gt;Car &amp;amp; truck&lt;/p&gt;") == "Car & truck"


def test_translation_keeps_the_drivers_words_and_asks_for_nothing_added():
    from ai.complaint import translate_complaint
    seen = {}

    def fake_chat(messages):
        seen["messages"] = messages
        return "The steering wheel shakes at 100 km/h"

    out = translate_complaint("الدركسيون بيرعش على 100", chat=fake_chat)
    system, user = seen["messages"]
    assert out == "The steering wheel shakes at 100 km/h" and user["content"] == "الدركسيون بيرعش على 100"
    assert "دركسيون = steering wheel" in system["content"] and "Add nothing" in system["content"]


def test_glossary_file_extends_the_built_in_terms_and_changes_the_prompt_version(tmp_path, monkeypatch):
    from ai import complaint
    csv_path = tmp_path / "terms.csv"
    csv_path.write_text("term_ar,english,kind,note\nتفتفة,engine sputtering,symptom,\nمارش,X,part,\n",
                        encoding="utf-8")
    terms = complaint.car_terms(csv_path)
    assert terms["تفتفة"] == "engine sputtering" and terms["مارش"] == "starter motor"   # built-in wins
    before = complaint.translation_version()
    monkeypatch.setattr(complaint, "car_terms", lambda path=None: terms)
    assert complaint.translation_version() != before and "تفتفة = engine sputtering" in \
        complaint.translation_system_prompt()


def test_averaged_model_ranks_by_the_mean_and_keeps_the_embedding_cases():
    from types import SimpleNamespace

    from ai.complaint import AveragedComplaintModel
    emb = SimpleNamespace(card={"model": "m3"}, top=lambda t, k: [("brakes", 0.6), ("tires", 0.4)],
                          similar=lambda t, k: [{"id": 7}])
    tfidf = SimpleNamespace(top=lambda t, k: [("tires", 0.9), ("brakes", 0.1)])
    model = AveragedComplaintModel(emb, tfidf)
    assert model.top("x", 2) == [("tires", 0.65), ("brakes", 0.35)]
    assert model.similar("x", 1) == [{"id": 7}] and model.card == {"model": "m3"}


def test_ollama_down_raises_instead_of_inventing_a_reply(monkeypatch):
    import urllib.request

    from ai import complaint

    def refuse(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(OSError):
        complaint.ollama_chat([{"role": "user", "content": "hi"}])


M3 = MODEL.parent / "complaint_system_m3"
ENCODER = MODEL.parent / "embeddings" / "bge-m3"


@pytest.mark.skipif(not ((M3 / "classifier.joblib").exists() and (ENCODER / "pytorch_model.bin").exists()),
                    reason="BGE-M3 model and index not on this machine")
def test_embedding_model_ranks_and_returns_linked_cases_with_answers():
    from ai.complaint import EmbeddingComplaintModel
    model = EmbeddingComplaintModel(M3, ENCODER, device="cpu")
    assert model.top("My brakes squeal and the pedal feels soft when I stop", 3)[0][0] == "brakes"
    cases = model.similar("Car overheats in traffic and the fan does not come on", 3)
    assert len(cases) == 3 and all(c["answer"] and c["link"].startswith("https://mechanics.stackexchange.com/q/")
                                   for c in cases)
    assert cases[0]["similarity"] >= cases[-1]["similarity"]
    assert model.card["results_arabic"]["frozen_sha256"].startswith("cf463c0e")


@pytest.mark.skipif(not (MODEL / "model.joblib").exists(), reason="trained model not built on this machine")
def test_trained_baseline_ranks_plain_complaints_and_keeps_its_card():
    model = ComplaintModel.load(MODEL)
    assert model.top("My brakes squeal and the pedal feels soft when I stop", 3)[0][0] == "brakes"
    assert model.top("Temperature gauge goes to hot and coolant is boiling over", 3)[0][0] == "cooling"
    assert "brakes" in [s for s, _ in model.top("grinding noise when stopping", 3)]
    card = model.card
    assert card["split"]["rule"].startswith("created < 2021-01-01") and card["results_test"]["top3_accuracy"] > 0.9
