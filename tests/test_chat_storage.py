"""What the database holds of a saved chat: one copy of it, without what the chat has forgotten."""

from __future__ import annotations

import sqlite3

from team_assistant import chats, settings
from team_assistant.graph import invoke
from team_assistant.nodes import agent_turn
from tests.conftest import person
from tests.fake_model import EchoModel


def test_what_a_chat_forgets_is_in_no_row_of_the_database(team, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setattr(agent_turn, "_build_llm", EchoModel)
    monkeypatch.setattr(chats, "MAX_HISTORY_MESSAGES", 2)
    invoke(person("bob"), "bob one")
    for text in ("the forgotten words", "two", "three", "four"):
        invoke(person("alice"), text)
    with sqlite3.connect(settings.database_path()) as db:
        threads = [row[0] for row in db.execute("SELECT thread_id FROM checkpoints")]
        rows = [*db.execute("SELECT * FROM checkpoints"), *db.execute("SELECT * FROM writes")]
    assert len(threads) == len(set(threads)) == 2  # one saved copy per chat
    assert not [row for row in rows if any(b"the forgotten words" in v for v in row if isinstance(v, bytes))]
