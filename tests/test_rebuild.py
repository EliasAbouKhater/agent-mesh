"""A rebuild of the live index: nothing approved is lost, and a failed one is never passed off as "nothing there"."""

from __future__ import annotations

import pytest
from chromadb.api.models.Collection import Collection

from team_assistant.data import contributions
from team_assistant.knowledge import index, search, store
from tests.conftest import decided
from tests.test_knowledge import content


def approve(title: str) -> None:
    """A solution the manager approves and the app indexes."""
    submitted = contributions.submit("alice", title, "No picture", "Use HDMI 2", [])
    index.add_solution(decided(contributions, submitted.id, approve=True))


def failing_writes(monkeypatch) -> None:
    """Every write to the solutions collection fails."""
    for method in ("add", "upsert"):
        real = getattr(Collection, method)

        def write(self, *args, _real=real, **kwargs):
            if self.name == store.SOLUTIONS:
                raise OSError("disk full")
            return _real(self, *args, **kwargs)

        monkeypatch.setattr(Collection, method, write)


def test_a_solution_approved_during_a_rebuild_is_not_lost(team, monkeypatch):
    approve("Projector")
    real, meanwhile = store.embed, ["Printer"]

    def embed(texts):
        if meanwhile and "Problem:" in texts[0]:  # the rebuild has read the solutions and makes their vectors
            approve(meanwhile.pop())
        return real(texts)

    monkeypatch.setattr(store, "embed", embed)
    index.build()
    assert meanwhile == []
    assert sorted(content(store.SOLUTIONS)) == ["C1", "C2"]


def test_a_solution_approved_right_after_the_rebuild_read_them_is_not_taken_for_stale(team, monkeypatch):
    approve("Projector")
    real, meanwhile = contributions.everything, ["Printer"]

    def everything():
        read = real()
        if meanwhile:
            approve(meanwhile.pop())
        return read

    monkeypatch.setattr(contributions, "everything", everything)
    index.build()
    assert meanwhile == []
    assert sorted(content(store.SOLUTIONS)) == ["C1", "C2"]


def test_a_rebuild_whose_write_fails_keeps_the_old_solutions(team, monkeypatch):
    approve("Projector")
    before = content(store.SOLUTIONS)
    failing_writes(monkeypatch)
    with pytest.raises(OSError):
        index.build()
    assert content(store.SOLUTIONS) == before


def test_a_first_build_whose_write_fails_is_not_a_no_match(team, tmp_path, monkeypatch):
    decided(contributions, contributions.submit("alice", "Projector", "No picture", "Use HDMI 2", []).id, approve=True)
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "first"))
    failing_writes(monkeypatch)
    with pytest.raises(OSError):
        index.build()
    with pytest.raises(store.Unavailable):
        search.nearest(store.SOLUTIONS, "projector", 3)


def test_a_rebuild_drops_what_the_source_no_longer_has(team):
    for name in (store.HANDBOOK, store.SOLUTIONS):
        store.collection(name).upsert(ids=["gone"], documents=["old"], embeddings=store.embed(["old"]))
    index.build()
    assert "gone" not in content(store.HANDBOOK)
    assert content(store.SOLUTIONS) == {}
