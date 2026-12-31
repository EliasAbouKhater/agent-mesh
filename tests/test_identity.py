"""Who is asking is set by code: a model that names someone else still only reaches its own person's records."""

from __future__ import annotations

import pytest

from team_assistant import memory, store
from team_assistant.state import Membership
from team_assistant.tools import MANAGER_TOOLS, PUBLIC_TOOLS

OTHER = {"handle": "bob", "author_handle": "bob", "from_handle": "bob", "caller": "bob"}


@pytest.fixture(autouse=True)
def team():
    for handle, role in (("boss", "manager"), ("alice", "member"), ("bob", "member")):
        store.upsert_member(Membership(handle=handle, role=role, display_name=handle.title()))
    memory.append("alice", "alice likes tea")
    memory.append("bob", "bob has a secret")


def test_reading_notes_as_someone_else_gives_your_own(play):
    model = play("alice", [("read_own_memory", OTHER)], "done")
    assert "alice likes tea" in model.results[0]
    assert "secret" not in model.results[0]


def test_writing_notes_as_someone_else_writes_your_own(play):
    before = memory.read("bob")
    play("alice", [("update_own_memory", {**OTHER, "note": "planted"})], "done")
    assert memory.read("bob") == before
    assert "planted" in memory.read("alice")


def test_submitting_as_someone_else_is_yours(play):
    play("alice", [("log_solution", {**OTHER, "title": "t", "problem": "p", "solution": "s"})], "done")
    assert [c.author_handle for c in store.list_contributions()] == ["alice"]


def test_escalating_as_someone_else_is_yours(play):
    model = play("alice", [("escalate", {**OTHER, "message": "help"})], "done")
    assert [c.author_handle for c in store.list_contributions()] == ["alice"]
    assert "bob" not in model.results[0]


def test_the_model_sees_no_field_for_the_caller(play):
    about_others = {"inspect_member", "approve_join", "reject_join"}  # the manager names somebody else here
    for person, tools in (("boss", MANAGER_TOOLS), ("stranger", PUBLIC_TOOLS)):
        schemas = play(person, "hi").schemas
        assert set(schemas) == {t.name for t in tools}
        for name, fields in schemas.items():
            assert not {"caller", "author_handle", "from_handle"} & set(fields), name
            if name not in about_others and name != "request_join":  # a newcomer proposes a handle
                assert "handle" not in fields, name


@pytest.mark.parametrize("person", ["alice", "stranger"])
def test_a_manager_tool_is_refused_for_others(play, person):
    model = play(person, [("inspect_member", {"handle": "bob"}), ("broadcast", {"message": "x"})], "done")
    assert all("not allowed" in result for result in model.results)


def test_the_role_is_checked_again_when_the_tool_runs(play, monkeypatch):
    """Somebody who stops being the manager during the turn can't use the manager's tools any more."""
    from team_assistant.nodes import agent_turn

    tools_for = agent_turn.tools_for

    def demote_then_list(role):
        tools = tools_for(role)
        store.upsert_member(Membership(handle="boss", role="member", display_name="Boss"))
        return tools

    monkeypatch.setattr(agent_turn, "tools_for", demote_then_list)
    model = play("boss", [("inspect_member", {"handle": "bob"})], "done")
    assert "not allowed" in model.results[0]
