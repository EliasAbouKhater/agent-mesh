"""The audit log while the knowledge search is up, down, or gone in the middle of a message."""

from __future__ import annotations

import pytest

from team_assistant.data import joins
from team_assistant.tools import SEARCH_NAMES, client
from tests.conftest import person
from tests.test_audit import WORDS, logged, rows
from tests.test_mcp import stopped


def search_server(monkeypatch, state: str) -> None:
    """Up, down all the time, or gone right after it listed its tools."""
    listed = client.list_tools()
    assert listed
    if state != "up":
        monkeypatch.setattr(client, "server", stopped)
    if state == "gone":
        monkeypatch.setattr(client, "list_tools", lambda: listed)


@pytest.mark.parametrize("state", ["up", "down", "gone"])
def test_every_refusal_is_logged_without_the_models_words(team, play, monkeypatch, state):
    search_server(monkeypatch, state)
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


@pytest.mark.parametrize("state", ["down", "gone"])
def test_a_search_that_could_not_run_is_logged_as_failed(team, play, monkeypatch, state):
    search_server(monkeypatch, state)
    searches = [("search_knowledge", {"query": WORDS}), ("check_similar", {"title": WORDS, "problem": WORDS})]
    model = play("alice", searches, "ok")
    assert all('"unavailable"' in result for result in model.results) and len(model.results) == 2
    assert logged() == [("alice", "search_knowledge", "", "failed"), ("alice", "check_similar", "", "failed")]
    assert "private" not in rows()


def test_a_server_that_comes_back_does_not_turn_a_refusal_into_a_failure(team, play, monkeypatch):
    monkeypatch.setattr(client, "list_tools", lambda: None)
    model = play("alice", [("approve_join", {"request_id": "J1"}), ("made_up", {})], "ok")
    assert all("not allowed" in result for result in model.results) and len(model.results) == 2
    assert logged() == [("alice", "approve_join", "J1", "not_allowed"), ("alice", "unknown_tool", "", "not_allowed")]


@pytest.mark.parametrize("state", ["up", "down", "gone"])
def test_a_refused_call_is_told_as_refused_whatever_the_search_does(team, play, monkeypatch, state):
    search_server(monkeypatch, state)
    model = play("alice", [("approve_join", {"request_id": "J1"}), ("inspect_member", {"handle": "bob"})], "ok")
    assert all("not allowed" in result for result in model.results) and len(model.results) == 2
    # Down from the start is told once by the turn itself; a refused call never adds a note about the search.
    assert ("search is down" in model.reply) == (state == "down")


def test_the_names_kept_for_a_server_that_is_down_are_the_ones_it_lists():
    assert {tool["function"]["name"] for tool in client.list_tools() or []} == SEARCH_NAMES
