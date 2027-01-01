"""Messages from one person to another, kept until they are really delivered.

A message waits here until its reader writes something; it then goes out below that reply. The channel marks it
delivered after sending, so a reply that never got through leaves the message waiting.
"""

from __future__ import annotations

import sqlite3

from .db import Refused, change, check, insert, nest_sender, query
from .records import Notice, Sender


def put(db: sqlite3.Connection, to: Sender, text: str) -> None:
    """Add a message inside a change that is already open, so it is written together with what it is about."""
    draft = check(Notice, id="", to=to, text=text)
    row = draft.model_dump(mode="json", exclude={"id", "to"})
    insert(db, "outbox", {**row, **draft.to.model_dump()})


def _notice(row: sqlite3.Row) -> Notice:
    fields = nest_sender(row, "to")
    return check(Notice, id=f"N{fields.pop('n')}", **fields)


def waiting(reader: Sender) -> list[Notice]:
    """Messages this person has not received yet, oldest first."""
    sql = "SELECT * FROM outbox WHERE delivered = 0 AND channel = ? AND sender_id = ? ORDER BY n"
    return [_notice(row) for row in query(sql, reader.channel, reader.sender_id)]


def mark_delivered(notice_ids: list[str]) -> None:
    """Call this after the messages were sent, never before."""
    if not notice_ids:
        return
    with change() as db:
        db.executemany("UPDATE outbox SET delivered = 1 WHERE n = ?", [(int(i.removeprefix("N")),) for i in notice_ids])


def send_to_team(db: sqlite3.Connection, from_handle: str, text: str) -> int:
    """A message to everyone but its sender, inside a change that is already open; gives the number of people."""
    others = db.execute("SELECT channel, sender_id FROM members WHERE handle != ?", (from_handle,)).fetchall()
    if not others:
        raise Refused("there is nobody else in the team")
    for row in others:
        put(db, check(Sender, **dict(row)), f"To the team, from {from_handle}: {text}")
    return len(others)
