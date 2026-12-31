"""Requests to join: made by a newcomer, decided once by the manager, whose answer goes to the sender."""

from __future__ import annotations

import re

from . import members, outbox
from .records import HANDLE_PATTERN, JoinRequest, Member, Sender
from .store_file import Refused, change, new_id, read, undecided


def pending() -> list[JoinRequest]:
    """Requests that wait for the manager."""
    return [JoinRequest(**row) for row in read()["join_requests"] if row["status"] == "pending"]


def ask(sender: Sender, handle: str, display_name: str, reason: str) -> JoinRequest:
    """File a request for this sender. One open request per person, and a handle nobody has or asked for."""
    handle = handle.strip().lower()
    if not re.fullmatch(HANDLE_PATTERN, handle):
        raise Refused("a handle is 2 to 31 letters, digits or _, and starts with a letter")
    with change() as data:
        rows = data["join_requests"]
        waiting = [JoinRequest(**row) for row in rows if row["status"] == "pending"]
        mine = next((r for r in waiting if r.sender == sender), None)
        if mine:
            raise Refused(f"this person's request {mine.id} is already waiting for the manager")
        if any(r.handle == handle for r in waiting) or any(m["handle"] == handle for m in data["members"]):
            raise Refused(f"the handle '{handle}' is taken, ask for another one")
        request = JoinRequest(
            id=new_id(rows, "J"), handle=handle, display_name=display_name, sender=sender, reason=reason
        )
        rows.append(request.model_dump(mode="json"))
    return request


def decide(request_id: str, approve: bool, note: str = "") -> JoinRequest:
    """Approve or reject a waiting request. Approving adds the person who sent it, in the same step."""
    with change() as data:
        row = undecided(data["join_requests"], request_id)
        row.update(status="approved" if approve else "rejected", manager_note=note)
        request = JoinRequest(**row)
        if approve:
            members.add_to(data, Member(
                handle=request.handle, role="member", display_name=request.display_name, sender=request.sender
            ))
            answer = f"was approved. You are now a member, as {request.handle}."
        else:
            answer = f"was rejected. Reason: {note or 'none given'}"
        outbox.put(data, request.sender, f"Your request {request.id} to join {answer}")
    return request
