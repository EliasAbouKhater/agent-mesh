"""The audit log: who did what to which ID, through which channel, when, and how it ended.

In it: every change a person's assistant made or prepared, what the manager said yes to, a look at a member's
notes, and every call that was refused or failed when it ran. Not in it: plain reads and searches, calls the app
never ran (unreadable, over the limit, or other than a search in the answer check), and anybody's words.
What was done is written in the same change as the thing itself, so neither is there without the other. Entries are
only ever added: the database refuses to change or delete one.
"""

from __future__ import annotations

import sqlite3

from . import members
from .db import change, check, insert, nest_sender, query
from .records import AuditEntry, AuditResult, Sender


def add(db: sqlite3.Connection, by: Sender, action: str, item_id: str, result: AuditResult) -> None:
    """One entry inside a change that is already open. `action` has the name of the tool, or is `confirm`."""
    handle = members.handle_in(db, by)
    entry = check(AuditEntry, id="", by=by, handle=handle, action=action, item_id=item_id, result=result)
    insert(db, "audit", {**entry.model_dump(mode="json", exclude={"id", "by"}), **by.model_dump()})


def record(by: Sender, action: str, item_id: str, result: AuditResult) -> None:
    """One entry on its own, for something that changed nothing else."""
    with change() as db:
        add(db, by, action, item_id, result)


def last(count: int) -> list[AuditEntry]:
    """The newest entries, oldest of them first."""
    rows = query("SELECT * FROM audit ORDER BY n DESC LIMIT ?", max(count, 0))
    return [_entry(row) for row in reversed(rows)]


def _entry(row: sqlite3.Row) -> AuditEntry:
    fields = nest_sender(row, "by")
    return check(AuditEntry, id=f"L{fields.pop('n')}", **fields)
