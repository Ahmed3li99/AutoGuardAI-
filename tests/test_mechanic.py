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


def test_scoped_patterns_reach_the_evidence_only_for_a_matching_car():
    """REV-064: from the request to the evidence, with a matching car, a different car and an unknown gearbox."""
    from ai.knowledge import PatternIndex

    rfe = {"id": "pat_119", "system": "transmission", "pattern_en": "Holds low gears on cold mornings",
           "causes": [{"cause": "normal cold-fluid shift strategy"}], "first_check": "Compare fluid temperature",
           "source_url": "https://www.aa1car.com/library/transmission_chrysler_45rfe.htm",
           "vehicle_scope": "Chrysler / Dodge / Jeep 45RFE & 545RFE electronic automatic transmissions ONLY",
           "equipment_scope": "Standard transmission components"}
    dct = {**rfe, "id": "pat_120", "pattern_en": "DCT drops into neutral mid-drive",
           "vehicle_scope": "2021-2022 Hyundai & Kia Dual-Clutch Transmission (DCT) recall scope"}
    general = {**rfe, "id": "gen_1", "pattern_en": "Shifts late until warm",
               "vehicle_scope": "General passenger vehicles (universal automotive diagnostic mechanism)"}

    class Models(FakeModels):
        patterns = PatternIndex([rfe, dct, general], lambda texts: np.ones((len(texts), 2)) / np.sqrt(2))

    def evidence_for(vehicle):
        seen = []

        def chat(messages):
            seen.append(messages)
            return "Translated" if len(seen) == 1 else "الأسباب المحتملة: الفتيس"

        ask_mechanic("الفتيس بيفصل وهي ماشية", Models(), chat=chat, vehicle=vehicle)
        return seen[1][1]["content"]

    jeep = {"make": "Jeep", "model": "Grand Cherokee", "year": "2012"}
    matching = evidence_for({**jeep, "transmission": "45RFE"})
    assert "Holds low gears on cold mornings" in matching and "applies to: Chrysler / Dodge / Jeep 45RFE" in matching
    for car in ({"make": "Toyota", "model": "Corolla", "year": "2021", "transmission": "automatic"}, jeep):
        other = evidence_for(car)          # a different car, and the same car with its gearbox unknown
        assert "Holds low gears" not in other and "were left out" in other
        assert "Shifts late until warm" in other
    # A recall pattern stays out for a Kia DCT of the right years until coverage is confirmed for this car.
    kia_dct = {"make": "Kia", "model": "Sportage", "year": "2021", "market": "Kuwait", "transmission": "DCT"}
    assert "DCT drops into neutral" not in evidence_for(kia_dct)
    assert "DCT drops into neutral" in evidence_for({**kia_dct, "bulletins": ["pat_120"]})


def test_generic_code_is_labelled_and_unknown_code_is_not_guessed():
    p0300 = explain_code("P0300")
    assert p0300["known"] and p0300["generic"] and "Misfire" in p0300["title"] and p0300["causes"]
    assert "CC0" in p0300["source"]
    unknown = explain_code("P1ABC")
    assert not unknown["known"] and "manufacturer" in unknown["note"]


def test_evidence_keeps_codes_scope_units_and_context():
    ev = session_evidence(_session(["P0217"]))
    # REV-047 (MSG-037): with no answering module recorded, the evidence never says the engine or gearbox answered.
    assert ev["scan"] == "complete" and ev["scan_responders"] == []
    assert "not recorded" in ev["scan_scope"] and "not a whole-car result" in ev["scan_scope"]
    assert "ما اتسجلش أنهي وحدة ردت" in ev["scan_scope_ar"] and "مش سلامة العربية كلها" in ev["scan_scope_ar"]
    assert "engine and transmission modules only" not in ev["scan_scope"]
    assert ev["codes"][0]["code"] == "P0217" and ev["readings"]["coolant_temp_c"] == {"min": 104.0, "max": 104.0,
                                                                                      "unit": "°C"}
    assert ev["context_seconds"]["stationary_s"] > 0
    assert session_evidence(None) == {"connected": False, "has_data": False}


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


