"""The mechanic assistant: evidence assembly, code meanings, and behaviour when the chat model is down.
Fake models and a fake chat stand in for BGE-M3 and Ollama; nothing here needs a GPU or a network."""
import urllib.error

import numpy as np
import pandas as pd

from ai.mechanic import SYSTEM_PROMPT, ask_mechanic, build_user_message, explain_code, session_evidence
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


class FakeModels:
    def top(self, text, k=3):
        return [("cooling", 0.7), ("engine", 0.2), ("electrical", 0.1)][:k]

    def similar(self, text, k=3):
        return [{"title": "Overheats in traffic", "answer": "The radiator fan relay had failed.", "id": 1,
                 "link": "https://mechanics.stackexchange.com/q/1", "system": "cooling", "similarity": 0.8}][:k]


def _session(codes):
    data = pd.DataFrame({"t_s": np.arange(120.0), "speed_kmh": 0.0, "rpm": 750.0, "coolant_temp_c": 104.0})
    scan = {"status": "ok", "codes": codes, "pending": {"status": "ok", "codes": []}, "mil": bool(codes)}
    return NormalizedSession(data, SessionMetadata("obd:COM5", DataOrigin.LIVE_OBD, TimeBasis.RELATIVE_RECORDED,
                                                   diagnostic_scan=scan))


def test_generic_code_is_labelled_and_unknown_code_is_not_guessed():
    p0300 = explain_code("P0300")
    assert p0300["known"] and p0300["generic"] and "Misfire" in p0300["title"] and p0300["causes"]
    assert "CC0" in p0300["source"]
    unknown = explain_code("P1ABC")
    assert not unknown["known"] and "manufacturer" in unknown["note"]


def test_evidence_keeps_codes_scope_units_and_context():
    ev = session_evidence(_session(["P0217"]))
    assert ev["scan"] == "complete" and "engine and transmission" in ev["scan_scope"]
    assert ev["codes"][0]["code"] == "P0217" and ev["readings"]["coolant_temp_c"] == {"min": 104.0, "max": 104.0,
                                                                                      "unit": "°C"}
    assert ev["context_seconds"]["stationary_s"] > 0
    assert session_evidence(None) == {"connected": False}


def test_reply_is_built_only_from_the_evidence_sent():
    seen = []

    def chat(messages):
        seen.append(messages)
        return "Translated" if len(seen) == 1 else "الأسباب المحتملة: مروحة الرادياتير"

    ans = ask_mechanic("الحرارة بتعلى في الزحمة", FakeModels(), session=_session(["P0217"]), chat=chat)
    assert ans.status == "ok" and ans.reply.startswith("الأسباب المحتملة")
    system, user = seen[1]
    assert system["content"] == SYSTEM_PROMPT and "Use ONLY the evidence" in SYSTEM_PROMPT
    assert "P0217" in user["content"] and "general, another car" in user["content"]
    assert "104.0 to 104.0 °C" in user["content"]
    assert ans.sources[0] == "https://mechanics.stackexchange.com/q/1"


def test_chat_down_returns_evidence_and_says_why_without_inventing_a_reply():
    def down(messages):
        raise urllib.error.URLError("connection refused")

    ans = ask_mechanic("العربية مش بتدور", FakeModels(), chat=down)
    assert ans.status == "chat_unavailable" and ans.reply is None and "not reachable" in ans.note
    assert ans.translation is None and ans.systems[0][0] == "cooling" and ans.similar
    assert ans.evidence == {"connected": False}


def test_owner_checks_come_from_the_manual_with_their_page_and_stop_sign():
    from ai.mechanic import owner_checks
    checks = owner_checks()
    if not checks:                                   # data file not on this machine
        return
    assert "electrical" in checks and "electrical_charging" not in checks      # same names as model 1
    text = build_user_message("الحرارة بتعلى", None, [("cooling", 0.9)], [], {"connected": False}, None, checks)
    assert "Safe owner check for Cooling (owner's manual p." in text and "stop and get help if:" in text
    # REV-057: without an approved table passed in, no owner check reaches the model
    assert "Safe owner check" not in build_user_message("الحرارة بتعلى", None, [("cooling", 0.9)], [],
                                                        {"connected": False})


def test_english_or_shapeless_reply_gets_one_rewrite_into_the_four_egyptian_parts():
    from ai.mechanic import HEADINGS, REWRITE_PROMPT, needs_rewrite
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    assert not needs_rewrite(good) and needs_rewrite("**Possible causes:** fan relay") and not needs_rewrite(None)
    calls = []

    def chat(messages):
        calls.append(messages[0]["content"])
        return {1: "translated", 2: "**Possible causes:** fan relay"}.get(len(calls), good)

    ans = ask_mechanic("الحرارة بتعلى", FakeModels(), chat=chat)
    assert ans.reply == good and len(calls) == 3 and calls[2] == REWRITE_PROMPT
    assert "drop any step that needs tools" in REWRITE_PROMPT


def test_ranked_causes_decide_the_order_the_writer_uses():
    from ai.mechanic import HEADINGS
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    seen = []

    def chat(messages):
        seen.append(messages[-1]["content"])
        return "translated" if len(seen) == 1 else good

    ranker = lambda msg: {"facts": [], "causes": ["fan relay", "fan motor"], "question": "Fan with A/C on?"}  # noqa: E731
    ans = ask_mechanic("الحرارة بتعلى", FakeModels(), chat=chat, ranker=ranker)
    assert ans.ranked_causes == ["fan relay", "fan motor"]
    assert "use exactly these, in this order): 1. fan relay; 2. fan motor" in seen[1]
    assert "Separating question to ask: Fan with A/C on?" in seen[1]


def test_demo_and_imported_sessions_are_not_presented_as_the_owners_car_rev053():
    from core.data_sources.synthetic_demo import SyntheticDemoDataSource
    demo = session_evidence(SyntheticDemoDataSource().read_session())
    assert demo["connected"] is False and "synthetic" in demo["excluded"]
    assert "No car data used" in build_user_message("x", None, [("engine", 1.0)], [], demo)
    live = session_evidence(_session(["P0217"]))
    text = build_user_message("x", None, [("cooling", 1.0)], [], live)
    assert "saved live recording from the owner's adapter" in text and "not a live reading now" in text
    imported = _session([])
    imported.meta.origin = DataOrigin.RECORDED
    ev = session_evidence(imported)
    assert "not confirmed" in ev["source"] and "This car's scan" not in build_user_message("x", None, [], [], ev)


def test_not_connected_message_says_no_codes_were_read():
    text = build_user_message("صوت في العفشة", None, [("suspension", 0.9)], [], {"connected": False})
    assert "not connected" in text and "Code" not in text
