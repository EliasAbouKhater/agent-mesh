"""Joining: a newcomer asks, the manager decides by ID, and the person who asked is the one who gets in."""

from __future__ import annotations

import pytest

from team_assistant.data import joins, members
from team_assistant.tools import MEMBER_TOOLS
from tests.conftest import person

DANA = {"handle": "dana", "display_name": "Dana", "reason": "new colleague"}
MEMBER_NAMES = {tool.name for tool in MEMBER_TOOLS} | {"search_knowledge", "check_similar"}  # the last from the server


def test_telegram_user_asks_is_approved_and_is_a_member(team, play, telegram):
    assert set(telegram(77, [("request_join", DANA)], "ok").schemas) == {"request_join"}
    shown = play("boss", [("list_pending_joins", {})], "ok").results[0]
    assert "- J1: dana (Dana, via telegram): new colleague" in shown
    play("boss", [("approve_join", {"request_id": "J1"})], "ok")
    assert set(telegram(77, "hi").schemas) == MEMBER_NAMES
    assert set(telegram(78, "hi").schemas) == {"request_join"}  # another Telegram user is still a newcomer
    assert set(play("77", "hi").schemas) == {"request_join"}  # the same ID on another channel too


def test_the_model_cannot_name_the_sender(team, telegram):
    telegram(77, [("request_join", {**DANA, "sender": {"channel": "cli", "sender_id": "boss"}, "caller": "boss"})], "ok")
    assert joins.pending()[0].sender.model_dump() == {"channel": "telegram", "sender_id": "77"}


@pytest.mark.parametrize("handle", ["alice", "Alice", " ALICE ", "boss", "../boss", "a", "", "über", "alice\n"])
def test_a_taken_or_bad_handle_is_refused(team, telegram, handle):
    model = telegram(77, [("request_join", {**DANA, "handle": handle})], "ok")
    assert model.results[0].startswith("Refused")
    assert joins.pending() == []


def test_one_open_request_per_person_and_per_handle(team, telegram):
    telegram(77, [("request_join", DANA)], "ok")
    again = telegram(77, [("request_join", {**DANA, "handle": "dana2"})], "ok")
    same_handle = telegram(78, [("request_join", DANA)], "ok")
    assert "already waiting" in again.results[0]
    assert "taken" in same_handle.results[0]
    assert len(joins.pending()) == 1


def test_a_decided_request_cannot_be_decided_again(team, play, telegram):
    telegram(77, [("request_join", DANA)], "ok")
    model = play(
        "boss",
        [("reject_join", {"request_id": "J1"})],
        [("approve_join", {"request_id": "J1"}), ("approve_join", {"request_id": "J9"})],
        "ok",
    )
    assert "J1 was already rejected" in model.results[1]
    assert "there is no J9" in model.results[2]
    assert members.by_handle("dana") is None


def test_the_id_shown_decides_that_request_after_others_were_decided(team, play, telegram):
    for user_id, handle in ((77, "dana"), (78, "erin"), (79, "finn")):
        telegram(user_id, [("request_join", {**DANA, "handle": handle})], "ok")
    play("boss", [("reject_join", {"request_id": "J1"})], "ok")
    assert "- J3: finn" in play("boss", [("list_pending_joins", {})], "ok").results[0]
    play("boss", [("approve_join", {"request_id": "J3"})], "ok")
    assert members.by_handle("finn")
    assert [r.handle for r in joins.pending()] == ["erin"]


def test_a_handle_taken_after_the_request_blocks_the_approval_and_changes_nothing(team, play, telegram):
    telegram(77, [("request_join", DANA)], "ok")
    members.add(members.by_handle("bob").model_copy(update={"handle": "dana", "sender": person("other dana")}))
    model = play("boss", [("approve_join", {"request_id": "J1"})], "ok")
    assert "taken" in model.results[0]
    assert [r.id for r in joins.pending()] == ["J1"]
    assert members.by_handle("dana").sender == person("other dana")
