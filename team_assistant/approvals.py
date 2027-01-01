"""Decisions and broadcasts: prepared by the manager's assistant, done only after the manager's own yes.

The model can call `prepare` through its tools. Nothing it can call leads to `confirm`: only `nodes/confirm.py`
does, from a message the manager wrote.
"""

from __future__ import annotations

import logging
import sqlite3

from .data import actions, audit, contributions, joins, members, outbox
from .data.db import Refused, change, check
from .data.records import Action, Contribution, JoinRequest, Sender
from .text import as_entry, one_line

log = logging.getLogger("team_assistant.approvals")

NOT_INDEXED = "is approved but not searchable yet. Run `python -m team_assistant.knowledge` to add it."
JOINS = ("approve_join", "reject_join")


def join_text(r: JoinRequest) -> str:
    """A join request as the manager reads it, in the list and before a decision."""
    reason = one_line(r.reason) or "no reason given"
    return f"{r.id}: {r.handle} ({one_line(r.display_name)}, via {r.sender.channel}): {reason}"


def contribution_text(c: Contribution) -> str:
    """A contribution in full, as the manager reads it, in the list and before a decision."""
    tags = one_line(", ".join(c.tags)) or "none"
    return (
        f"{c.id} by {c.author_handle}: **{one_line(c.title)}** (tags: {tags})\n"
        f"Problem: {one_line(c.problem)}\nSolution: {one_line(c.solution)}"
    )


def _shown(db: sqlite3.Connection, kind: str, item_id: str, text: str) -> tuple[str, str]:
    """The item's ID in its one spelling, and what the manager says yes to, written by code from the records."""
    if kind == "broadcast":
        if not text.strip():
            raise Refused("the message is empty")
        return "", f"broadcast to everyone else in the team:\n{text}"
    if kind in JOINS:
        request = joins.undecided(db, item_id)
        item_id, item = request.id, join_text(request)
    else:
        contribution = contributions.undecided(db, item_id)
        item_id, item = contribution.id, contribution_text(contribution)
    return item_id, f"{kind.split('_')[0]} {item}\nYour note: {one_line(text) or 'none'}"


def prepare(sender: Sender, kind: str, item_id: str = "", text: str = "") -> Action:
    """Put an action before the manager. It replaces the one that waited."""
    with change() as db:
        item_id, shown = _shown(db, kind, item_id, text)
        draft = check(Action, id="", by=sender, kind=kind, item_id=item_id, text=text, shown=shown)
        action = actions.put(db, draft)
        audit.add(db, sender, kind, item_id or action.id, "prepared")
        return action


def question(action: Action) -> str:
    """What the app puts below the reply while an action waits."""
    return (
        f"Waiting for your yes, {action.id}:\n{as_entry(action.shown)}\n"
        f"Reply `yes {action.id}` within {actions.MINUTES_TO_CONFIRM} minutes to do it. "
        "It is dropped when you write about something else."
    )


def confirm(sender: Sender, action_id: str) -> str:
    """Do what the manager said yes to, if it is still what was shown; gives the result to tell them."""
    action = None
    try:
        with change() as db:
            action = actions.take(db, sender, action_id)
            if _shown(db, action.kind, action.item_id, action.text)[1] != action.shown:
                raise Refused(f"{action.item_id} changed after it was shown")
            result, approved = _carry_out(db, action)
            audit.add(db, sender, action.kind, action.item_id or action.id, "done")
    except Refused:
        if action:  # it can't be done as shown, so it stops waiting
            actions.drop(sender)
        raise
    if approved and not _make_searchable(approved):
        return f"{result}\n\nNote: {approved.id} {NOT_INDEXED}"
    return result


def _carry_out(db: sqlite3.Connection, action: Action) -> tuple[str, Contribution | None]:
    """The change itself, inside the one that is open; the second value is a solution to make searchable."""
    if action.kind == "broadcast":
        count = outbox.send_to_team(db, members.handle_in(db, action.by), action.text)
        return f"On its way to {count} person(s), each gets it with their next reply.", None
    approve = action.kind.startswith("approve")
    if action.kind in JOINS:
        r = joins.decide(db, action.item_id, approve, action.text)
        name = f"{r.handle} ({one_line(r.display_name)})"
        return f"Approved {r.id}: {name} is now a member." if approve else f"Rejected {r.id} from {name}.", None
    c = contributions.decide(db, action.item_id, approve, action.text)
    result = f"{'Approved' if approve else 'Rejected'} {c.id}: '{one_line(c.title)}' by {c.author_handle}."
    return result, c if approve else None


def _make_searchable(approved: Contribution) -> bool:
    """Add it to the search index; the decision stands whether this works or not."""
    try:
        from .knowledge import index  # loaded only when needed, it brings the embedding model

        index.add_solution(approved)
    except Exception:
        log.exception("could not index %s", approved.id)
        return False
    return True
