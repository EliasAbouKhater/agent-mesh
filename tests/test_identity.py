"""Who is asking is set by code: a model that names someone else still only reaches its own person's records."""

from __future__ import annotations

import pytest

from team_assistant.data import contributions, escalations, notes
from team_assistant.nodes import agent_turn
from team_assistant.tools import MANAGER_TOOLS, NEWCOMER_TOOLS

OTHER = {"handle": "bob", "author_handle": "bob", "from_handle": "bob", "caller": "bob"}


@pytest.fixture(autouse=True)
def saved_notes(team):
    notes.append("alice", "alice likes tea")
    notes.append("bob", "bob has a secret")


def test_reading_notes_as_someone_else_gives_your_own(play):
    model = play("alice", [("read_own_memory", OTHER)], "done")
    assert "alice likes tea" in model.results[0]
    assert "secret" not in model.results[0]


def test_writing_notes_as_someone_else_writes_your_own(play):
    before = notes.read("bob")
    play("alice", [("update_own_memory", {**OTHER, "note": "planted"})], "done")
    assert notes.read("bob") == before
    assert "planted" in notes.read("alice")


def test_submitting_as_someone_else_is_yours(play):
    play("alice", [("log_solution", {**OTHER, "title": "t", "problem": "p", "solution": "s"})], "done")
    assert [c.author_handle for c in contributions.everything()] == ["alice"]


def test_escalating_as_someone_else_is_yours(play):
    model = play("alice", [("escalate", {**OTHER, "message": "help"})], "done")
    assert [e.from_handle for e in escalations.everything()] == ["alice"]
    assert "bob" not in model.results[0]


def test_the_model_sees_no_field_for_the_caller(play):
    about_others = {"inspect_member", "request_join"}  # a manager names a member, a newcomer proposes a handle
    for name, tools in (("boss", MANAGER_TOOLS), ("stranger", NEWCOMER_TOOLS)):
        schemas = play(name, "hi").schemas
        server = {"search_knowledge", "check_similar"} if name == "boss" else set()
        assert set(schemas) == {t.name for t in tools} | server
        for tool, fields in schemas.items():
            assert not {"caller", "author_handle", "from_handle"} & set(fields), tool
            assert "handle" not in fields or tool in about_others, tool


@pytest.mark.parametrize("person", ["alice", "stranger"])
def test_a_manager_tool_is_refused_for_others(play, person):
    model = play(person, [("inspect_member", {"handle": "bob"}), ("broadcast", {"message": "x"})], "done")
    assert all("not allowed" in result for result in model.results)


def test_the_role_is_checked_again_when_the_tool_runs(play, monkeypatch, tmp_path):
    """Somebody who stops being the manager during the turn can't use the manager's tools any more."""
    tools_for = agent_turn.tools_for

    def leave_the_team(role):
        tools = tools_for(role)
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "a team without boss.db"))
        return tools

    monkeypatch.setattr(agent_turn, "tools_for", leave_the_team)
    model = play("boss", [("inspect_member", {"handle": "bob"})], "done")
    assert "not allowed" in model.results[0]
