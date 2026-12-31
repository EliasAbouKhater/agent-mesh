"""The people in the team. A person is recognised by their channel identity, never by a name they give."""

from __future__ import annotations

from .records import Member, Sender
from .store_file import Refused, change, read


def everyone() -> list[Member]:
    """All members, the manager included."""
    return [Member(**row) for row in read()["members"]]


def by_sender(sender: Sender) -> Member | None:
    """The member behind a channel identity, or None for a newcomer."""
    return next((m for m in everyone() if m.sender == sender), None)


def by_handle(handle: str) -> Member | None:
    """The member with this handle, or None."""
    return next((m for m in everyone() if m.handle == handle), None)


def add(member: Member) -> None:
    """Add a member; refuses a handle or a channel identity that is already in the team."""
    with change() as data:
        add_to(data, member)


def add_to(data: dict, member: Member) -> None:
    """The same inside a change that is already open."""
    for row in data["members"]:
        if row["handle"] == member.handle:
            raise Refused(f"the handle '{member.handle}' is taken")
        if Sender(**row["sender"]) == member.sender:
            raise Refused("this person is already a member")
    data["members"].append(member.model_dump(mode="json"))


def sender_in(data: dict, handle: str) -> Sender:
    """Where a member writes from, inside a change that is already open."""
    return next(Sender(**row["sender"]) for row in data["members"] if row["handle"] == handle)
