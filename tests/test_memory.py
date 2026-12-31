"""Per-agent MEMORY.md read/append behaviour."""

from __future__ import annotations

from team_assistant.data import memory


class TestMemory:
    def test_read_missing_returns_empty(self):
        assert memory.read("nobody") == ""

    def test_append_then_read(self):
        memory.append("alice", "prefers short agendas")
        content = memory.read("alice")
        assert "prefers short agendas" in content

    def test_multiple_appends_accumulate(self):
        memory.append("bob", "fact one")
        memory.append("bob", "fact two")
        content = memory.read("bob")
        assert "fact one" in content
        assert "fact two" in content

    def test_truncation_keeps_most_recent(self, monkeypatch):
        monkeypatch.setattr(memory, "MAX_MEMORY_CHARS", 100)
        for i in range(50):
            memory.append("busy", f"fact number {i} with some padding text")
        content = memory.read("busy")
        assert len(content) <= 100
        # Most recent facts survive; earliest ones drop.
        assert "fact number 49" in content or "fact number 48" in content
        assert "fact number 0 with some" not in content
