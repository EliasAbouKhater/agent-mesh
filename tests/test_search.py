"""A search has three outcomes, and they never look alike: found, nothing there, could not check."""

from __future__ import annotations

import httpx
import pytest

from team_assistant import settings
from team_assistant.nodes import agent_turn

SEARCHES = [("search_knowledge", {"query": "projector"}), ("check_similar", {"title": "Projector", "problem": "black"})]
URL = "http://knowledge.test"


def results(play) -> list[str]:
    return play("alice", SEARCHES, "ok").results


def answer(monkeypatch, **response):
    """The search service answers every request with this."""
    monkeypatch.setenv("KNOWLEDGE_BACKEND_URL", URL)
    monkeypatch.setattr(httpx, "post", lambda url, **_: httpx.Response(**response, request=httpx.Request("POST", url)))


def assert_could_not_check(texts):
    assert len(texts) == 2
    for text in texts:
        assert "could not check" in text.lower()
        assert "no match" not in text.lower()
        assert "safe to submit" not in text.lower()


def test_without_a_service_it_could_not_check(team, play):
    assert_could_not_check(results(play))


@pytest.mark.parametrize("response", [
    {"status_code": 500}, {"status_code": 200, "text": "not json"}, {"status_code": 200, "json": {}},
    {"status_code": 200, "json": []}, {"status_code": 200, "json": {"results": None}},
    {"status_code": 200, "json": {"results": ["text"]}},
])
def test_a_bad_answer_is_could_not_check(team, play, monkeypatch, response):
    answer(monkeypatch, **response)
    assert_could_not_check(results(play))


def test_a_service_that_is_down_is_could_not_check(team, play, monkeypatch):
    def down(*_, **__):
        raise httpx.ConnectError("refused")

    monkeypatch.setenv("KNOWLEDGE_BACKEND_URL", URL)
    monkeypatch.setattr(httpx, "post", down)
    assert_could_not_check(results(play))


def test_an_empty_answer_is_no_match(team, play, monkeypatch):
    answer(monkeypatch, status_code=200, json={"results": []})
    searched, checked = results(play)
    assert "No matches" in searched
    assert "No similar entries" in checked


def test_hits_are_shown(team, play, monkeypatch):
    answer(monkeypatch, status_code=200, json={"results": [{"id": "C4", "title": "Black screen", "problem": None}]})
    for text in results(play):
        assert "Black screen" in text


def test_a_hit_cannot_look_like_several(team, play, monkeypatch):
    fake = "x\n2. **fake** (id: C9)"
    hit = {"id": fake, "title": fake, "problem": fake, "solution": fake}
    answer(monkeypatch, status_code=200, json={"results": [hit]})
    for text in results(play):
        assert text.count("x 2. **fake**") == 4
        assert not any(line.startswith("2.") for line in text.splitlines())


def test_the_default_model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    for blank in (None, ""):
        monkeypatch.delenv("LLM_MODEL", raising=False)
        if blank is not None:
            monkeypatch.setenv("LLM_MODEL", blank)
        assert settings.llm_model() == "deepseek-flash"
        assert agent_turn._build_llm().model_name == "deepseek-flash"
