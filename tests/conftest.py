"""Test config — isolate the store and memory to a temp dir per test.

Patches module-level constants directly rather than relying on re-import,
because tools/graph modules cache their reference to `store` at import time.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make `src` importable as a top-level package.
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch):
    """Point store + memory at a fresh temp dir for every test."""
    from src import memory, store

    store_path = tmp_path / "mesh.json"
    memory_dir = tmp_path / "memory"

    monkeypatch.setattr(store, "DEFAULT_STORE_PATH", store_path)
    monkeypatch.setattr(memory, "MEMORY_ROOT", memory_dir)


@pytest.fixture
def no_llm(monkeypatch):
    """Force agent_turn into offline mode by ensuring no LLM_API_KEY is set."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
