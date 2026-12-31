"""What one person sends another arrives: with the next reply, once, and only after it was really sent."""

from __future__ import annotations

import pytest

from team_assistant import cli_demo
from team_assistant.data import contributions
from tests.conftest import person

SOLUTION = {"title": "Projector", "problem": "no picture", "solution": "HDMI 2"}
DANA = {"handle": "dana", "display_name": "Dana"}


def test_a_broadcast_reaches_everyone_else_once(team, play):
    sent = play("boss", [("broadcast", {"message": "Office closed on Friday"})], "ok")
    assert "Office closed on Friday" not in sent.reply
    for name in ("alice", "bob"):
        first = play(name, "hello to you").reply
        assert first.startswith("hello to you")
        assert "Office closed on Friday" in first
        assert play(name, "again").reply == "again"
    assert play("stranger", "hi").reply == "hi"


def test_an_escalation_reaches_the_manager_and_is_not_a_contribution(team, play):
    play("alice", [("escalate", {"message": "The door code is wrong"})], "ok")
    assert play("bob", "hi").reply == "hi"
    model = play("boss", [("list_escalations", {})], "hi")
    assert "The door code is wrong" in model.reply
    assert "from alice" in model.reply
    assert "E1 from alice" in model.results[0]  # and it stays on record
    assert contributions.everything() == []


def test_an_escalation_nobody_can_receive_says_so(team, play):
    model = play("boss", [("escalate", {"message": "help"})], "ok")  # the only manager
    assert model.results[0].startswith("Refused")


@pytest.mark.parametrize(("tool", "word"), [("approve_contribution", "approved"), ("reject_contribution", "rejected")])
def test_the_author_hears_the_decision_with_its_note(team, play, tool, word):
    play("alice", [("log_solution", SOLUTION)], "ok")
    play("boss", [(tool, {"contribution_id": "C1", "note": "because of the photo"})], "ok")
    reply = play("alice", "hi").reply
    for text in ("C1", "Projector", word, "because of the photo"):
        assert text in reply
    assert play("bob", "hi").reply == "hi"


@pytest.mark.parametrize(("tool", "word"), [("approve_join", "approved"), ("reject_join", "rejected")])
def test_a_newcomer_hears_the_decision(team, play, telegram, tool, word):
    telegram(77, [("request_join", DANA)], "ok")
    play("boss", [(tool, {"request_id": "J1"})], "ok")
    assert word in telegram(77, "hi").reply
    assert telegram(77, "hi").reply == "hi"


def test_a_refused_decision_tells_nobody(team, play):
    play("alice", [("log_solution", SOLUTION)], "ok")
    play("boss", [("approve_contribution", {"contribution_id": "C1"})], "ok")
    play("alice", "hi")
    play("boss", [("reject_contribution", {"contribution_id": "C1", "note": "no"})], "ok")
    assert play("alice", "hi").reply == "hi"


def test_a_message_that_could_not_be_sent_comes_with_the_next_reply(team, play, telegram):
    telegram(77, [("request_join", DANA)], "ok")
    play("boss", [("approve_join", {"request_id": "J1"})], "ok")
    with pytest.raises(ConnectionError):
        telegram(77, "hi", offline=True)
    assert "approved" in telegram(77, "hi").reply


def test_a_failed_turn_keeps_the_message(team, play):
    play("boss", [("broadcast", {"message": "Office closed"})], "ok")
    with pytest.raises(IndexError):
        play("alice")  # the model gives no answer at all
    assert "Office closed" in play("alice", "hi").reply


def test_a_very_long_message_arrives_on_telegram_in_parts(team, play, telegram):
    telegram(77, [("request_join", DANA)], "ok")
    play("boss", [("approve_join", {"request_id": "J1"})], [("broadcast", {"message": "long " * 2000})], "ok")
    model = telegram(77, "hi")
    assert max(len(part) for part in model.parts) <= 4096
    assert "".join(model.parts).count("long") == 2000


def test_two_people_do_not_get_each_others_messages(team, play):
    play("alice", [("log_solution", SOLUTION)], "ok")
    play("bob", [("log_solution", {**SOLUTION, "title": "Printer"})], "ok")
    play("boss", [("approve_contribution", {"contribution_id": "C2"})], "ok")
    assert play("alice", "hi").reply == "hi"
    assert "Printer" in play("bob", "hi").reply


def test_the_command_line_shows_a_message_once(team, play, script_model, capsys):
    play("boss", [("broadcast", {"message": "Office closed"})], "ok")
    script_model("first", "second")
    cli_demo.answer(person("alice"), "hi")
    assert "Office closed" in capsys.readouterr().out
    cli_demo.answer(person("alice"), "hi")
    assert capsys.readouterr().out == "second\n"
