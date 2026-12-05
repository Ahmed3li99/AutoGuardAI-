"""Cause ranking: JSON parsing from a chat reply, a bad reply, and rank voting with same-meaning causes."""
from ai.causes import RANK_PROMPT, merge_votes, rank_causes, rank_once


def test_json_inside_text_is_read_and_capped_at_three_causes():
    reply = 'Sure.\n{"facts": ["hot only in traffic"], "causes": ["fan relay", "fan motor", "coolant temp ' \
            'sensor", "thermostat"], "question": "Does the fan spin with A/C on?"}'
    out = rank_once("evidence", chat=lambda m: reply)
    assert out["causes"] == ["fan relay", "fan motor", "coolant temp sensor"]
    assert out["facts"] == ["hot only in traffic"] and out["question"].startswith("Does")


def test_unreadable_reply_gives_no_causes_instead_of_a_guess():
    assert rank_once("evidence", chat=lambda m: "I think it is the fan.")["causes"] == []
    assert rank_once("evidence", chat=lambda m: "{not json}")["causes"] == []


def test_wrongly_typed_fields_give_no_ranking_rev056():
    for causes in ('"relay"', "3", '[["relay"]]', '["relay", 2]', '[""]', '{"a": 1}'):
        out = rank_once("evidence", chat=lambda m, c=causes: '{"facts": [], "causes": %s, "question": "q"}' % c)  # noqa: UP031 - JSON braces
        assert out["causes"] == [], causes
    assert rank_once("e", chat=lambda m: '["a", "b"]')["causes"] == []          # a list, not an object


def test_prompt_asks_for_all_facts_and_an_unasked_question():
    assert "explains ALL the facts" in RANK_PROMPT and "has NOT already said" in RANK_PROMPT


def test_rank_voting_joins_same_meaning_and_scores_by_position():
    same = lambda a, b: a.split()[0] == b.split()[0]
    answers = [["fan relay", "thermostat", "water pump"],
               ["fan relay fault", "coolant level", "thermostat"],
               ["thermostat", "fan relay", "radiator"]]
    # fan relay 3+3+2=8, thermostat 2+1+3=6, coolant level 2, water pump 1, radiator 1
    assert merge_votes(answers, same) == ["fan relay", "thermostat", "coolant level"]


def test_vote_variant_samples_several_answers():
    calls = []

    def chat(messages):
        calls.append(1)
        return '{"facts": [], "causes": ["wheel balance", "tire"], "question": "q"}'

    out = rank_causes("evidence", variant="vote", samples=3, chat=chat)
    assert len(calls) == 3 and out["causes"] == ["wheel balance", "tire"]


def test_urgency_is_read_only_from_the_three_known_levels():
    ok = rank_once("e", chat=lambda m: '{"causes": ["fan relay"], "urgency": "stop_now"}')
    assert ok["urgency"] == "stop_now"
    for bad in ('"STOP"', '"urgent"', "1", "null", '["stop_now"]'):
        assert rank_once("e", chat=lambda m, b=bad: '{"causes": ["x"], "urgency": %s}' % b)["urgency"] == ""  # noqa: UP031


def test_urgency_vote_takes_the_majority_and_breaks_ties_toward_safety():
    from ai.causes import vote_urgency
    assert vote_urgency(["soon", "soon", "stop_now"]) == "soon"
    assert vote_urgency(["soon", "stop_now", ""]) == "stop_now"          # tie between known levels: safer one
    assert vote_urgency(["routine", "soon"]) == "soon"
    assert vote_urgency(["", ""]) == ""


def test_votes_merge_by_meaning_like_the_measurement():
    import numpy as np

    from ai.causes import SAME_CAUSE, meaning_same

    def enc(texts):
        out = np.array([[1.0, 0.0] if "fan" in t else [0.0, 1.0] for t in texts])
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    same = meaning_same(enc)
    assert same("Cooling fan relay or fuse failure", "Cooling system fan relay failure")
    assert not same("fan relay", "thermostat stuck") and SAME_CAUSE == 0.68
    answers = [["thermostat stuck", "fan relay"], ["Cooling fan relay or fuse failure", "thermostat stuck"],
               ["Cooling system fan relay failure", "thermostat stuck"]]
    assert merge_votes(answers, same)[0] == "fan relay"          # 2+3+3 = 8 beat thermostat 3+2+2 = 7


def test_the_separate_urgency_question_reads_its_json_and_never_guesses():
    from ai.causes import URGENCY_PROMPT, ask_urgency
    seen = {}

    def chat(messages):
        seen["system"] = messages[0]["content"]
        return 'Sure: {"risk": "brakes may fade", "urgency": "stop_now"}'

    assert ask_urgency("evidence", chat=chat) == {"risk": "brakes may fade", "urgency": "stop_now"}
    assert seen["system"] == URGENCY_PROMPT
    assert ask_urgency("e", chat=lambda m: '{"risk": 3, "urgency": "urgent"}') == {"risk": "", "urgency": ""}
    assert ask_urgency("e", chat=lambda m: "no json here")["urgency"] == ""
    assert ask_urgency("e", chat=lambda m: '{"urgency": ["stop_now"]}')["urgency"] == ""


def test_judge_urgency_says_stop_now_from_one_answer_of_five_else_the_majority():
    from ai.causes import STOP_VOTES, URGENCY_SAMPLES, judge_urgency
    assert (URGENCY_SAMPLES, STOP_VOTES) == (5, 1)
    one = iter(['{"urgency": "soon"}'] * 4 + ['{"urgency": "stop_now"}'])
    assert judge_urgency("e", chat=lambda m: next(one)) == "stop_now"          # one warning of five is enough
    two = iter(['{"urgency": "soon"}'] * 4 + ['{"urgency": "stop_now"}'])
    assert judge_urgency("e", chat=lambda m: next(two), stop_votes=2) == "soon"
    tie = iter(['{"urgency": "soon"}', '{"urgency": "routine"}', "unreadable", '{"urgency": "routine"}',
                '{"urgency": "soon"}'])
    assert judge_urgency("e", chat=lambda m: next(tie)) == "soon"                # a tie goes to the more severe
    assert judge_urgency("e", chat=lambda m: "no json") == ""
