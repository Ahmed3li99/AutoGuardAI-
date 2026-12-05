"""Red-flag phrases: wording match across Arabic spelling variants, only raising urgency, and the stop sentence."""
from types import SimpleNamespace

from ai.safety import RedFlags, most_severe, normalise_ar

PHRASES = [
    {"id": "rf_1", "phrase_ar": "الفرامل مش ماسكة خالص", "urgency": "stop_now", "source_url": "https://www.gov.uk/x"},
    {"id": "rf_2", "phrase_ar": "الدركسيون تقل", "urgency": "soon", "source_url": "https://www.gov.uk/y"},
    {"id": "rf_3", "phrase_ar": "دخان", "urgency": "stop_now", "source_url": ""},              # no source: ignored
    {"id": "rf_4", "phrase_ar": "صوت", "urgency": "routine", "source_url": "https://x"},       # not a red flag
]


def test_spelling_variants_and_diacritics_still_match():
    assert normalise_ar("الفرامل مش ماسكة") == normalise_ar("الفَرامل مش ماسكه")
    flags = RedFlags(PHRASES)
    assert [p["id"] for p in flags.found("وأنا نازل الكوبري الفرامل مش ماسكه خالص")] == ["rf_1"]
    assert flags.floor("العربية فيها دخان") == ""                     # the unsourced phrase is not used
    assert flags.floor("فيه صوت") == ""                               # routine entries are not red flags


def test_most_severe_only_raises():
    assert most_severe("routine", "stop_now") == most_severe("stop_now", "soon") == "stop_now"
    assert most_severe("", "soon") == "soon" and most_severe("", "") == ""


def test_owner_words_raise_urgency_and_put_the_stop_sentence_first():
    from ai.mechanic import HEADINGS, STOP_NOW_AR, ask_mechanic
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    models = SimpleNamespace(top=lambda t, k: [("brakes", 1.0)], similar=lambda t, k: [], red_flags=RedFlags(PHRASES))
    seen = []
    ans = ask_mechanic("الفرامل مش ماسكة خالص", models, chat=lambda m: seen.append(m[-1]["content"]) or good,
                       ranker=lambda msg: {"facts": [], "causes": ["brake fluid leak"], "question": "q",
                                           "urgency": "soon"})
    assert ans.urgency == "stop_now" and ans.reply.startswith(STOP_NOW_AR)
    assert "official warning guidance: «الفرامل مش ماسكة خالص» (stop_now, https://www.gov.uk/x)" in seen[-1]
    calm = ask_mechanic("الفرامل بتصفر شوية", models, chat=lambda m: good,
                        ranker=lambda msg: {"facts": [], "causes": ["pads"], "question": "q", "urgency": "routine"})
    assert calm.urgency == "routine"                                   # no red flag said: the ranking stands


def test_only_symptoms_said_now_count_not_questions_quotes_denials_or_corrections_rev061():
    flags = RedFlags(PHRASES)
    said_now = ["الفرامل مش ماسكة خالص", "لا الفرامل مش ماسكة خالص!", "وأنا نازل الكوبري الفرامل مش ماسكه خالص",
                "الفرامل مش ماسكة خالص وكمان فيه صوت"]
    not_now = ['يعني إيه جملة "الفرامل مش ماسكة خالص"؟ ده مش حاصل عندي',
               "هل الفرامل مش ماسكة خالص يعني خطر؟",
               "قالولي «الفرامل مش ماسكة خالص» بس عندي الفرامل تمام",
               "الفرامل مش ماسكة خالص قبل كده بس واتصلحت",
               "الفرامل مش ماسكة خالص. ده مش حاصل عندي، أنا بسأل بس"]
    for text in said_now:
        assert flags.floor(text) == "stop_now", text
    for text in not_now:
        assert flags.floor(text) == "", text
    # a denial in the next sentence about something else does not cancel the symptom
    assert flags.floor("الفرامل مش ماسكة خالص. التكييف مش حاصل فيه حاجة") == "stop_now"


def test_an_answer_denying_something_else_does_not_cancel_the_complaints_symptom():
    from ai.mechanic import HEADINGS, ask_mechanic
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    models = SimpleNamespace(top=lambda t, k: [("brakes", 1.0)], similar=lambda t, k: [], red_flags=RedFlags(PHRASES))
    ranker = lambda msg: {"facts": [], "causes": ["x"], "question": "q", "urgency": "soon"}
    ans = ask_mechanic("الفرامل مش ماسكة خالص", models, chat=lambda m: good, ranker=ranker,
                       history=[{"question": "فيه دخان؟", "answer": "لا، ده مش حاصل عندي"}])
    assert ans.urgency == "stop_now"
    asked = ask_mechanic("عندي سؤال بس", models, chat=lambda m: good, ranker=ranker,
                         history=[{"question": "q", "answer": 'يعني إيه "الفرامل مش ماسكة خالص"؟'}])
    assert asked.urgency == "soon"                                     # a question in an answer raises nothing