def test_progress_reports_each_step_in_order_and_changes_nothing():
    """Owner, 6 Dec 2026: show the wait while the reply is prepared. The steps come in order, the search step's
    count follows, and the reply is the same with or without someone listening."""
    from ai.mechanic import PROGRESS_STEPS

    def chat(messages):
        return "Translated" if "translate" in messages[0]["content"].lower() else "الأسباب المحتملة: مروحة"

    seen = []
    told = ask_mechanic("الحرارة بتعلى في الزحمة", FakeModels(), chat=chat,
                        progress=lambda step, info=None: seen.append((step, info)))
    alone = ask_mechanic("الحرارة بتعلى في الزحمة", FakeModels(), chat=chat)
    assert [s for s, _ in seen] == list(PROGRESS_STEPS)
    assert dict(seen)["rank"] == {"cases": len(told.similar)} and told.similar
    assert told.reply == alone.reply and told.urgency == alone.urgency


def test_chat_down_returns_evidence_and_says_why_without_inventing_a_reply():
    def down(messages):
        raise urllib.error.URLError("connection refused")

    ans = ask_mechanic("العربية مش بتدور", FakeModels(), chat=down)
    assert ans.status == "chat_unavailable" and ans.reply is None and "not reachable" in ans.note
    assert ans.translation is None and ans.systems[0][0] == "cooling" and ans.similar
    assert ans.evidence == {"connected": False, "has_data": False}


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

    ranker = lambda msg: {"facts": [], "causes": ["fan relay", "fan motor"], "question": "Fan with A/C on?"}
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


def test_owner_checks_reach_the_model_only_for_the_manuals_car_rev060():
    from types import SimpleNamespace

    from ai.mechanic import HEADINGS
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    checks = {"cooling": [{"check_ar": "بص على القربة وهي باردة", "conditions": "موتور بارد", "stop_if": "تحت MIN",
                           "source_url": "https://ownersmanual.kia.com/x", "page": "8-41"}]}
    models = SimpleNamespace(top=lambda t, k: [("cooling", 1.0)], similar=lambda t, k: [], owner_checks=checks,
                             owner_checks_vehicle="Kia Sportage 2021 (QLS / Kuwait D08) + NHTSA")
    cases = [({"make": "Kia", "model": "Sportage", "year": 2021, "market": "Kuwait"}, True),
             ({"make": "Toyota", "model": "Corolla", "year": 2016, "market": "Egypt"}, False),
             ({"make": "Kia", "model": "Sportage", "year": 2021, "market": None}, False), (None, False)]
    for vehicle, expect in cases:
        seen = []
        ask_mechanic("الحرارة بتعلى", models, chat=lambda m, seen=seen: seen.append(m[-1]["content"]) or good,
                     vehicle=vehicle)
        assert ("بص على القربة" in seen[1]) is expect, vehicle
        assert ("Owner checks from one car's manual were not added" in seen[1]) is (not expect), vehicle


