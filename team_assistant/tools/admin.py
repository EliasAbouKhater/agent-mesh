"""Manager-only tools: decide on join requests and contributions, message everyone,
read escalations and a member's notes."""

from __future__ import annotations

import logging
from typing import Annotated

from langchain_core.tools import InjectedToolArg, tool

from ..data import contributions, escalations, joins, members, notes, outbox
from ..data.records import Contribution
from ..state import Caller
from ..text import one_line

log = logging.getLogger("team_assistant.admin")

NOT_INDEXED = "is approved but not searchable yet. Run `python -m team_assistant.knowledge` to add it."


def _make_searchable(approved: Contribution) -> bool:
    """Add it to the search index; the decision stands whether this works or not."""
    try:
        from ..knowledge import index  # loaded only when needed, it brings the embedding model

        index.add_solution(approved)
    except Exception:
        log.exception("could not index %s", approved.id)
        return False
    return True


# ---- Join requests ----------------------------------------------------------


@tool
def list_pending_joins() -> str:
    """Show the join requests that wait for a decision, each with its ID."""
    waiting = joins.pending()
    if not waiting:
        return "No pending join requests."
    lines = [f"{len(waiting)} pending join request(s):"]
    for r in waiting:
        reason = one_line(r.reason) or "no reason given"
        lines.append(f"- {r.id}: {r.handle} ({one_line(r.display_name)}, via {r.sender.channel}): {reason}")
    return "\n".join(lines)


@tool
def approve_join(request_id: str) -> str:
    """Approve a join request by the ID from `list_pending_joins`, such as 'J2'. The person becomes a member."""
    request = joins.decide(request_id, approve=True)
    return f"Approved {request.id}: {request.handle} ({one_line(request.display_name)}) is now a member."


@tool
def reject_join(request_id: str, reason: str = "") -> str:
    """Reject a join request by the ID from `list_pending_joins`, such as 'J2'."""
    request = joins.decide(request_id, approve=False, note=reason)
    return f"Rejected {request.id} from {request.handle} ({one_line(request.display_name)})."


# ---- Contributions ----------------------------------------------------------


@tool
def list_pending_contributions() -> str:
    """Show the contributions that wait for a decision in full, each with its ID."""
    waiting = contributions.pending()
    if not waiting:
        return "No pending contributions."
    lines = [f"{len(waiting)} pending contribution(s):"]
    for c in waiting:
        lines.append(f"- {c.id} by {c.author_handle}: **{one_line(c.title)}** (tags: {one_line(', '.join(c.tags)) or 'none'})")
        lines.append(f"  Problem: {one_line(c.problem)}")
        lines.append(f"  Solution: {one_line(c.solution)}")
    return "\n".join(lines)


@tool(response_format="content_and_artifact")
def approve_contribution(contribution_id: str, note: str = "") -> tuple[str, str | None]:
    """Approve a contribution by the ID from `list_pending_contributions`, such as 'C2'. `note` is feedback."""
    c = contributions.decide(contribution_id, approve=True, note=note)
    result = f"Approved {c.id}: '{one_line(c.title)}' by {c.author_handle}."
    if _make_searchable(c):
        return result, None
    warning = f"Note: {c.id} {NOT_INDEXED}"
    return f"{result} {warning}", warning  # the second value goes below the reply, whatever the model says


@tool
def reject_contribution(contribution_id: str, note: str) -> str:
    """Reject a contribution by the ID from `list_pending_contributions`, such as 'C2'. `note` says why."""
    c = contributions.decide(contribution_id, approve=False, note=note)
    return f"Rejected {c.id}: '{one_line(c.title)}' by {c.author_handle}."


# ---- The team ---------------------------------------------------------------


@tool
def list_escalations() -> str:
    """Show everything members passed on to the manager, oldest first."""
    sent = escalations.everything()
    if not sent:
        return "No escalations."
    return "\n".join(f"- {e.id} from {e.from_handle}, {e.sent_at:%Y-%m-%d}: {one_line(e.message)}" for e in sent)


@tool
def broadcast(message: str, caller: Annotated[Caller, InjectedToolArg]) -> str:
    """Send a message to everyone else in the team. Each person gets it with the next reply they receive."""
    count = outbox.send_to_team(caller.handle, message)
    return f"On its way to {count} person(s), each gets it with their next reply."


@tool
def inspect_member(handle: str) -> str:
    """Read the notes a member's assistant keeps about them, when you need the context."""
    m = members.by_handle(handle)
    if not m:
        return f"No member '{handle}'."
    kept = notes.read(m.handle) or "(empty)"
    return f"Member {m.handle} ({one_line(m.display_name)}, joined {m.joined_at:%Y-%m-%d}):\n\n{kept}"
