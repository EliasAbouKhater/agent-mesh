"""The index over the handbook: whole pieces, the same every time, the right page or nothing."""

from __future__ import annotations

import pytest

from team_assistant.data import contributions
from team_assistant.knowledge import index, search, store
from team_assistant.knowledge.pages import MAX_CHARS, all_pieces, split
from tests.conftest import decided

ANSWERED = {
    "How many vacation days do I get per year?": "Vacation and Sick Leave",
    "What is the yearly budget for learning and conferences?": "Continuing Education",
    "How long is new parent leave?": "New Parent Leave",
    "When can I take a sabbatical?": "Sabbatical",
    "How much is the bonus for referring a new hire?": "Referral Bonuses",
    "Is Christmas Eve a company holiday?": "Holiday List",
    "What should I do before working remotely for two weeks?": "Working Remotely",
    "How do I report harassment at work?": "Complaint Policy",
    "What happens during hack week?": "Hack Weeks",
    "Can the company read my work email?": "Employee Privacy",
}
NOT_ANSWERED = [
    "What is the wifi password?", "Is there free parking at the office?", "What is the capital of Australia?",
    "What is the pension matching rate?", "How do I configure a Kubernetes cluster?",
]


@pytest.mark.parametrize("question,page", ANSWERED.items())
def test_a_question_finds_its_page(question, page):
    assert page in [hit.page for hit in search.nearest(store.HANDBOOK, question, 3)]


@pytest.mark.parametrize("question", NOT_ANSWERED)
def test_a_question_without_an_answer_finds_nothing(question):
    assert search.nearest(store.HANDBOOK, question, 3) == []


def test_every_piece_has_its_page_and_heading_and_fits_the_model():
    pieces = all_pieces()
    assert len({p.page for p in pieces}) == 26
    assert all(p.heading and p.text and len(p.text) <= MAX_CHARS for p in pieces)


def test_splitting_by_heading():
    markdown = "# Page\nintro\n## One\n[a link](http://x.test/y)\n### Deep\n\n## Two\n" + "word " * 500
    pieces = split("Page", markdown)
    assert [(p.heading, p.text) for p in pieces[:2]] == [("Page", "intro"), ("Page > One", "a link")]
    assert {p.heading for p in pieces[2:]} == {"Page > Two"}
    assert " ".join(p.text for p in pieces[2:]).split() == ["word"] * 500


def content(name: str) -> dict:
    kept = store.collection(name).get(include=["documents", "metadatas", "embeddings"])
    vectors = [list(map(float, v)) for v in kept["embeddings"]]
    return dict(zip(kept["ids"], zip(kept["documents"], kept["metadatas"], vectors, strict=True), strict=True))


def test_building_twice_gives_the_same_index(team):
    decided(contributions, contributions.submit("alice", "Projector", "No picture", "Use HDMI 2", []).id, approve=True)
    index.build()
    first = [content(store.HANDBOOK), content(store.SOLUTIONS)]
    index.build()
    assert [content(store.HANDBOOK), content(store.SOLUTIONS)] == first
    assert len(first[0]) == len(all_pieces())
    assert list(first[1]) == ["C1"]


@pytest.mark.parametrize("name", [store.HANDBOOK, store.SOLUTIONS])
def test_without_an_index_nothing_is_known(tmp_path, monkeypatch, name):
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "nothing"))
    with pytest.raises(store.Unavailable):
        search.nearest(name, "vacation", 3)


def test_a_model_that_fails_leaves_the_old_index_and_is_not_a_no_match(monkeypatch):
    before = content(store.HANDBOOK)

    def broken(_texts):
        raise OSError("no model")

    monkeypatch.setattr(store, "embed", broken)
    with pytest.raises(OSError):
        index.build()
    assert content(store.HANDBOOK) == before
    with pytest.raises(store.Unavailable):
        search.nearest(store.HANDBOOK, "vacation", 3)
