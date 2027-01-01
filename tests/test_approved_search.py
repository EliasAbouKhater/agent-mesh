"""What the manager decides is what the search finds: an approved solution at once, a rejected one never."""

from __future__ import annotations

import pytest

from team_assistant.data import contributions
from team_assistant.knowledge import index, store
from team_assistant.tools import client

REAL_SERVER = client.server  # conftest replaces it with the in-process one
PROJECTOR = {"title": "Projector", "problem": "No picture in the meeting room"}
SOLUTION = {**PROJECTOR, "solution": "Use HDMI 2", "tags": []}
NOTE = "Note: C1 is approved but not searchable yet. Run `python -m team_assistant.knowledge` to add it."
APPROVE = [("approve_contribution", {"contribution_id": "C1", "note": "good"})]


@pytest.fixture
def waiting(team):
    """One solution of a member, waiting for the manager."""
    contributions.submit("alice", **SOLUTION)


def found() -> list[str]:
    """The solutions a search finds, asked of a real server process, as the app does it."""
    return [source.page for source in client.call("check_similar", PROJECTOR).results]


def test_an_approved_solution_is_found_right_after_the_decision(waiting, play, monkeypatch):
    monkeypatch.setattr(client, "server", REAL_SERVER)
    assert found() == []
    model = play("boss", APPROVE, "done")
    assert model.reply.startswith("done") and "not searchable" not in model.reply
    assert found() == ["Solution C1"]


def test_a_rejected_solution_is_never_found(waiting, play, monkeypatch):
    monkeypatch.setattr(client, "server", REAL_SERVER)
    play("boss", [("reject_contribution", {"contribution_id": "C1", "note": "no"})], "done")
    assert found() == []
    index.build()
    assert found() == []


@pytest.mark.parametrize("broken", ["model", "no index"])
def test_when_indexing_fails_the_decision_stands_and_a_rebuild_adds_it(
    waiting, play, monkeypatch, tmp_path, broken
):
    def fails(_texts):
        raise OSError("no model")

    with monkeypatch.context() as patch:
        if broken == "model":
            patch.setattr(store, "embed", fails)
        else:
            patch.setenv("KNOWLEDGE_PATH", str(tmp_path / "nothing"))
        model = play("boss", APPROVE, "done")
    assert contributions.everything()[0].status == "approved"
    assert model.reply.startswith(f"done\n\n{NOTE}")  # the model did not say it, the app did
    assert NOTE in model.results[0]
    assert found() == []
    index.build()
    assert found() == ["Solution C1"]
