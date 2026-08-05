"""Member-side tools: joining the mesh, escalating to the manager, logging solutions."""

from __future__ import annotations

from langchain_core.tools import tool

from .. import store
from ..state import ContributionCandidate, JoinRequest


@tool
def request_join(handle: str, display_name: str, reason: str = "") -> str:
    """Request to join the mesh. Manager must approve before you can use member tools.

    `handle` is your permanent identifier (e.g. 'member_delta'). `display_name`
    is what teammates see. `reason` is a short note for the manager.
    """
    if store.get_member(handle):
        return f"'{handle}' already exists — no join request needed."
    existing = [r for r in store.list_join_requests() if r.handle == handle]
    if existing:
        return f"A join request for '{handle}' is already pending manager approval."
    store.add_join_request(
        JoinRequest(handle=handle, display_name=display_name, telegram_user_id=None, reason=reason)
    )
    return f"Join request submitted for '{handle}'. Awaiting manager approval."


@tool
def escalate(from_handle: str, message: str) -> str:
    """Send a message to the manager. Use for questions/issues out of your scope."""
    # In a full deployment this would push to the manager's Telegram / inbox.
    # For the demo we just persist it as a special contribution-like record.
    store.add_contribution(
        ContributionCandidate(
            author_handle=from_handle,
            title=f"[escalation] from {from_handle}",
            problem=message,
            solution="",
            tags=["escalation"],
        )
    )
    return f"Escalation from {from_handle} queued for the manager."


@tool
def log_solution(
    author_handle: str,
    title: str,
    problem: str,
    solution: str,
    tags: list[str] | None = None,
) -> str:
    """Submit a solved-problem entry for potential inclusion in the shared knowledge base.

    IMPORTANT: call `check_similar` first with the same title/problem to look
    for duplicates. If a very close match exists, discuss with the user before
    submitting rather than creating a duplicate.

    After submission the entry sits in the pending queue until the manager
    approves or rejects it.
    """
    idx = store.add_contribution(
        ContributionCandidate(
            author_handle=author_handle,
            title=title,
            problem=problem,
            solution=solution,
            tags=tags or [],
        )
    )
    return (
        f"Contribution #{idx} submitted by {author_handle}. "
        "The manager will review it — you'll be notified of the decision."
    )
