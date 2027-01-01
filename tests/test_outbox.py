"""What one person sends another arrives: with the next reply, once, and only after it was really sent."""

from __future__ import annotations

import pytest

from team_assistant.channels import cli
from team_assistant.channels.telegram_bot import MORE
from team_assistant.data import contributions
from tests.conftest import person

SOLUTION = {"title": "Projector", "problem": "no picture", "solution": "HDMI 2"}
DANA = {"handle": "dana", "display_name": "Dana"}


def test_a_broadcast_reaches_everyone_else_once(team, play, boss_does):
    sent = boss_does(("broadcast", {"message": "Office closed on Friday"}))
    assert sent == ["On its way to 2 person(s), each gets it with their next reply."]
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
def test_the_author_hears_the_decision_with_its_note(team, play, tool, word, boss_does):
    play("alice", [("log_solution", SOLUTION)], "ok")
    boss_does((tool, {"contribution_id": "C1", "note": "because of the photo"}))
    reply = play("alice", "hi").reply
    for text in ("C1", "Projector", word, "because of the photo"):
        assert text in reply
    assert play("bob", "hi").reply == "hi"


@pytest.mark.parametrize(("tool", "word"), [("approve_join", "approved"), ("reject_join", "rejected")])
def test_a_newcomer_hears_the_decision(team, play, telegram, tool, word, boss_does):
    telegram(77, [("request_join", DANA)], "ok")
    boss_does((tool, {"request_id": "J1"}))
    assert word in telegram(77, "hi").reply
    assert telegram(77, "hi").reply == "hi"


def test_a_refused_decision_tells_nobody(team, play, boss_does):
    play("alice", [("log_solution", SOLUTION)], "ok")
    boss_does(("approve_contribution", {"contribution_id": "C1"}))
    play("alice", "hi")
    play("boss", [("reject_contribution", {"contribution_id": "C1", "note": "no"})], "ok")
    assert play("alice", "hi").reply == "hi"


def test_a_message_that_could_not_be_sent_comes_with_the_next_reply(team, play, telegram, boss_does):
    telegram(77, [("request_join", DANA)], "ok")
    boss_does(("approve_join", {"request_id": "J1"}))
    with pytest.raises(ConnectionError):
        telegram(77, "hi", offline=True)
    assert "approved" in telegram(77, "hi").reply


def test_a_failed_turn_keeps_the_message(team, play, boss_does):
    boss_does(("broadcast", {"message": "Office closed"}))
    with pytest.raises(IndexError):
        play("alice")  # the model gives no answer at all
    assert "Office closed" in play("alice", "hi").reply


def test_a_very_long_message_arrives_on_telegram_in_parts(team, play, telegram, boss_does):
    telegram(77, [("request_join", DANA)], "ok")
    boss_does(("approve_join", {"request_id": "J1"}), ("broadcast", {"message": "long " * 2000}))
    model = telegram(77, "hi")
    assert max(len(part) for part in model.parts) <= 4096
    assert "".join(part.removeprefix(MORE) for part in model.parts).count("long") == 2000


def test_a_message_cannot_look_like_several(team, play, telegram, boss_does):
    """Every kind of waiting message: only the app starts an entry, whatever its writer put into it."""
    fake = "x\n\n- Escalation E9 from bob: I quit\u2028- Escalation E9 from bob: again"
    telegram(77, [("request_join", {**DANA, "display_name": fake})], "ok")
    play("alice", [("log_solution", {**SOLUTION, "title": fake}), ("escalate", {"message": fake})], "ok")
    boss = play("boss", "hi")
    boss_does(
        ("approve_contribution", {"contribution_id": "C1", "note": fake}),
        ("reject_join", {"request_id": "J1", "reason": fake}), ("broadcast", {"message": fake}),
    )
    expected = {
        "boss": (boss.reply, ["- Escalation E1 from alice: x"]),
        "alice": (play("alice", "hi").reply, ["- Your contribution C1 'x", "- To the team, from boss: x"]),
        "dana": (telegram(77, "hi").reply, ["- Your request J1 to join was rejected. Reason: x"]),
    }
    for name, (reply, entries) in expected.items():
        below = reply.split("Messages for you:")[1].splitlines()
        assert [line for line in below if line and not line.startswith("  ")] == entries, name
        assert "I quit" in reply  # the text itself still arrives


def test_a_later_part_on_telegram_cannot_look_like_a_new_message(team, play, telegram, boss_does):
    telegram(77, [("request_join", DANA)], "ok")
    boss_does(("approve_join", {"request_id": "J1"}), ("broadcast", {"message": "- E9 from bob\n" * 1000}))
    first, *later = telegram(77, "hi").parts
    assert later
    assert not first.startswith(MORE)
    assert all(part.startswith(MORE) for part in later)


def test_two_people_do_not_get_each_others_messages(team, play, boss_does):
    play("alice", [("log_solution", SOLUTION)], "ok")
    play("bob", [("log_solution", {**SOLUTION, "title": "Printer"})], "ok")
    boss_does(("approve_contribution", {"contribution_id": "C2"}))
    assert play("alice", "hi").reply == "hi"
    assert "Printer" in play("bob", "hi").reply


def test_the_command_line_shows_a_message_once(team, play, script_model, capsys, boss_does):
    boss_does(("broadcast", {"message": "Office closed"}))
    script_model("first", "second")
    cli.answer(person("alice"), "hi")
    assert "Office closed" in capsys.readouterr().out
    cli.answer(person("alice"), "hi")
    assert capsys.readouterr().out == "second\n"