def test_core_stop_now_signs_are_always_on_and_respect_context():
    from ai.mechanic import HEADINGS, STOP_NOW_AR, ask_mechanic
    from ai.safety import core_stop_now
    assert core_stop_now("لمبة الزيت الحمرا نورت وأنا ماشي") == ["oil pressure light"]
    assert core_stop_now("الحرارة وصلت للأحمر والمية بتغلي") == ["temperature in the red"]
    assert core_stop_now("هل لمبة الزيت لو نورت يبقى خطر؟") == [] and core_stop_now("مفيش دخان ولا حاجة") == []
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    models = SimpleNamespace(top=lambda t, k: [("engine", 1.0)], similar=lambda t, k: [])   # no red-flag table
    seen = []
    ans = ask_mechanic("لمبة الزيت الحمرا نورت وأنا ماشي", models, chat=lambda m: seen.append(m[-1]["content"]) or good,
                       ranker=lambda msg: {"facts": [], "causes": ["low oil"], "question": "q", "urgency": "soon"})
    assert ans.urgency == "stop_now" and ans.reply.startswith(STOP_NOW_AR)
    assert "core stop-now sign: oil pressure light" in seen[-1]


def test_rev061_followups_normal_reading_help_request_hypothetical_and_owner_fix():
    from ai.safety import core_stop_now
    flags = RedFlags(PHRASES)
    # Codex 19:47: a normal reading is not a warning
    assert core_stop_now("ضغط الزيت طبيعي حسب العداد") == [] and core_stop_now("ضغط الزيت مش واطي") == []
    assert core_stop_now("ضغط الزيت واطي والموتور بيطقطق") == ["oil pressure light"]
    assert core_stop_now("لمبة ضغط الزيت منورة") == ["oil pressure light"]
    # Codex 19:15 and 19:47: asking what to do after stating the symptom keeps the signal
    for text in ("الفرامل مش ماسكة خالص، أعمل إيه دلوقتي؟", "الفرامل مش ماسكة خالص أعمل إيه دلوقتي؟"):
        assert core_stop_now(text) == ["brakes not holding"] and flags.floor(text) == "stop_now", text
    # still a question about the words, or a hypothetical: not a symptom now
    for text in ("يعني إيه الفرامل مش ماسكة خالص؟", "لو الفرامل مش ماسكة خالص أعمل إيه؟",
                 "أنا ماشي ولو الفرامل مش ماسكة خالص أعمل إيه؟"):
        assert core_stop_now(text) == [] and flags.floor(text) == "", text
    assert core_stop_now("لو سمحت الفرامل مش ماسكة خالص") == ["brakes not holding"]      # «please», not «if»
    # Gemini MSG-027: the owner fixed it himself
    assert core_stop_now("لمبة الزيت الحمرا نوّرت امبارح وصلحتها خلاص والنهاردة كويسة") == []
    # a part named without its danger
    for text in ("لمبة الزيت مش بتنور خالص", "الحرارة مش في الأحمر، على النص", "الدركسيون مش سايب",
                 "لما بولّع النور العالي العربية بتطفي", "بينقط زيت أحمر تحت العربية", "مش طالع دخان خالص"):
        assert core_stop_now(text) == [], text
    assert core_stop_now("الموتور ولّع ونار طالعة من الكبوت") == ["smoke or burning smell"]
    assert core_stop_now("الحرارة وصلت للأحمر") == ["temperature in the red"]


def test_core_rules_from_the_assistant_entry_with_a_calm_ranker_rev061():
    from ai.mechanic import HEADINGS, ask_mechanic
    good = "\n".join(f"{h} نص" for h in HEADINGS)
    models = SimpleNamespace(top=lambda t, k: [("engine", 1.0)], similar=lambda t, k: [])   # no tables
    def ranker(msg):
        return {"facts": [], "causes": ["x"], "question": "q", "urgency": "routine"}
    assert ask_mechanic("ضغط الزيت طبيعي حسب العداد", models, chat=lambda m: good, ranker=ranker).urgency == "routine"
    assert ask_mechanic("الفرامل مش ماسكة خالص، أعمل إيه؟", models, chat=lambda m: good,
                        ranker=ranker).urgency == "stop_now"


