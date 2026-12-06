"""Model 1 (complaint -> car system): label rules, and the trained baseline when it is present."""
import importlib.util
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


def _have(*names):
    return (M3 / "classifier.joblib").exists() and all((ENCODER / n).exists() for n in names)


@pytest.mark.parametrize("backend", [
    pytest.param("onnx", marks=pytest.mark.skipif(
        not _have("onnx/model.onnx", "onnx/model.onnx_data"), reason="BGE-M3 ONNX copy and index not here")),
    pytest.param("torch", marks=pytest.mark.skipif(
        not (_have("pytorch_model.bin") and importlib.util.find_spec("sentence_transformers")),
        reason="BGE-M3 PyTorch weights or sentence-transformers not here")),
])
def test_embedding_model_ranks_and_returns_linked_cases_with_answers(backend):
    from ai.complaint import EmbeddingComplaintModel
    model = EmbeddingComplaintModel(M3, ENCODER, device="cpu", backend=backend)
    assert model.backend == backend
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


def test_server_errors_are_retried_but_a_refused_connection_is_not(monkeypatch):
    import io
    import json
    import urllib.error
    import urllib.request

    from ai import complaint
    calls = {"n": 0}

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def flaky(req, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise urllib.error.HTTPError(req.full_url, 500, "runner restarting", {}, None)
        return Reply(json.dumps({"message": {"content": " ok "}}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", flaky)
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert complaint.ollama_chat([{"role": "user", "content": "x"}]) == "ok" and calls["n"] == 3

    def always_500(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 500, "down", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", always_500)
    with pytest.raises(OSError):                                       # HTTPError is an OSError: reported, not invented
        complaint.ollama_chat([{"role": "user", "content": "x"}])


def _fake_case_model():
    """Four indexed cases and an encoder that maps two question texts to fixed vectors (REV-068)."""
    import numpy as np

    from ai.complaint import EmbeddingComplaintModel

    def unit(*v):
        a = np.array(v, dtype="float32")
        return a / np.linalg.norm(a)

    table = {"Brakes squeal. ": unit(1, 0, 0, 0), "Car stalls when hot. ": unit(0, 1, 0, 0.01)}

    class Encoder:                                    # question text -> a fixed vector
        def encode(self, texts, **_k):
            return np.stack([table.get(t, unit(0, 0, 0, 1)) for t in texts])

    model = object.__new__(EmbeddingComplaintModel)
    model.encoder, model.index_sha256, model.held_out = Encoder(), "abc", None
    model.cases = [{"id": "1", "title": "Brakes squeal"}, {"id": "9", "title": "  CAR   stalls when hot"},
                   {"id": "7", "title": "Other wording, same post"}, {"id": "5", "title": "Radio is dead"}]
    model.index = np.stack([unit(1, 0, 0, 0), unit(0, 1, 0, 0), unit(0, 1, 0, 0.02), unit(0, 0, 1, 0)])
    return model


BRAKES = {"id": "1", "title": "Brakes squeal", "body": ""}
STALLS = {"id": "2", "title": "Car stalls when hot", "body": ""}


def test_held_out_questions_leave_the_case_index_by_id_title_or_near_text_rev068():
    """REV-068: a measured question must not find itself (or a copy) among the similar solved cases."""
    model = _fake_case_model()
    report = model.hold_out([BRAKES, STALLS])
    assert [c["id"] for c in model.cases] == ["5"] and model.index.shape == (1, 4)
    assert {k: report[k] for k in ("index_sha256", "questions", "removed", "removed_by_id_or_title",
                                   "removed_near_duplicates", "near_cosine", "cases_left")} == {
        "index_sha256": "abc", "questions": 2, "removed": 3, "removed_by_id_or_title": 2,
        "removed_near_duplicates": 1, "near_cosine": 0.95, "cases_left": 1}
    assert report["used_index_sha256"] == model.used_index_sha256() and model.held_out == report
    assert [c["id"] for c in model.similar("Brakes squeal. ", 3)] == ["5"]     # the question no longer finds itself


def test_question_fingerprint_follows_what_the_questions_say_rev072():
    """Codex REV-072: with id 99, changing the title from fan to oil gave the same questions_sha256 although a
    different number of cases left the index. The fingerprint now covers every field; order does not matter."""
    from ai.complaint import questions_content_sha256
    fan = {"id": "99", "title": "Radiator fan never turns on", "body": "Temp climbs in traffic"}
    oil = {**fan, "title": "Oil pressure light flickers"}
    assert questions_content_sha256([fan]) != questions_content_sha256([oil])
    assert questions_content_sha256([fan, BRAKES]) == questions_content_sha256([BRAKES, fan])
    assert questions_content_sha256([fan]) != questions_content_sha256([{**fan, "body": "Temp climbs on the highway"}])
    a, b = _fake_case_model().hold_out([fan]), _fake_case_model().hold_out([oil])
    assert a["question_ids_sha256"] == b["question_ids_sha256"]                # same id
    assert a["questions_sha256"] != b["questions_sha256"]                      # different question


def test_two_hold_outs_from_one_index_report_different_used_indexes_rev068():
    """Codex, MSG-039: the file fingerprint alone was the same for different remaining cases."""
    first, second = _fake_case_model(), _fake_case_model()
    a, b = first.hold_out([BRAKES]), second.hold_out([STALLS])
    assert a["index_sha256"] == b["index_sha256"] == "abc"                    # the same file was loaded
    assert a["used_index_sha256"] != b["used_index_sha256"]                    # but different indexes searched
    assert a["questions_sha256"] != b["questions_sha256"]
    untouched = _fake_case_model()
    assert untouched.used_index_sha256() not in (a["used_index_sha256"], b["used_index_sha256"])
    untouched.index[3] *= -1                                                  # same ids, other vectors
    assert untouched.used_index_sha256() != _fake_case_model().used_index_sha256()


def test_warming_the_chat_model_loads_it_and_never_raises(monkeypatch):
    """6 Dec 2026: the first question spent 11.6 s loading qwen3:8b. An empty /api/generate request loads it."""
    import io
    import json
    import urllib.error
    import urllib.request

    from ai import complaint
    sent = []

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(req, timeout=None):
        sent.append((req.full_url, json.loads(req.data)))
        return Reply(b'{"done": true}')

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert complaint.warm_chat_model() is True
    url, body = sent[0]
    assert url.endswith("/api/generate") and body == {"model": complaint.CHAT_MODEL, "keep_alive": "15m"}

    def refused(req, timeout=None):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    assert complaint.warm_chat_model() is False


def test_workshop_words_have_a_meaning_and_a_missing_file_gives_none(tmp_path):
    from ai.complaint import workshop_words
    words = workshop_words()
    assert len(words) > 100 and all(term and meaning for term, meaning in words)
    f = tmp_path / "g.csv"
    f.write_text("term_ar,english,kind,note\nكتاوت,fan switch,part,مفتاح المروحة\nمارش,starter,part,\n", encoding="utf-8")
    assert workshop_words(f) == [("كتاوت", "مفتاح المروحة")]
    assert workshop_words(tmp_path / "none.csv") == []
