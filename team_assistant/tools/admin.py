"""Manager-only tools: decide on join requests and contributions, message everyone,
read escalations and a member's notes."""

from __future__ import annotations

from typing import Annotated

from langchain_core.tools import InjectedToolArg, tool

from ..data import contributions, escalations, joins, members, memory, outbox
from ..state import Caller


def _one_line(text: str) -> str:
    """Somebody else's text on one line, so it can't look like another entry of the list."""
    return " ".join(text.split())


# ---- Join requests ----------------------------------------------------------


@tool
def list_pending_joins() -> str:
    """Show the join requests that wait for a decision, each with its ID."""
    waiting = joins.pending()
    if not waiting:
        return "No pending join requests."
    lines = [f"{len(waiting)} pending join request(s):"]
    for r in waiting:
        reason = _one_line(r.reason) or "no reason given"
        lines.append(f"- {r.id}: {r.handle} ({_one_line(r.display_name)}, via {r.sender.channel}): {reason}")
    return "\n".join(lines)


@tool
def approve_join(request_id: str) -> str:
    """Approve a join request by the ID from `list_pending_joins`, such as 'J2'. The person becomes a member."""
    request = joins.decide(request_id, approve=True)
    return f"Approved {request.id}: {request.handle} ({request.display_name}) is now a member."


@tool
def reject_join(request_id: str, reason: str = "") -> str:
    """Reject a join request by the ID from `list_pending_joins`, such as 'J2'."""
    request = joins.decide(request_id, approve=False, note=reason)
    return f"Rejected {request.id} from {request.handle} ({request.display_name})."


# ---- Contributions ----------------------------------------------------------


@tool
def list_pending_contributions() -> str:
    """Show the contributions that wait for a decision in full, each with its ID."""
    waiting = contributions.pending()
    if not waiting:
        return "No pending contributions."
    lines = [f"{len(waiting)} pending contribution(s):"]
    for c in waiting:
        lines.append(f"- {c.id} by {c.author_handle}: **{_one_line(c.title)}** (tags: {_one_line(', '.join(c.tags)) or 'none'})")
        lines.append(f"  Problem: {_one_line(c.problem)}")
        lines.append(f"  Solution: {_one_line(c.solution)}")
    return "\n".join(lines)


@tool
def approve_contribution(contribution_id: str, note: str = "") -> str:
    """Approve a contribution by the ID from `list_pending_contributions`, such as 'C2'. `note` is feedback."""
    c = contributions.decide(contribution_id, approve=True, note=note)
    return f"Approved {c.id}: '{c.title}' by {c.author_handle}."


@tool
def reject_contribution(contribution_id: str, note: str) -> str:
    """Reject a contribution by the ID from `list_pending_contributions`, such as 'C2'. `note` says why."""
    c = contributions.decide(contribution_id, approve=False, note=note)
    return f"Rejected {c.id}: '{c.title}' by {c.author_handle}."


# ---- The team ---------------------------------------------------------------


@tool
def list_escalations() -> str:
    """Show everything members passed on to the manager, oldest first."""
    sent = escalations.everything()
    if not sent:
        return "No escalations."
    return "\n".join(f"- {e.id} from {e.from_handle}, {e.sent_at:%Y-%m-%d}: {_one_line(e.message)}" for e in sent)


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
    notes = memory.read(handle) or "(empty)"
    return f"Member {handle} ({m.display_name}, joined {m.joined_at:%Y-%m-%d}):\n\n{notes}"
