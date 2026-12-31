"""Test config — isolate the store and memory to a temp dir per test, no keys."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make `team_assistant` importable as a top-level package.
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch):
    """Point store + memory at a fresh temp dir for every test."""
    monkeypatch.setenv("STORE_PATH", str(tmp_path / "team.json"))
    monkeypatch.setenv("MEMORY_ROOT", str(tmp_path / "memory"))


@pytest.fixture(autouse=True)
def no_outside_services(monkeypatch):
    """No key and no search service: the agent runs in offline mode unless a test sets up its own fake."""
    for name in ("LLM_API_KEY", "KNOWLEDGE_BACKEND_URL", "TELEGRAM_BOT_TOKEN"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def play(monkeypatch):
    """Let a scripted model answer one message: play("alice", [("tool", {...})], "done") returns the fake."""
    from team_assistant.graph import invoke
    from team_assistant.nodes import agent_turn
    from tests.fake_model import FakeModel

    monkeypatch.setenv("LLM_API_KEY", "fake")

    def run(handle: str, *script) -> FakeModel:
        model = FakeModel(*script)
        monkeypatch.setattr(agent_turn, "_build_llm", lambda: model)
        model.reply = invoke(handle, "hello")
        assert model.script == [], "the script was not played to its end"
        return model

    return run