def test_follow_up_answers_reach_the_ranker_as_facts_and_sharpen_the_search():
    from ai.mechanic import HEADINGS, question_from_reply
    reply = (f"{HEADINGS[0]} مروحة\n{HEADINGS[1]} هل المروحة بتلف لما تشغل التكييف؟\n"
             f"{HEADINGS[2]} القربة\n{HEADINGS[3]} لو الحرارة في الأحمر")
    assert question_from_reply(reply) == "هل المروحة بتلف لما تشغل التكييف؟" and question_from_reply(None) == ""
    seen, queries = [], []

    class Models(FakeModels):
        def top(self, text, k=3):
            queries.append(text)
            return super().top(text, k)

    def chat(messages):
        return "EN:" + messages[-1]["content"] if "translate" in messages[0]["content"] else reply

    history = [{"question": "هل المروحة بتلف؟", "answer": "لا، واقفة خالص"}, {"question": "x", "answer": "  "}]
    ans = ask_mechanic("الحرارة بتعلى في الزحمة", Models(), chat=chat,
                       ranker=lambda msg: seen.append(msg) or {"facts": [], "causes": ["fan relay"], "question": "q"},
                       history=history)
    assert "Owner's answers to your earlier questions" in seen[0]
    assert "You asked: هل المروحة بتلف؟ | the owner answered: لا، واقفة خالص (English: EN:لا، واقفة خالص)" in seen[0]
    assert ans.history == history[:1]                         # the empty answer is dropped
    assert "EN:لا، واقفة خالص" in queries[0]                 # the answer also sharpens the system search
    assert ans.question == "هل المروحة بتلف لما تشغل التكييف؟"


def test_not_connected_message_says_no_codes_were_read():
    text = build_user_message("صوت في العفشة", None, [("suspension", 0.9)], [], {"connected": False})
    assert "not connected" in text and "Code" not in text


def test_stop_now_reply_starts_with_the_fixed_stop_sentence():
    from ai.mechanic import HEADINGS, STOP_NOW_AR
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    ranker = lambda msg: {"facts": [], "causes": ["oil pump"], "question": "q", "urgency": "stop_now"}
    ans = ask_mechanic("لمبة الزيت الحمرا نورت", FakeModels(), chat=lambda m: good, ranker=ranker)
    assert ans.reply.startswith(STOP_NOW_AR) and ans.urgency == "stop_now"
    calm = ask_mechanic("صوت خفيف", FakeModels(), chat=lambda m: good,
                        ranker=lambda msg: {"facts": [], "causes": ["x"], "question": "q", "urgency": "routine"})
    assert not calm.reply.startswith(STOP_NOW_AR) and calm.urgency == "routine"


def test_a_reply_with_words_that_mix_arabic_and_latin_letters_is_rewritten():
    from ai.mechanic import HEADINGS, mixed_words, needs_rewrite
    body = "\n".join(f"{h} كلام" for h in HEADINGS)
    assert not needs_rewrite(body + "\nلمبة الـABS منورة (ABS)")       # tatweel form and a separate word are fine
    assert mixed_words("ارتفاع التمperature بسرعة") == ["التمperature"]
    assert needs_rewrite(body + "\nارتفاع التمperature بسرعة")


def test_the_urgency_judge_decides_and_the_ranker_level_is_only_a_fallback():
    from types import SimpleNamespace

    from ai.mechanic import HEADINGS, ask_mechanic
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    models = SimpleNamespace(top=lambda t, k: [("brakes", 1.0)], similar=lambda t, k: [])

    def ranker(msg):
        return {"facts": [], "causes": ["x"], "question": "q", "urgency": "soon"}

    def ask(judge):
        return ask_mechanic("العربية بتشد يمين مع الفرامل", models, chat=lambda m: good, ranker=ranker,
                            urgency_judge=judge).urgency
    assert ask(lambda msg: "stop_now") == "stop_now" and ask(lambda msg: "routine") == "routine"
    assert ask(lambda msg: "") == "soon" and ask(None) == "soon"                      # undecided: the ranker's level

    def down(msg):
        raise OSError("ollama down")
    assert ask(down) == "soon"
    calm = ask_mechanic("لمبة الزيت الحمرا نورت وأنا ماشي", models, chat=lambda m: good, ranker=ranker,
                        urgency_judge=lambda msg: "routine")
    assert calm.urgency == "stop_now"                                                  # the core floor still raises


