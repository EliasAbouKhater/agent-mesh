"""Tool-behaviour tests — no LLM, no network."""

from __future__ import annotations

from datetime import datetime, timezone

from team_assistant import store
from team_assistant.state import Caller, Membership
from team_assistant.tools.admin import (
    approve_contribution,
    approve_join,
    list_pending_contributions,
    list_pending_joins,
    reject_join,
)
from team_assistant.tools.member import log_solution, request_join


class TestJoinFlow:
    def test_request_join_creates_pending(self):
        out = request_join.invoke({"handle": "new_x", "display_name": "X", "reason": "test"})
        assert "queued" in out.lower() or "awaiting" in out.lower()
        assert len(store.list_join_requests()) == 1

    def test_duplicate_request_is_rejected(self):
        request_join.invoke({"handle": "dupe", "display_name": "D", "reason": ""})
        out = request_join.invoke({"handle": "dupe", "display_name": "D", "reason": ""})
        assert "already pending" in out.lower()

    def test_request_for_existing_member_short_circuits(self):
        store.upsert_member(Membership(handle="existing", role="member", display_name="E",
                                       joined_at=datetime.now(timezone.utc)))
        out = request_join.invoke({"handle": "existing", "display_name": "E", "reason": ""})
        assert "already exists" in out.lower()

    def test_manager_approves_join(self):
        request_join.invoke({"handle": "joiner", "display_name": "J", "reason": ""})
        out = approve_join.invoke({"handle": "joiner"})
        assert "approved" in out.lower()
        assert store.get_member("joiner") is not None
        assert store.list_join_requests() == []

    def test_manager_rejects_join(self):
        request_join.invoke({"handle": "noper", "display_name": "N", "reason": ""})
        out = reject_join.invoke({"handle": "noper", "reason": "not needed"})
        assert "rejected" in out.lower()
        assert store.get_member("noper") is None

    def test_list_pending_joins_reports_correctly(self):
        assert "no pending" in list_pending_joins.invoke({}).lower()
        request_join.invoke({"handle": "queue_x", "display_name": "X", "reason": "r"})
        out = list_pending_joins.invoke({})
        assert "queue_x" in out


class TestContributionFlow:
    def test_log_then_approve(self):
        log_solution.invoke({
            "caller": Caller(handle="alice"), "title": "projector shows no picture",
            "problem": "the meeting room screen stays black", "solution": "pick HDMI 2 on the remote", "tags": ["meeting-room"]
        })
        pending = list_pending_contributions.invoke({})
        assert "projector shows no picture" in pending
        out = approve_contribution.invoke({"idx": 0, "note": "clear write-up"})
        assert "approved" in out.lower()
        assert len(store.list_contributions(status="approved")) == 1
