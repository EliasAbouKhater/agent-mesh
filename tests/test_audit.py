"""The audit log: every change, every refusal, nobody's words, and nothing in it ever changes."""

from __future__ import annotations

import sqlite3

import pytest

from team_assistant import settings
from team_assistant.citations import NOT_FOUND
from team_assistant.data import audit, contributions, joins, members, notes, outbox
from team_assistant.data.db import Refused
from tests.conftest import person

WORDS = "their private words"


def logged() -> list[tuple[str, str, str, str]]:
    return [(e.handle or e.by.sender_id, e.action, e.item_id, e.result) for e in audit.last(100)]


def rows() -> str:
    with sqlite3.connect(settings.database_path()) as db:
        return str(db.execute("SELECT * FROM audit").fetchall())


def test_every_kind_of_change_is_logged_with_its_id(team, play, boss_does):
    play("dana", [("request_join", {"handle": "dana", "display_name": WORDS, "reason": WORDS})], "ok")
    sharing = ("log_solution", {"title": WORDS, "problem": WORDS, "solution": WORDS, "tags": [WORDS]})
    play("alice", [("escalate", {"message": WORDS}), ("update_own_memory", {"note": WORDS}), sharing], "ok")
    boss_does(
        ("reject_join", {"request_id": "#j1", "reason": WORDS}),
        ("reject_contribution", {"contribution_id": "c1", "note": WORDS}), ("broadcast", {"message": WORDS}),
    )
    play("boss", [("inspect_member", {"handle": " Alice "})], "ok")
    assert logged() == [
        ("dana", "request_join", "J1", "done"),
        ("alice", "escalate", "E1", "done"),
        ("alice", "update_own_memory", "T1", "done"),
        ("alice", "log_solution", "C1", "done"),
        ("boss", "reject_join", "J1", "prepared"), ("boss", "reject_join", "J1", "done"),
        ("boss", "reject_contribution", "C1", "prepared"), ("boss", "reject_contribution", "C1", "done"),
        ("boss", "broadcast", "A3", "prepared"), ("boss", "broadcast", "A3", "done"),
        ("boss", "inspect_member", "alice", "done"),
    ]
    assert "private" not in rows()


def test_every_refusal_is_logged_without_the_models_words(team, play):
    joins.ask(person("dana"), "dana", "Dana", "")
    play("alice", [
        ("approve_join", {"request_id": "J1"}), ("inspect_member", {"handle": WORDS}), (WORDS, {"request_id": "J1"}),
        ("escalate", {"message": " "}), ("search_knowledge", {"query": WORDS, "top_k": 99}),
    ], "ok")
    play("stranger", [("request_join", {"handle": "bob", "display_name": WORDS}), ("escalate", {"message": "x"})], "ok")
    play("boss", [
        ("approve_join", {"request_id": "J7"}), ("approve_contribution", {"contribution_id": WORDS}),
        ("inspect_member", {"handle": WORDS}), ("inspect_member", {"handle": "bob", "extra": WORDS}),
    ], "ok")
    assert logged()[1:] == [
        ("alice", "approve_join", "J1", "not_allowed"), ("alice", "inspect_member", "", "not_allowed"),
        ("alice", "unknown_tool", "", "not_allowed"), ("alice", "escalate", "", "refused"),
        ("alice", "search_knowledge", "", "failed"),
        ("stranger", "request_join", "", "refused"), ("stranger", "escalate", "", "not_allowed"),
        ("boss", "approve_join", "J7", "refused"), ("boss", "approve_contribution", "", "refused"),
        ("boss", "inspect_member", "", "refused"), ("boss", "inspect_member", "bob", "done"),
    ]
    assert "private" not in rows()


def test_a_yes_that_does_nothing_is_logged(team, play):
    play("boss", [("broadcast", {"message": "Office closed"})], "ok")
    play("alice", text="yes A1")
    play("boss", text="yes A2")
    play("boss", text="yes")
    assert logged()[1:] == [
        ("alice", "confirm", "A1", "refused"), ("boss", "confirm", "A2", "refused"), ("boss", "confirm", "A1", "refused"),
    ]


def test_reading_and_talking_leave_no_entry(team, play):
    play("alice", [("read_own_memory", {}), ("search_knowledge", {"query": "How long is new parent leave?"})], NOT_FOUND)
    play("boss", [("list_pending_joins", {}), ("list_escalations", {}), ("list_audit_log", {})], "ok")
    assert logged() == []


@pytest.mark.parametrize("sql", ["UPDATE audit SET result = 'refused'", "DELETE FROM audit"])
def test_an_entry_cannot_be_changed_or_deleted(team, sql):
    notes.append("alice", "tea")
    before = rows()
    with sqlite3.connect(settings.database_path()) as db, pytest.raises(sqlite3.IntegrityError, match="only added to"):
        db.execute(sql)
    assert rows() == before


@pytest.mark.parametrize("call", [
    ("log_solution", {"title": "t", "problem": "p", "solution": "s"}), ("escalate", {"message": "m"}),
    ("update_own_memory", {"note": "n"}), ("request_join", {"handle": "dana", "display_name": "Dana"}),
    ("broadcast", {"message": "m"}), ("inspect_member", {"handle": "bob"}),
], ids=lambda call: call[0])
def test_nothing_is_done_that_cannot_be_logged(team, play, monkeypatch, call):
    notes.append("bob", "bob's own")

    def fails(*_):
        raise OSError("no room")

    monkeypatch.setattr(audit, "add", fails)
    name = {"request_join": "dana", "broadcast": "boss", "inspect_member": "boss"}.get(call[0], "alice")
    model = play(name, [call], "ok")
    assert model.results[0].startswith("Tool error") and "bob's own" not in model.results[0]
    assert contributions.everything() == joins.pending() == outbox.waiting(person("boss")) == []
    assert notes.read("alice") == "" and "Waiting for your yes" not in model.reply


def test_a_decision_that_cannot_be_logged_is_not_made(team, play, monkeypatch):
    joins.ask(person("dana"), "dana", "Dana", "")
    play("boss", [("approve_join", {"request_id": "J1"})], "ok")
    monkeypatch.setattr(audit, "insert", lambda *_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        play("boss", text="yes A1")
    assert members.by_handle("dana") is None and len(joins.pending()) == 1


def test_the_manager_lists_the_last_entries_and_a_member_cannot(team, play):
    for note in ("one", "two", "three"):
        notes.append("alice", note)
    shown = play("boss", [("list_audit_log", {"count": 2})], "ok").results[0].splitlines()
    assert [line.split()[1] for line in shown] == ["L2", "L3"]
    assert "UTC, alice (cli alice): update_own_memory T3: done" in shown[-1]
    assert play("boss", [("list_audit_log", {"count": 0})], "ok").results[0].startswith("Tool error")
    assert "list_audit_log" not in play("alice", "ok").schemas
    assert "not allowed" in play("alice", [("list_audit_log", {})], "ok").results[0]


@pytest.mark.parametrize("fields", [("free words", ""), ("escalate", "free words"), ("escalate", "E1\n")])
def test_an_entry_has_no_room_for_words(team, fields):
    with pytest.raises(Refused, match="not a valid AuditEntry"):
        audit.record(person("alice"), *fields, "done")
    assert logged() == []