def test_manual_pages_are_kept_only_when_a_manual_was_in_the_evidence():
    from types import SimpleNamespace

    from ai.mechanic import HEADINGS, ask_mechanic, strip_page_refs
    assert strip_page_refs("- بص على مستوى المية (ص 12)\n- الكاوتش (صفحة 8-41) و(page 3)") == \
        "- بص على مستوى المية\n- الكاوتش و"
    assert strip_page_refs("القربة (مش وهي سخنة)") == "القربة (مش وهي سخنة)" and strip_page_refs(None) is None
    reply = "\n".join(f"{h} نص (ص 12)" for h in HEADINGS)
    seen = []
    models = SimpleNamespace(top=lambda t, k: [("cooling", 1.0)], similar=lambda t, k: [])      # no checks table
    ans = ask_mechanic("الحرارة بتعلى", models, chat=lambda m: seen.append(m[-1]["content"]) or reply,
                       ranker=lambda msg: {"facts": [], "causes": ["x"], "question": "q", "urgency": "soon"})
    assert "(ص 12)" not in ans.reply and "cite no manual page" in seen[-1]
    checks = {"cooling": [{"check_ar": "بص على القربة", "conditions": "موتور بارد", "stop_if": "تحت MIN",
                           "source_url": "https://ownersmanual.kia.com/x", "page": "8-41"}]}
    car = {"make": "Kia", "model": "Sportage", "year": 2021, "market": "Kuwait"}
    mixed = "\n".join(f"{h} بص على القربة (ص 8-41) وكمان (ص 12)" for h in HEADINGS)
    kept = ask_mechanic("الحرارة بتعلى", SimpleNamespace(top=models.top, similar=models.similar, owner_checks=checks,
                                                          owner_checks_vehicle="Kia Sportage 2021 (QLS / Kuwait D08)"),
                        chat=lambda m: mixed, vehicle=car,
                        ranker=lambda msg: {"facts": [], "causes": ["x"], "question": "q", "urgency": "soon"})
    assert "(ص 8-41)" in kept.reply and "(ص 12)" not in kept.reply     # REV-063: the cited page only


def test_page_references_outside_brackets_and_in_any_spelling_are_checked_rev063():
    from ai.mechanic import keep_supported_pages
    evidence = ("Safe owner check for Cooling (owner's manual p. 8-41): x\n"
                "Warning light in the Kia owner's manual p. 4-93 (red): y\n"
                "Similar solved case 1 (general, another car, https://x): see the service manual p. 45")
    reply = ("راجع صفحة 999 في دليل العربية. بص على القربة (ص ٨-٤١) والصفحة 4-93 كمان، "
             "ومش (page 45) ولا p. 7 ولا نص 12 ولا مخصص 12")
    out = keep_supported_pages(reply, evidence)
    assert "999" not in out and "راجع دليل العربية" in out              # Codex's case, inline, with «في»
    assert "(ص ٨-٤١)" in out and "الصفحة 4-93" in out                   # cited pages, Arabic digits too
    assert "45" not in out and "p. 7" not in out                         # a page from a forum answer is not cited
    assert "نص 12" in out and "مخصص 12" in out                           # not page references at all


