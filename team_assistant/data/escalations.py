"""Questions and problems a member passes on to the manager."""

from __future__ import annotations

import sqlite3

from . import audit, members, outbox
from .db import Refused, change, check, insert, query
from .records import Escalation, Sender


def _escalation(row: sqlite3.Row) -> Escalation:
    fields = dict(row)
    return check(Escalation, id=f"E{fields.pop('n')}", **fields)


def everything() -> list[Escalation]:
    """All escalations, oldest first."""
    return [_escalation(row) for row in query("SELECT * FROM escalations ORDER BY n")]


def send(from_handle: str, message: str) -> Escalation:
    """Keep the escalation and put it in every manager's outbox, in one step."""
    draft = check(Escalation, id="", from_handle=from_handle, message=message)
    with change() as db:
        managers = db.execute(
            "SELECT channel, sender_id FROM members WHERE role = 'manager' AND handle != ?", (from_handle,)
        ).fetchall()
        if not managers:
            raise Refused("there is no other manager to send this to")
        number = insert(db, "escalations", draft.model_dump(mode="json", exclude={"id"}))
        escalation = draft.model_copy(update={"id": f"E{number}"})
        for manager in managers:
            text = f"Escalation {escalation.id} from {from_handle}: {escalation.message}"
            outbox.put(db, check(Sender, **dict(manager)), text)
        audit.add(db, members.sender_in(db, from_handle), "escalate", escalation.id, "done")
    return escalation
