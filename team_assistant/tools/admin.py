"""Manager-only tools: list what waits, prepare decisions and broadcasts, read escalations and a member's notes.

A tool here never decides or broadcasts. It prepares that, and the manager's own yes does it (`approvals.py`).
"""

from __future__ import annotations

from typing import Annotated

from langchain_core.tools import InjectedToolArg, tool

from .. import approvals
from ..data import contributions, escalations, joins, members, notes
from ..state import Caller
from ..text import as_entry, one_line

Me = Annotated[Caller, InjectedToolArg]


def _prepare(caller: Caller, kind: str, item_id: str = "", text: str = "") -> str:
    action = approvals.prepare(caller.sender, kind, item_id, text)
    return (
        f"Prepared as {action.id}, NOT done yet. The app shows it below your reply and does it when the manager "
        f"answers `yes {action.id}`. Only one action can wait: preparing another one drops this one."
    )


# ---- Join requests ----------------------------------------------------------


@tool
def list_pending_joins() -> str:
    """Show the join requests that wait for a decision, each with its ID."""
    waiting = joins.pending()
    if not waiting:
        return "No pending join requests."
    return "\n".join([f"{len(waiting)} pending join request(s):", *(as_entry(approvals.join_text(r)) for r in waiting)])


@tool
def approve_join(request_id: str, caller: Me) -> str:
    """Prepare the approval of a join request, by the ID from `list_pending_joins`, such as 'J2'."""
    return _prepare(caller, "approve_join", request_id)


@tool
def reject_join(request_id: str, caller: Me, reason: str = "") -> str:
    """Prepare the rejection of a join request, by the ID from `list_pending_joins`, such as 'J2'."""
    return _prepare(caller, "reject_join", request_id, reason)


# ---- Contributions ----------------------------------------------------------


@tool
def list_pending_contributions() -> str:
    """Show the contributions that wait for a decision in full, each with its ID."""
    waiting = contributions.pending()
    if not waiting:
        return "No pending contributions."
    entries = (as_entry(approvals.contribution_text(c)) for c in waiting)
    return "\n".join([f"{len(waiting)} pending contribution(s):", *entries])


@tool
def approve_contribution(contribution_id: str, caller: Me, note: str = "") -> str:
    """Prepare the approval of a contribution, by the ID from `list_pending_contributions`, such as 'C2'.
    `note` is feedback for its author."""
    return _prepare(caller, "approve_contribution", contribution_id, note)


@tool
def reject_contribution(contribution_id: str, note: str, caller: Me) -> str:
    """Prepare the rejection of a contribution, by the ID from `list_pending_contributions`, such as 'C2'.
    `note` tells its author why."""
    return _prepare(caller, "reject_contribution", contribution_id, note)


# ---- The team ---------------------------------------------------------------


@tool
def list_escalations() -> str:
    """Show everything members passed on to the manager, oldest first."""
    sent = escalations.everything()
    if not sent:
        return "No escalations."
    return "\n".join(f"- {e.id} from {e.from_handle}, {e.sent_at:%Y-%m-%d}: {one_line(e.message)}" for e in sent)


@tool
def broadcast(message: str, caller: Me) -> str:
    """Prepare a message to everyone else in the team. Once sent, each person gets it with their next reply."""
    return _prepare(caller, "broadcast", text=message)


@tool
def inspect_member(handle: str) -> str:
    """Read the notes a member's assistant keeps about them, when you need the context."""
    m = members.by_handle(handle)
    if not m:
        return f"No member '{handle}'."
    kept = notes.read(m.handle) or "(empty)"
    return f"Member {m.handle} ({one_line(m.display_name)}, joined {m.joined_at:%Y-%m-%d}):\n\n{kept}"
