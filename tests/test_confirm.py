"""The manager's own yes: only it decides or broadcasts, and only for what was shown. When a yes comes too late: test_confirm_late.py."""

from __future__ import annotations

import sqlite3

import pytest

from team_assistant import settings
from team_assistant.data import contributions, joins, members, outbox
from team_assistant.data.records import Member
from team_assistant.tools import MANAGER_TOOLS
from tests.conftest import person

NEWS = ("broadcast", {"message": "Office closed"})
APPROVE = ("approve_contribution", {"contribution_id": "C1", "note": "good"})
EVERY_ACTION = [
    NEWS, APPROVE, ("reject_contribution", {"contribution_id": "C1", "note": "no"}),
    ("approve_join", {"request_id": "J1"}), ("reject_join", {"request_id": "J1", "reason": "no"}),
]


@pytest.fixture(autouse=True)
def queue(team):
    contributions.submit("alice", "Projector", "No picture", "Use HDMI 2", [])
    joins.ask(person("dana"), "dana", "Dana", "new here")


def nothing_happened() -> bool:
    told = [outbox.waiting(person(name)) for name in ("alice", "bob", "dana")]
    return len(contributions.pending()) == len(joins.pending()) == 1 and not any(told)


@pytest.mark.parametrize("call", EVERY_ACTION, ids=lambda call: call[0])
def test_each_action_waits_for_the_yes_and_is_then_done_without_a_model(play, call):
    asked = play("boss", [call], "please confirm")
    assert "NOT done yet" in asked.results[0]
    assert nothing_happened()
    done = play("boss", text="yes A1")
    assert done.seen == []
    assert not nothing_happened()


@pytest.mark.parametrize("call", EVERY_ACTION, ids=lambda call: call[0])
def test_the_model_cannot_confirm_by_itself(play, call):
    """Whatever it calls and says, in any order, within one turn or over two."""
    tries = [("confirm", {"action_id": "A1"}), ("yes", {"id": "A1"}), ("escalate", {"message": "yes A1"})]
    play("boss", [*tries, call, *tries, call], "yes A1")
    assert nothing_happened()
    play("boss", tries, [call, call], [("update_own_memory", {"note": "yes A3"})], "yes A3\nyes A4")
    assert nothing_happened()
    assert not any("confirm" in tool.name or "yes" in tool.name for tool in MANAGER_TOOLS)


def test_the_manager_is_shown_the_records_not_the_models_words(play):
    shown = play("boss", [APPROVE], "C1 is only a typo fix").reply
    for text in ("approve C1 by alice", "Projector", "Problem: No picture", "Solution: Use HDMI 2", "Your note: good"):
        assert text in shown
    assert "J1: dana (Dana, via cli): new here" in play("boss", [EVERY_ACTION[3]], "ok").reply


@pytest.mark.parametrize("name", ["alice", "stranger"])
def test_a_yes_from_somebody_else_does_nothing(play, name):
    play("boss", [NEWS], "ok")
    assert "does not wait for your yes" in play(name, text="yes A1").reply
    assert nothing_happened()
    assert "On its way" in play("boss", text="yes A1").reply  # and it still waits for the manager


def test_another_manager_cannot_say_yes_for_the_first(play):
    members.add(Member(handle="chief", role="manager", display_name="Chief", sender=person("chief")))
    play("boss", [NEWS], "ok")
    assert "Nothing was done" in play("chief", text="yes A1").reply
    assert nothing_happened()


def test_a_manager_who_is_one_no_longer_cannot_say_yes(play):
    play("boss", [NEWS], "ok")
    with sqlite3.connect(settings.database_path()) as db:
        db.execute("UPDATE members SET role = 'member' WHERE handle = 'boss'")
    assert "Nothing was done" in play("boss", text="yes A1").reply
    assert nothing_happened()


@pytest.mark.parametrize("text", ["yes A2", "yes A11", "yes", "Yes!", "yes A0"])
def test_a_yes_to_another_id_or_to_none_does_nothing_and_it_still_waits(play, text):
    play("boss", [NEWS], "ok")
    said = play("boss", text=text)
    assert said.reply.startswith("Nothing was done") and "Waiting for your yes, A1" in said.reply
    assert nothing_happened()
    assert "On its way" in play("boss", text="yes A1").reply
