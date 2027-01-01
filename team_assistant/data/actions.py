"""Actions that wait for the manager's own yes: at most one per manager, for a limited time."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

from .db import Refused, change, check, insert, nest_sender, query
from .records import Action, Sender, now

MINUTES_TO_CONFIRM = 10

WAITING = "SELECT * FROM actions WHERE status = 'waiting' AND channel = ? AND sender_id = ? ORDER BY n DESC LIMIT 1"
DROP = "UPDATE actions SET status = 'dropped' WHERE status = 'waiting' AND channel = ? AND sender_id = ?"


def _action(row: sqlite3.Row) -> Action:
    fields = nest_sender(row, "by")
    return check(Action, id=f"A{fields.pop('n')}", **fields)


def _in_time(action: Action) -> bool:
    return timedelta(0) <= now() - action.prepared_at < timedelta(minutes=MINUTES_TO_CONFIRM)


def put(db: sqlite3.Connection, draft: Action) -> Action:
    """Keep a prepared action, inside a change that is already open. The one that waited before it is dropped."""
    db.execute(DROP, (draft.by.channel, draft.by.sender_id))
    number = insert(db, "actions", {**draft.model_dump(mode="json", exclude={"id", "by"}), **draft.by.model_dump()})
    return draft.model_copy(update={"id": f"A{number}"})


def waiting(sender: Sender) -> Action | None:
    """What this person can say yes to now, if anything."""
    rows = query(WAITING, sender.channel, sender.sender_id)
    action = _action(rows[0]) if rows else None
    return action if action and _in_time(action) else None


def drop(sender: Sender) -> None:
    """Whatever waits for this person's yes is not done any more."""
    if query(WAITING, sender.channel, sender.sender_id):
        with change() as db:
            db.execute(DROP, (sender.channel, sender.sender_id))


def take(db: sqlite3.Connection, sender: Sender, action_id: str) -> Action:
    """Mark the action as done and hand it out to be done now, in the same change. Only to the manager it was
    shown to, only while it waits, and only once."""
    identity = (sender.channel, sender.sender_id)
    role = db.execute("SELECT role FROM members WHERE channel = ? AND sender_id = ?", identity).fetchone()
    row = db.execute(WAITING, identity).fetchone()
    if role is None or role["role"] != "manager" or row is None or _action(row).id != action_id:
        raise Refused(f"{action_id} does not wait for your yes")
    action = _action(row)
    if not _in_time(action):
        raise Refused(f"{action_id} is older than {MINUTES_TO_CONFIRM} minutes, ask for it again")
    db.execute("UPDATE actions SET status = 'done' WHERE n = ?", (row["n"],))
    return action
