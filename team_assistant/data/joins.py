"""Requests to join: made by a newcomer, decided once by the manager, whose answer goes to the sender."""

from __future__ import annotations

import re
import sqlite3

from . import audit, members, outbox
from .db import Refused, change, check, insert, mark_decided, nest_sender, query, undecided_row
from .records import HANDLE_PATTERN, JoinRequest, Member, Sender, canonical_handle

PENDING = "SELECT * FROM join_requests WHERE status = 'pending' ORDER BY n"


def _request(row: sqlite3.Row, **changed: str) -> JoinRequest:
    fields = {**nest_sender(row, "sender"), **changed}
    return check(JoinRequest, id=f"J{fields.pop('n')}", **fields)


def pending() -> list[JoinRequest]:
    """Requests that wait for the manager."""
    return [_request(row) for row in query(PENDING)]


def ask(sender: Sender, handle: str, display_name: str, reason: str) -> JoinRequest:
    """File a request for this sender. One open request per person, and a handle nobody has or asked for."""
    handle = canonical_handle(handle)
    if not re.fullmatch(HANDLE_PATTERN, handle):
        raise Refused("a handle is 2 to 31 letters, digits or _, and starts with a letter")
    with change() as db:
        waiting = [_request(row) for row in db.execute(PENDING)]
        mine = next((r for r in waiting if r.sender == sender), None)
        if mine:
            raise Refused(f"this person's request {mine.id} is already waiting for the manager")
        taken = db.execute("SELECT 1 FROM members WHERE handle = ?", (handle,)).fetchone()
        if taken or any(r.handle == handle for r in waiting):
            raise Refused(f"the handle '{handle}' is taken, ask for another one")
        draft = check(JoinRequest, id="", handle=handle, display_name=display_name, sender=sender, reason=reason)
        row = draft.model_dump(mode="json", exclude={"id", "sender"})
        number = insert(db, "join_requests", {**row, **sender.model_dump()})
        audit.add(db, sender, "request_join", f"J{number}", "done")
    return draft.model_copy(update={"id": f"J{number}"})


def undecided(db: sqlite3.Connection, request_id: str) -> JoinRequest:
    """The waiting request with this ID; refuses one that is not there or already decided."""
    return _request(undecided_row(db, "join_requests", "J", request_id))


def decide(db: sqlite3.Connection, request_id: str, approve: bool, note: str = "") -> JoinRequest:
    """Approve or reject a waiting request, inside a change that is already open. Approving adds the person
    who sent it."""
    status = "approved" if approve else "rejected"
    row = undecided_row(db, "join_requests", "J", request_id)
    request = _request(row, status=status, manager_note=note)
    mark_decided(db, "join_requests", row["n"], status, note)
    if approve:
        members.add_to(db, check(
            Member, handle=request.handle, role="member",
            display_name=request.display_name, sender=request.sender,
        ))
        answer = f"was approved. You are now a member, as {request.handle}."
    else:
        answer = f"was rejected. Reason: {note or 'none given'}"
    outbox.put(db, request.sender, f"Your request {request.id} to join {answer}")
    return request
