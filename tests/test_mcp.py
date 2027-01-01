"""The knowledge tools behind their MCP server: found over the real protocol, honest when it is down."""

from __future__ import annotations

import pytest
from fastmcp.client.transports import StdioTransport

from team_assistant.data import contributions
from team_assistant.knowledge import index
from team_assistant.tools import client
from team_assistant.tools.answer import Answer
from tests.conftest import decided

REAL_SERVER = client.server  # conftest replaces it with the in-process one
PARENTS = {"query": "How long is new parent leave?"}
PROJECTOR = {"title": "Projector", "problem": "No picture in the meeting room"}
SUBMIT = ("log_solution", {**PROJECTOR, "solution": "Use HDMI 2"})
EVERY_SEARCH = [("search_knowledge", PARENTS), ("check_similar", PROJECTOR), SUBMIT]


def stopped():
    """A server that does not run."""
    return StdioTransport("python-that-is-not-there", [], keep_alive=False)


def test_a_client_lists_and_calls_both_tools(team, monkeypatch):
    monkeypatch.setattr(client, "server", REAL_SERVER)
    decided(contributions, contributions.submit("alice", **PROJECTOR, solution="Use HDMI 2", tags=[]).id, approve=True)
    index.build()
    listed = client.list_tools()
    assert listed is not None
    assert sorted(t["function"]["name"] for t in listed) == ["check_similar", "search_knowledge"]
    parents = client.call("search_knowledge", PARENTS)
    assert (parents.status, parents.results[0].page) == ("found", "New Parent Leave")
    similar = client.call("check_similar", PROJECTOR)
    assert (similar.status, similar.results[0].page) == ("found", "Solution C1")
    nothing = client.call("search_knowledge", {"query": "What is the capital of Australia?"})
    assert (nothing.status, nothing.results) == ("not_found", [])


def test_an_answer_behind_pieces_that_only_sound_closer_is_still_returned():
    """Seen with the real model: five pieces about meetings in general hid the one that says how long this one is."""
    answer = client.call("search_knowledge", {"query": "How long does a one on one meeting last at minimum?"})
    assert any(r.page == "One on Ones" and "at least thirty minutes" in r.text for r in answer.results)


@pytest.mark.parametrize("name,arguments", [("search_knowledge", PARENTS), ("check_similar", PROJECTOR)])
def test_without_an_index_the_server_says_unavailable(tmp_path, monkeypatch, name, arguments):
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "nothing"))
    assert client.call(name, arguments).status == "unavailable"


def test_a_stopped_server_is_unavailable_and_lists_nothing(monkeypatch):
    monkeypatch.setattr(client, "server", stopped)
    assert client.list_tools() is None
    assert client.call("search_knowledge", PARENTS).status == "unavailable"


def test_with_the_server_stopped_the_assistant_says_so_and_submits_nothing(team, play, monkeypatch):
    monkeypatch.setattr(client, "server", stopped)
    model = play("alice", EVERY_SEARCH, "done")
    assert [Answer.model_validate_json(r).status for r in model.results[:2]] == ["unavailable"] * 2
    assert model.results[2].startswith("Refused") and "down" in model.results[2]
    assert contributions.everything() == []
    assert "search is down" in str(model.seen[0][0].content)
    assert model.reply.count("search is down") == 1  # said once, however many calls it stopped


def test_without_an_index_nothing_is_submitted_and_the_reply_says_why(team, play, tmp_path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "nothing"))
    model = play("alice", [SUBMIT], "done")
    assert contributions.everything() == []
    assert "search is down" in model.reply


def test_a_working_search_adds_no_note(team, play):
    model = play("alice", EVERY_SEARCH, "Shared.\nSource: New Parent Leave")
    assert model.reply == "Shared.\nSource: New Parent Leave"
    assert [c.id for c in contributions.everything()] == ["C1"]


def test_a_wrong_call_is_not_a_search_that_is_down(team, play):
    model = play("alice", [("search_knowledge", {"query": "leave", "top_k": 99})], "done")
    assert model.results[0].startswith("Tool error")
    assert model.reply == "done"


def test_a_newcomer_is_not_offered_the_search_and_can_not_call_it(play):
    model = play("eve", [("search_knowledge", PARENTS)], "done")
    assert list(model.schemas) == ["request_join"]
    assert "not allowed" in model.results[0]


def test_a_member_is_offered_the_tools_the_server_lists(team, play):
    model = play("alice", "done")
    assert {"search_knowledge", "check_similar", "log_solution"} <= set(model.schemas)
