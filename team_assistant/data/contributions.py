"""Solutions members want to share: submitted once, decided once by the manager, whose answer goes to the author."""

from __future__ import annotations

import json
import sqlite3

from . import audit, members, outbox
from .db import change, check, insert, mark_decided, query, undecided_row
from .records import Contribution


def _contribution(row: sqlite3.Row, **changed: str) -> Contribution:
    fields = {**dict(row), **changed}
    fields["tags"] = json.loads(fields["tags"])
    return check(Contribution, id=f"C{fields.pop('n')}", **fields)


def everything() -> list[Contribution]:
    """All contributions, decided ones included."""
    return [_contribution(row) for row in query("SELECT * FROM contributions ORDER BY n")]


def pending() -> list[Contribution]:
    """Contributions that wait for the manager."""
    return [c for c in everything() if c.status == "pending"]


def submit(author_handle: str, title: str, problem: str, solution: str, tags: list[str]) -> Contribution:
    """Put a solution in the queue."""
    draft = check(
        Contribution, id="", author_handle=author_handle,
        title=title, problem=problem, solution=solution, tags=tags,
    )
    row = draft.model_dump(mode="json", exclude={"id"})
    with change() as db:
        number = insert(db, "contributions", {**row, "tags": json.dumps(row["tags"])})
        audit.add(db, members.sender_in(db, author_handle), "log_solution", f"C{number}", "done")
    return draft.model_copy(update={"id": f"C{number}"})


def undecided(db: sqlite3.Connection, contribution_id: str) -> Contribution:
    """The waiting contribution with this ID; refuses one that is not there or already decided."""
    return _contribution(undecided_row(db, "contributions", "C", contribution_id))


def decide(db: sqlite3.Connection, contribution_id: str, approve: bool, note: str = "") -> Contribution:
    """Approve or reject a waiting contribution, inside a change that is already open."""
    status = "approved" if approve else "rejected"
    row = undecided_row(db, "contributions", "C", contribution_id)
    contribution = _contribution(row, status=status, manager_note=note)
    mark_decided(db, "contributions", row["n"], status, note)
    answer = f"Your contribution {contribution.id} '{contribution.title}' was {contribution.status}."
    author = members.sender_in(db, contribution.author_handle)
    outbox.put(db, author, f"{answer} Note: {note or 'none'}")
    return contribution
