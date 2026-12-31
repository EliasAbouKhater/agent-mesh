"""Store round-trips: members, join requests, contributions."""

from __future__ import annotations

from datetime import datetime, timezone

from team_assistant import store
from team_assistant.state import ContributionCandidate, JoinRequest, Membership


class TestMembers:
    def test_upsert_and_get(self):
        m = Membership(handle="member_x", role="member", display_name="X",
                       joined_at=datetime.now(timezone.utc))
        store.upsert_member(m)
        got = store.get_member("member_x")
        assert got is not None
        assert got.display_name == "X"

    def test_get_missing_returns_none(self):
        assert store.get_member("nobody") is None

    def test_list_members_empty_by_default(self):
        assert store.list_members() == []


class TestJoinRequests:
    def test_add_list_remove(self):
        req = JoinRequest(handle="new_guy", display_name="New", telegram_user_id=None,
                          reason="testing")
        store.add_join_request(req)
        assert len(store.list_join_requests()) == 1
        removed = store.remove_join_request("new_guy")
        assert removed is not None
        assert removed.handle == "new_guy"
        assert store.list_join_requests() == []

    def test_remove_missing_returns_none(self):
        assert store.remove_join_request("nobody") is None


class TestContributions:
    def test_add_returns_stable_index(self):
        c = ContributionCandidate(author_handle="a", title="t1", problem="p", solution="s")
        idx0 = store.add_contribution(c)
        idx1 = store.add_contribution(c)
        assert idx0 == 0
        assert idx1 == 1

    def test_status_filter(self):
        store.add_contribution(ContributionCandidate(
            author_handle="a", title="t", problem="p", solution="s"))
        store.update_contribution_status(0, "approved", "looks good")
        assert len(store.list_contributions(status="pending")) == 0
        assert len(store.list_contributions(status="approved")) == 1

    def test_update_bad_index(self):
        assert store.update_contribution_status(999, "approved") is None
