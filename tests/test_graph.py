"""Graph-level tests — router + offline agent_turn."""

from __future__ import annotations

from datetime import datetime, timezone

from team_assistant import store
from team_assistant.graph import invoke
from team_assistant.state import Membership


class TestRouting:
    def test_unknown_sender_goes_to_join_flow(self):
        reply = invoke("stranger", "hi")
        assert "offline mode" in reply.lower()
        # Router set the role to 'pending', agent_turn ran the offline stub.

    def test_registered_manager_route(self):
        store.upsert_member(Membership(handle="mgr", role="manager", display_name="M",
                                        joined_at=datetime.now(timezone.utc)))
        reply = invoke("mgr", "queue status?")
        assert "offline mode" in reply.lower()

    def test_registered_member_route(self):
        store.upsert_member(Membership(handle="mem", role="member", display_name="M",
                                        joined_at=datetime.now(timezone.utc)))
        reply = invoke("mem", "help")
        assert "offline mode" in reply.lower()