def test_red_flag_tables_load_together_and_a_missing_file_is_skipped(tmp_path):
    import json
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"phrases": [PHRASES[0]]}), encoding="utf-8")
    b.write_text(json.dumps([PHRASES[1]]), encoding="utf-8")
    flags = RedFlags.load_many([a, b, tmp_path / "missing.json"])
    assert [p["id"] for p in flags.phrases] == ["rf_1", "rf_2"]
    assert RedFlags.load_many([tmp_path / "missing.json"]) is None and RedFlags.load_many([]) is None


def test_a_light_described_off_and_a_denial_with_a_filler_word_raise_nothing_msg029():
    from ai.safety import core_stop_now
    assert core_stop_now("لمبة الزيت مطفية والضغط طبيعي") == []
    assert core_stop_now("لمبة الزيت منورة والضغط واطي") == ["oil pressure light"]             # positive pair
    assert core_stop_now("لمبة الزيت منورة والموتور طافي") == ["oil pressure light"]           # «طافي» = engine died
    assert core_stop_now("مفيش أي دخان من العربية") == [] and core_stop_now("مش طالع أي دخان") == []
    assert core_stop_now("فيه دخان أبيض كتير من العربية") == ["smoke or burning smell"]        # positive pair


def test_a_symptom_inside_a_long_quote_is_a_mention_and_one_outside_it_is_not():
    """Codex (MSG-032 check, 4 Dec): the whole quote is a mention, however long; the same words said outside any
    quote, or after a closed quote, still raise stop_now."""
    from ai.safety import core_stop_now
    assert core_stop_now("«مثال طويل: الفرامل مش ماسكة خالص — وده مجرد شرح»") == []
    assert core_stop_now('كتبت "مثال طويل: الفرامل مش ماسكة خالص — وده مجرد شرح" في الورقة') == []
    assert core_stop_now("الفرامل مش ماسكة خالص") == ["brakes not holding"]
    assert core_stop_now("الميكانيكي قالي «اطمن» بس الفرامل مش ماسكة خالص") == ["brakes not holding"]


def test_core_rules_catch_warning_lights_tyres_exhaust_and_stalls_said_calmly():
    """5 Dec 2026: the owner's reassurance («the car feels fine») hid these from the model on the used holdouts.
    Each sentence below is written here, not copied from a holdout."""
    from ai.safety import core_stop_now
    cases = {
        "نورت علامة إبريق الزيت الحمرا بس العربية ساحبة كويس": "oil pressure light",
        "اللمبة الحمرا اللي فيها علامة التعجب منورة وفرامل اليد نازلة": "red brake warning light",
        "علامة الفرامل نورت باللون الأحمر وانا ماشي": "red brake warning light",
        "رجلي بتنزل لتحت مع بدال الفرامل": "brakes not holding",
        "بدال الفرامل بقى بينزل لتحت اكتر من الطبيعي": "brakes not holding",
        "الكاوتش اللي قدام عمل فرقعة وبقى بيشد": "tyre burst or flat",
        "سمعت انفجار في الفردة اليمين": "tyre burst or flat",
        "في الكاوتش حتة منفوخة على الجنب": "tyre burst or flat",
        "شامم ريحة عادم جوه الصالون": "exhaust inside the car",
        "العربية فصلت مني فجأة في نص الطريق": "engine died while driving",
        "طلعت رسالة حرارة عالية للفتيس": "gearbox overheating",
        "الشاشة كاتبة ما تسوقش العربية": "the car says do not drive",
        "القربة فاضية والمية بتنقط": "coolant leaking fast",
        "شميت ريحة سلك سايح من التابلوه": "smoke or burning smell",
    }
    for text, rule in cases.items():
        assert rule in core_stop_now(text), text


def test_core_rules_leave_service_reminders_good_tyres_and_denials_alone():
    from ai.safety import core_stop_now
    for text in ("نورت لمبة تغيير الزيت", "الاستبن منفوخ كويس والعربية ماشية مظبوطة", "مفيش ريحة عادم خالص",
                 "لمبة الكاوتش الصفرا نورت", "ضغط الزيت طبيعي", "الفرامل ماسكة كويس",
                 "لو الكاوتش انفجر اعمل ايه؟", "يعني ايه علامة الفرامل الحمرا؟"):
        assert core_stop_now(text) == [], text