def test_every_page_in_a_dual_or_plural_reference_is_checked_rev063():
    """Codex's case: «راجع الصفحتين ٩٩٨ و٩٩٩ في دليل العربية» stayed; now each page is checked on its own."""
    from ai.mechanic import keep_supported_pages, strip_page_refs
    assert strip_page_refs("راجع الصفحتين ٩٩٨ و٩٩٩ في دليل العربية") == "راجع دليل العربية"
    assert strip_page_refs("شوف صفحات 12، 13 و14 والدليل") == "شوف والدليل"
    assert strip_page_refs("see pages 3 and 4 too") == "see too"
    evidence = "Safe owner check for Cooling (owner's manual p. 998): x\nWarning light in the X owner's manual p. 4-93: y"
    out = keep_supported_pages("راجع الصفحتين ٩٩٨ و٩٩٩ في دليل العربية، والصفحات 4-93 و12 كمان", evidence)
    assert out == "راجع الصفحة ٩٩٨ في دليل العربية، والصفحة 4-93 كمان"        # the cited pages alone survive
    assert keep_supported_pages("(pages 998 and 999)", evidence) == "(page 998)"
    assert keep_supported_pages("الصفحتين ٩٩٨ و4-93", evidence) == "الصفحتين ٩٩٨ و4-93"   # both cited: unchanged
    assert strip_page_refs("بص 5 دقايق وبعدين بص 12 مرة") == "بص 5 دقايق وبعدين بص 12 مرة"   # «بص» is not a page
    # Every form from a small grammar of page references goes, not only the forms a review has reported so far.
    import itertools
    arabic = ["ص", "صفحة", "صفحه", "الصفحة", "صفحات", "الصفحات", "صفحتين", "الصفحتين", "صفحتي"]
    latin = ["page", "pages", "p.", "pp."]
    numbers = ["999", "٩٩٩", "998-999", "٩٩٨-٩٩٩"]
    for word, num, marker, shape in itertools.product(arabic + latin, numbers, ["", "رقم ", "no. "],
                                                      ["راجع {} في الدليل", "شوف ({})", "وكمان {}، تمام"]):
        if (marker == "رقم ") != (word in arabic) and marker:
            continue
        lists = [num] + ([f"{num} و٩٩٧", f"{num}، 997"] if word in arabic else [f"{num} and 997", f"{num}, 997"])
        for pages in lists:
            text = shape.format(f"{word} {marker}{pages}")
            out = strip_page_refs(text)
            assert not any(d in out for d in ("999", "٩٩٩", "997", "٩٩٧")), (text, out)
    # Codex's second case (MSG-035): «صفحة رقم»; and in a mixed reply only the cited page stays.
    assert strip_page_refs("راجع صفحة رقم ٩٩٩ في دليل العربية") == "راجع دليل العربية"
    assert strip_page_refs("see page number 12 and page no. 7 too") == "see and too"
    assert keep_supported_pages("راجع صفحة رقم ٩٩٨ والصفحة رقم ٩٩٩", evidence) == "راجع صفحة رقم ٩٩٨"


def test_mixed_words_left_after_the_rewrite_get_one_more_pass_and_the_owner_is_addressed_as_usual():
    from types import SimpleNamespace

    from ai.mechanic import HEADINGS, SYSTEM_PROMPT, ask_mechanic
    assert "masculine singular" in SYSTEM_PROMPT and "Never join Arabic and Latin letters" in SYSTEM_PROMPT
    good = "\n".join(f"{h} جوان الراس" for h in HEADINGS)
    bad = "\n".join(f"{h} هيد جasket" for h in HEADINGS)
    calls = []

    def chat(messages):
        calls.append(messages[0]["content"][:40])
        return {1: "translation", 2: bad, 3: bad, 4: good}.get(len(calls), good)
    models = SimpleNamespace(top=lambda t, k: [("cooling", 1.0)], similar=lambda t, k: [])
    ans = ask_mechanic("الحرارة بتعلى", models, chat=chat,
                       ranker=lambda msg: {"facts": [], "causes": ["x"], "question": "q", "urgency": "soon"})
    assert "جasket" not in ans.reply and len(calls) == 4                 # writer, rewrite, one more rewrite: no more


