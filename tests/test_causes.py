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
        out = rank_once("evidence", chat=lambda m, c=causes: '{"facts": [], "causes": %s, "question": "q"}' % c)
        assert out["causes"] == [], causes
    assert rank_once("e", chat=lambda m: '["a", "b"]')["causes"] == []          # a list, not an object


def test_prompt_asks_for_all_facts_and_an_unasked_question():
    assert "explains ALL the facts" in RANK_PROMPT and "has NOT already said" in RANK_PROMPT


def test_rank_voting_joins_same_meaning_and_scores_by_position():
    same = lambda a, b: a.split()[0] == b.split()[0]       # noqa: E731 - "fan relay" ~ "fan relay fault"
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
