"""Messages from one person to another, kept until they are really delivered.

A message waits here until its reader writes something; it then goes out below that reply. The channel marks it
delivered after sending, so a reply that never got through leaves the message waiting.
"""

from __future__ import annotations

from .records import Notice, Sender
from .store_file import Refused, change, new_id, read


def put(data: dict, to: Sender, text: str) -> None:
    """Add a message inside a change that is already open, so it is written together with what it is about."""
    rows = data["outbox"]
    rows.append(Notice(id=new_id(rows, "N"), to=to, text=text).model_dump(mode="json"))


def waiting(reader: Sender) -> list[Notice]:
    """Messages this person has not received yet, oldest first."""
    notices = [Notice(**row) for row in read()["outbox"] if not row["delivered"]]
    return [n for n in notices if n.to == reader]


def mark_delivered(notice_ids: list[str]) -> None:
    """Call this after the messages were sent, never before."""
    if not notice_ids:
        return
    with change() as data:
        for row in data["outbox"]:
            if row["id"] in notice_ids:
                row["delivered"] = True


def send_to_team(from_handle: str, text: str) -> int:
    """A message to everyone but its sender; gives the number of people."""
    with change() as data:
        others = [row for row in data["members"] if row["handle"] != from_handle]
        if not others:
            raise Refused("there is nobody else in the team")
        for row in others:
            put(data, Sender(**row["sender"]), f"To the team, from {from_handle}: {text}")
    return len(others)