def test_a_mixed_word_that_survives_every_pass_becomes_the_part_name_never_the_glitch():
    """5 Dec 2026, packaged EXE: «صمام التمperature» stayed after both rewrite passes."""
    from types import SimpleNamespace

    from ai.mechanic import HEADINGS, UNCLEAR_WORD, ask_mechanic, mixed_words, repair_mixed
    assert repair_mixed("صمام التمperature مش بيفتح، وجasket باظ.") == "صمام الحرارة مش بيفتح، والجوان باظ."
    assert repair_mixed("«التمperature»، كمان") == "«الحرارة»، كمان"
    assert repair_mixed("كلمة زيxq غريبة") == f"كلمة {UNCLEAR_WORD} غريبة"
    assert repair_mixed("لمبة الـABS منورة (ABS) و OBD") == "لمبة الـABS منورة (ABS) و OBD"   # not mixed: untouched
    # REV-071, also a code stuck to Arabic with no separator on either side: the whole code stays.
    evidence = "التمperature:105،التمperature/P0420،التمperature،والفرامل كودP0420 وP0171دا"
    corrected = "الحرارة:105،الحرارة/P0420،الحرارة،والفرامل كود P0420 و P0171 دا"
    assert repair_mixed(evidence) == corrected
    bad = "\n".join(f"{h} صمام التمperature {evidence}" for h in HEADINGS)
    seen = []

    def chat(messages):
        seen.append(messages[-1]["content"])
        return "translation" if len(seen) == 1 else bad
    models = SimpleNamespace(top=lambda t, k: [("cooling", 1.0)], similar=lambda t, k: [])
    ans = ask_mechanic("الحرارة بتعلى", models, chat=chat,
                       ranker=lambda msg: {"facts": [], "causes": ["Radiator clogged", "Thermostat stuck"],
                                           "question": "q", "urgency": "soon"})
    assert not mixed_words(ans.reply) and "صمام الحرارة" in ans.reply
    assert corrected in ans.reply
    assert "«التمperature»" in seen[-1]                                   # the last pass is told which words
    assert "radiator = الرادياتير" in seen[1] and "thermostat = الثرموستات" in seen[1]   # the writer gets the names


def test_an_empty_page_slot_is_dropped_and_a_real_page_stays():
    """5 Dec 2026, packaged EXE: every check line ended with «صفحة: لا صفحة» because no approved checks table
    gave a page, while the prompt asks for one."""
    from types import SimpleNamespace

    from ai.mechanic import HEADINGS, ask_mechanic, drop_empty_page_fields
    assert drop_empty_page_fields("- افحص المروحة (التحقق: وقت الزحمة، صفحة: لا صفحة).") == \
        "- افحص المروحة (التحقق: وقت الزحمة)."
    assert drop_empty_page_fields("- check the fan (when: in traffic, page: none).") == \
        "- check the fan (when: in traffic)."
    assert drop_empty_page_fields("- افحص المية (صفحة: مفيش).") == "- افحص المية."
    for keep in ("- افحص المية (التحقق: المحرك بارد، صفحة 8-41).", "لا صفحة هنا، والكلام عادي."):
        assert drop_empty_page_fields(keep) == keep
    reply = "\n".join(f"{h} افحص المروحة (التحقق: وقت الزحمة، صفحة: لا صفحة)." for h in HEADINGS)
    calls = []

    def chat(messages):
        calls.append(1)
        return "translation" if len(calls) == 1 else reply
    models = SimpleNamespace(top=lambda t, k: [("cooling", 1.0)], similar=lambda t, k: [])
    ans = ask_mechanic("الحرارة بتعلى", models, chat=chat,
                       ranker=lambda msg: {"facts": [], "causes": ["Radiator clogged"], "question": "q",
                                           "urgency": "soon"})
    assert "لا صفحة" not in ans.reply and "(التحقق: وقت الزحمة)." in ans.reply


def test_the_app_gives_the_ranker_as_many_similar_cases_as_the_measurements_did():
    """What was measured is what runs: the dev and held-out numbers used 5 similar solved cases (the app used 3)."""
    import inspect
    import re
    from pathlib import Path

    from ai.mechanic import SIMILAR_CASES, ask_mechanic
    assert inspect.signature(ask_mechanic).parameters["k_similar"].default == SIMILAR_CASES
    root = Path(__file__).resolve().parents[1] / "experiments"
    for name in ("eval_causes.py", "eval_followup.py", "dev_urgency.py"):
        used = {int(n) for n in re.findall(r"models\.similar\(en, (\d+)\)", (root / name).read_text(encoding="utf-8"))}
        assert used == {SIMILAR_CASES}, name
