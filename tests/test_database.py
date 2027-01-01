"""The database: a broken record is refused and leaves nothing, and of two writers on one item only one wins."""

from __future__ import annotations

import sqlite3
import threading

import pytest

from team_assistant import settings
from team_assistant.data import contributions, escalations, joins, members, notes, outbox
from team_assistant.data.db import Refused
from team_assistant.data.records import Member
from tests.conftest import decided, person

TABLES = ("members", "join_requests", "contributions", "escalations", "notes", "outbox", "actions", "audit")


def everything_stored() -> list[list[tuple]]:
    with sqlite3.connect(settings.database_path()) as db:
        return [db.execute(f"SELECT * FROM {table}").fetchall() for table in TABLES]


def unchecked(handle: str) -> Member:
    """A member object that skipped its rules."""
    return Member.model_construct(handle=handle, role="member", display_name="X", sender=person("x"))


@pytest.mark.parametrize(("write", "reason"), [
    (lambda: members.add(unchecked("../x")), "handle"),
    (lambda: joins.ask(person("eve"), "eve", "  ", ""), "display_name"),
    (lambda: contributions.submit("alice", "", "p", "s", []), "title"),
    (lambda: contributions.submit("Not A Handle", "t", "p", "s", []), "author_handle"),
    (lambda: escalations.send("alice", " "), "message"),
    (lambda: notes.append("alice", "x" * 1001), "text"),
])
def test_a_broken_record_is_refused_with_its_reason(team, write, reason):
    before = everything_stored()
    with pytest.raises(Refused, match=reason):
        write()
    assert everything_stored() == before


def test_the_model_is_told_why(team, play):
    model = play("alice", [("log_solution", {"title": " ", "problem": "p", "solution": "s"})], "ok")
    assert model.results[0].startswith("Refused, nothing was changed: not a valid Contribution (title")


def test_a_broken_stored_row_is_not_passed_on(team):
    with sqlite3.connect(settings.database_path()) as db:
        db.execute("UPDATE members SET role = 'owner' WHERE handle = 'alice'")
    with pytest.raises(Refused, match="role"):
        members.by_handle("alice")


def test_an_id_is_never_used_again(team):
    first = contributions.submit("alice", "t", "p", "s", [])
    with sqlite3.connect(settings.database_path()) as db:
        db.execute("DELETE FROM contributions")
    assert contributions.submit("alice", "t", "p", "s", []).id != first.id


def contribution() -> str:
    return contributions.submit("alice", "t", "p", "s", []).id


def join() -> str:
    return joins.ask(person("eve"), "eve", "Eve", "").id


@pytest.mark.parametrize(("module", "make"), [(contributions, contribution), (joins, join)])
def test_two_writers_on_one_item_one_wins(team, monkeypatch, module, make):
    """The first is held just before it commits; the second must wait for it and then be refused."""
    item = make()
    holding, go_on = threading.Event(), threading.Event()
    put = outbox.put

    def slow_put(*args):
        put(*args)
        holding.set()
        assert go_on.wait(5)

    monkeypatch.setattr(outbox, "put", slow_put)
    outcomes: dict[str, str] = {}

    def decide(name: str, approve: bool) -> None:
        try:
            outcomes[name] = decided(module, item, approve).status
        except Exception as error:
            outcomes[name] = f"{type(error).__name__}: {error}"

    first = threading.Thread(target=decide, args=("first", True))
    second = threading.Thread(target=decide, args=("second", False))
    first.start()
    assert holding.wait(5)
    second.start()
    second.join(0.5)
    assert second.is_alive(), "the second writer did not wait"
    go_on.set()
    first.join(5)
    second.join(5)
    assert outcomes == {"first": "approved", "second": f"Refused: {item} was already approved"}
