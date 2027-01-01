"""The answer check in a whole turn: what the person gets when the model names a wrong source, or none."""

from __future__ import annotations

import pytest

from team_assistant.citations import NOT_CHECKED, NOT_FOUND
from team_assistant.data import contributions, escalations
from team_assistant.graph import invoke, run_turn
from team_assistant.nodes.answer_check import STAYS_DONE
from team_assistant.nodes.talk import ONLY_SEARCH
from team_assistant.tools import client
from team_assistant.tools.answer import Answer
from team_assistant.tools.run import DOWN_NOTE
from tests.conftest import person

LEAVE = ("search_knowledge", {"query": "How long is new parent leave?"})
PAYDAY = ("search_knowledge", {"query": "When is payday?"})
NOWHERE = ("search_knowledge", {"query": "What is the capital of Australia?"})
ESCALATE = ("escalate", {"message": "When is payday?"})
RIGHT = "12 weeks.\nSource: New Parent Leave"
INVENTED = "90 days.\nSource: Payday Policy"


@pytest.fixture(autouse=True)
def everybody(team):
    """Alice asks."""


def test_a_right_page_passes_as_it_is(play):
    model = play("alice", [LEAVE], RIGHT)
    assert model.reply == RIGHT and len(model.seen) == 2


@pytest.mark.parametrize("name", ["alice", "boss", "stranger"])
def test_small_talk_needs_no_page(play, name):
    model = play(name, "Good morning!")
    assert model.reply == "Good morning!" and len(model.seen) == 1


@pytest.mark.parametrize("wrong", [INVENTED, "90 days."])
def test_an_invented_or_missing_page_gets_one_second_try(play, wrong):
    model = play("alice", [LEAVE], wrong, RIGHT)
    assert model.reply == RIGHT
    draft, asked = model.seen[2][-2:]
    assert draft.content == wrong and "was not sent" in asked.content


@pytest.mark.parametrize("wrong", [INVENTED, "90 days."])
def test_after_a_second_wrong_answer_the_person_gets_the_honest_sentence(play, wrong):
    assert play("alice", [LEAVE], wrong, wrong).reply == NOT_FOUND  # and the script is played: no third try


def test_an_invented_page_without_a_search_is_not_washed_clean_by_dropping_it(play):
    assert play("alice", INVENTED, "90 days.").reply == NOT_CHECKED
    assert play("alice", NOT_FOUND, NOT_FOUND).reply == NOT_CHECKED  # nobody looked
    assert play("alice", INVENTED, [LEAVE], RIGHT).reply == RIGHT


def test_a_page_that_does_not_answer_the_question(play):
    """A search for payday returns pages that say nothing about it, so the honest sentence is the right answer."""
    model = play("alice", [PAYDAY], f"{NOT_FOUND} It is usually the 25th.")
    found = Answer.model_validate_json(model.results[0])
    assert found.status == "found" and not any("payday" in source.text.lower() for source in found.results)
    assert model.reply == NOT_FOUND and len(model.seen) == 2
    assert play("alice", [PAYDAY], "The 25th.\nSource: Payday", NOT_FOUND).reply == NOT_FOUND


def test_nothing_found_leaves_no_page_to_name(play):
    assert play("alice", [NOWHERE], "Canberra.\nSource: New Parent Leave", "Canberra.").reply == NOT_FOUND


def test_a_second_search_can_repair_the_answer(play):
    assert play("alice", [NOWHERE], RIGHT, [LEAVE], RIGHT).reply == RIGHT


def test_a_page_of_an_earlier_message_has_to_be_searched_again(play):
    play("alice", [LEAVE], RIGHT)
    assert play("alice", RIGHT, "12 weeks.").reply == NOT_CHECKED
    assert play("alice", RIGHT, [LEAVE], RIGHT).reply == RIGHT


def test_a_similar_solution_can_be_named_but_needs_no_source(play, boss_does):
    sharing = {"title": "Projector", "problem": "No picture in the meeting room", "solution": "Use HDMI 2"}
    contributions.submit("bob", **sharing, tags=[])
    boss_does(("approve_contribution", {"contribution_id": "C1"}))
    similar = ("check_similar", {"title": "Projector", "problem": "No picture in the meeting room"})
    assert play("alice", [similar], "Bob had it too.\nSource: Solution C1").reply.startswith("Bob had it too.")
    assert play("alice", [similar], "Shall I share it?").reply == "Shall I share it?"


def test_the_second_try_only_searches(play):
    model = play("alice", [LEAVE, ESCALATE], "90 days.", [ESCALATE], "90 days.")
    assert set(model.schemas) == {"search_knowledge", "check_similar"}
    assert model.seen[3][-1].content == ONLY_SEARCH
    assert len(escalations.everything()) == 1
    assert model.reply == f"{NOT_FOUND} {STAYS_DONE}"


def test_the_second_try_has_its_own_limit(play):
    model = play("alice", [LEAVE], "90 days.", [LEAVE, LEAVE, LEAVE])
    assert model.reply == NOT_FOUND and len(model.seen) == 3  # over its limit, so it is not asked again


def test_a_model_that_fails_in_the_second_try_does_not_fail_the_turn(script_model):
    script_model([LEAVE, ESCALATE], "90 days.")  # no answer is left for the second try
    assert invoke(person("alice"), "hi").text == f"{NOT_FOUND} {STAYS_DONE}"
    assert len(escalations.everything()) == 1


def test_a_search_that_is_down_is_not_a_search_that_found_nothing(play, monkeypatch, tmp_path):
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "nothing"))
    assert play("alice", [LEAVE], "I can't look it up now.").reply == f"I can't look it up now.\n\n{DOWN_NOTE}"
    assert play("alice", [LEAVE], NOT_FOUND, [LEAVE], NOT_FOUND).reply == f"{NOT_CHECKED}\n\n{DOWN_NOTE}"
    assert play("alice", "fine").reply == "fine"  # the note does not stay for the next message
    play("boss", [LEAVE, ("broadcast", {"message": "Office closed"})], "ok")
    assert DOWN_NOTE not in play("boss", text="yes A1").reply  # nor for one the model never sees


def test_a_server_that_went_away_before_the_second_try_is_told(play, monkeypatch):
    listed = [client.list_tools(), None]
    monkeypatch.setattr(client, "list_tools", lambda: listed.pop(0))
    assert play("alice", INVENTED, "90 days.").reply == f"{NOT_CHECKED}\n\n{DOWN_NOTE}"


def test_the_saved_chat_holds_what_the_person_got(play, monkeypatch):
    play("alice", [LEAVE], INVENTED, RIGHT, text="How long?")
    monkeypatch.delenv("LLM_API_KEY")  # offline: read the saved chat without another turn
    saved = run_turn(person("alice"), "offline")["messages"]
    assert [m.type for m in saved] == ["human", "ai", "tool", "ai"]
    assert saved[0].content == "How long?" and saved[-1].content == RIGHT


def test_members_and_managers_are_told_the_rule(play):
    for name, told in (("alice", True), ("boss", True), ("stranger", False)):
        assert (NOT_FOUND in str(play(name, "hi").seen[0][0].content)) is told
