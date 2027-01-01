"""The people in the team. A person is recognised by their channel identity, never by a name they give."""

from __future__ import annotations

import sqlite3

from .db import Refused, change, check, insert, nest_sender, query
from .records import Member, Sender, canonical_handle


def _member(row: sqlite3.Row) -> Member:
    return check(Member, **nest_sender(row, "sender"))


def everyone() -> list[Member]:
    """All members, the manager included."""
    return [_member(row) for row in query("SELECT * FROM members ORDER BY rowid")]


def by_sender(sender: Sender) -> Member | None:
    """The member behind a channel identity, or None for a newcomer."""
    rows = query("SELECT * FROM members WHERE channel = ? AND sender_id = ?", sender.channel, sender.sender_id)
    return _member(rows[0]) if rows else None


def by_handle(handle: str) -> Member | None:
    """The member with this handle, however it is typed, or None."""
    rows = query("SELECT * FROM members WHERE handle = ?", canonical_handle(handle))
    return _member(rows[0]) if rows else None


def add(member: Member) -> None:
    """Add a member; refuses a handle or a channel identity that is already in the team."""
    with change() as db:
        add_to(db, member)


def add_to(db: sqlite3.Connection, member: Member) -> None:
    """The same inside a change that is already open."""
    member = check(Member, **member.model_dump())
    if db.execute("SELECT 1 FROM members WHERE handle = ?", (member.handle,)).fetchone():
        raise Refused(f"the handle '{member.handle}' is taken")
    identity = (member.sender.channel, member.sender.sender_id)
    if db.execute("SELECT 1 FROM members WHERE channel = ? AND sender_id = ?", identity).fetchone():
        raise Refused("this person is already a member")
    row = member.model_dump(mode="json", exclude={"sender"})
    insert(db, "members", {**row, **member.sender.model_dump()})


def handle_in(db: sqlite3.Connection, sender: Sender) -> str:
    """The handle behind a channel identity, inside a change that is already open; empty for a newcomer."""
    identity = (sender.channel, sender.sender_id)
    row = db.execute("SELECT handle FROM members WHERE channel = ? AND sender_id = ?", identity).fetchone()
    return str(row["handle"]) if row else ""


def sender_in(db: sqlite3.Connection, handle: str) -> Sender:
    """Where a member writes from, inside a change that is already open."""
    row = db.execute("SELECT channel, sender_id FROM members WHERE handle = ?", (handle,)).fetchone()
    if row is None:
        raise Refused(f"there is no member '{handle}'")
    return check(Sender, **dict(row))
