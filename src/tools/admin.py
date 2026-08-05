"""Manager-only admin tools: approvals, broadcast, inspection."""

from __future__ import annotations

from datetime import datetime, timezone

from langchain_core.tools import tool

from .. import memory, store
from ..state import Membership

# ---- Join approvals -------------------------------------------------------

@tool
def list_pending_joins() -> str:
    """Return all join requests waiting for the manager's approval."""
    reqs = store.list_join_requests()
    if not reqs:
        return "No pending join requests."
    lines = [f"{len(reqs)} pending join request(s):"]
    for r in reqs:
        lines.append(f"- {r.handle} ({r.display_name}) — {r.reason or 'no reason given'}")
    return "\n".join(lines)


@tool
def approve_join(handle: str) -> str:
    """Approve a pending join request and add the user as a member."""
    req = store.remove_join_request(handle)
    if not req:
        return f"No pending join request for '{handle}'."
    store.upsert_member(
        Membership(
            handle=req.handle,
            role="member",
            display_name=req.display_name,
            telegram_user_id=req.telegram_user_id,
            joined_at=datetime.now(timezone.utc),
            requested_at=req.requested_at,
        )
    )
    return f"Approved: '{handle}' is now a member."


@tool
def reject_join(handle: str, reason: str = "") -> str:
    """Reject a pending join request. `reason` is optional context for logs."""
    req = store.remove_join_request(handle)
    if not req:
        return f"No pending join request for '{handle}'."
    return f"Rejected join request for '{handle}'. Reason: {reason or 'none given'}."


# ---- Contribution approvals -----------------------------------------------

@tool
def list_pending_contributions() -> str:
    """Return all knowledge-base contributions waiting for approval."""
    pending = store.list_contributions(status="pending")
    if not pending:
        return "No pending contributions."
    lines = [f"{len(pending)} pending contribution(s):"]
    for i, c in enumerate(pending):
        similar = f" (similar to: {', '.join(c.similar_ids)})" if c.similar_ids else ""
        lines.append(f"#{i} by {c.author_handle}: **{c.title}**{similar}")
    return "\n".join(lines)


@tool
def approve_contribution(idx: int, note: str = "") -> str:
    """Approve a pending contribution by index. `note` is optional feedback."""
    c = store.update_contribution_status(idx, "approved", note)
    if not c:
        return f"No contribution with index {idx}."
    return f"Approved contribution #{idx}: '{c.title}' by {c.author_handle}."


@tool
def reject_contribution(idx: int, note: str = "") -> str:
    """Reject a pending contribution by index. `note` should explain why."""
    c = store.update_contribution_status(idx, "rejected", note)
    if not c:
        return f"No contribution with index {idx}."
    return f"Rejected contribution #{idx}. Feedback saved for {c.author_handle}."


# ---- Broadcast & inspection ----------------------------------------------

@tool
def broadcast(message: str) -> str:
    """Send a message to every member. In the demo this just logs; in production
    this would push to each member's Telegram."""
    members = [m for m in store.list_members() if m.role == "member"]
    if not members:
        return "No members to broadcast to."
    # Real deployment would enqueue a Telegram send per member here.
    return f"Broadcast queued for {len(members)} member(s): {message[:120]}"


@tool
def inspect_member(handle: str) -> str:
    """Read a member's memory file — used by the manager to understand context."""
    m = store.get_member(handle)
    if not m:
        return f"No member '{handle}'."
    notes = memory.read(handle) or "(empty)"
    return f"Member {handle} ({m.display_name}, joined {m.joined_at}):\n\n{notes}"
