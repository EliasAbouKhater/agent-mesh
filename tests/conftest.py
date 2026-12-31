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
