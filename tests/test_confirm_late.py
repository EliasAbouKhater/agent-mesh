"""A yes that comes too late: after the time, after something else, or after the item changed, it does nothing."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest

from team_assistant import settings
from team_assistant.data import actions, contributions, members, outbox
from team_assistant.data.records import Member
from tests.conftest import decided, person
from tests.test_confirm import APPROVE, EVERY_ACTION, NEWS, nothing_happened, queue  # noqa: F401


def set_age(minutes: float, monkeypatch) -> None:
    """Let the clock of the check run ahead by this much."""
    real = actions.now
    monkeypatch.setattr(actions, "now", lambda: real() + timedelta(minutes=minutes))


@pytest.mark.parametrize(("minutes", "done"), [(9.9, True), (10, False), (600, False), (-5, False)])
def test_a_late_yes_does_nothing(play, monkeypatch, minutes, done):
    play("boss", [NEWS], "ok")
    set_age(minutes, monkeypatch)
    reply = play("boss", text="yes A1").reply
    assert nothing_happened() is not done
    assert done or "older than 10 minutes" in reply
    assert "Waiting for your yes" not in reply


def test_preparing_something_else_drops_the_first(play):
    shown = play("boss", [NEWS, APPROVE], "ok").reply
    assert "yes, A2" in shown and "yes, A1" not in shown
    assert "does not wait" in play("boss", text="yes A1").reply
    assert nothing_happened()
    play("boss", text="yes A2")
    assert contributions.everything()[0].status == "approved"
    assert "does not wait" in play("boss", text="yes A1").reply  # nor does it come back once A2 is done
    assert outbox.waiting(person("bob")) == []


@pytest.mark.parametrize("text", ["what else is there?", "no", "yes A1 but change the day", "don't: yes A1"])
def test_any_other_message_goes_to_the_assistant_and_drops_it(play, text):
    play("boss", [NEWS], "ok")
    assert play("boss", "sure", text=text).reply == "sure"
    assert "does not wait" in play("boss", text="yes A1").reply
    assert nothing_happened()


def test_a_second_yes_does_nothing_more(play):
    play("boss", [NEWS], "ok")
    play("boss", text="yes A1")
    assert "does not wait" in play("boss", text="yes A1").reply
    assert len(outbox.waiting(person("bob"))) == 1


@pytest.mark.parametrize(("column", "value"), [("title", "x"), ("problem", "x"), ("solution", "x"), ("tags", '["x"]')])
def test_an_item_that_changed_after_it_was_shown_is_not_decided(play, column, value):
    play("boss", [APPROVE], "ok")
    with sqlite3.connect(settings.database_path()) as db:
        db.execute(f"UPDATE contributions SET {column} = ?", (value,))
    reply = play("boss", text="yes A1").reply
    assert "C1 changed after it was shown" in reply and "Waiting for your yes" not in reply
    assert nothing_happened()
    assert "does not wait" in play("boss", text="yes A1").reply


def test_an_item_decided_meanwhile_is_not_decided_again(play):
    play("boss", [APPROVE], "ok")
    decided(contributions, "C1", approve=False, note="by another manager")
    assert "C1 was already rejected" in play("boss", text="yes A1").reply
    assert contributions.everything()[0].manager_note == "by another manager"


def test_a_refused_decision_leaves_nothing_behind(play):
    """The handle was taken meanwhile: the request still waits, the action does not."""
    play("boss", [EVERY_ACTION[3]], "ok")
    members.add(Member(handle="dana", role="member", display_name="Other", sender=person("other")))
    assert "taken" in play("boss", text="yes A1").reply
    assert nothing_happened()
    assert actions.waiting(person("boss")) is None


def test_the_saved_chat_tells_the_model_what_was_done(play):
    play("boss", [APPROVE], "ok")
    play("boss", text="yes A1")
    seen = [str(m.content) for m in play("boss", "fine").seen[0]]
    assert seen[-3:] == ["yes A1", "A1 was done.", "hello"]
