"""An assistant's notes about its person: added one at a time, shown again in every prompt."""

from __future__ import annotations

from ..text import one_line
from . import audit, members
from .db import change, check, insert, query
from .records import Note

MAX_PROMPT_CHARS = 8_000  # the newest notes that fit go into the prompt


def read(handle: str) -> str:
    """This person's notes as a list, oldest first; empty if there are none."""
    lines: list[str] = []
    size = 0
    for row in query("SELECT * FROM notes WHERE handle = ? ORDER BY n DESC", handle):
        note = check(Note, id=f"T{row['n']}", handle=row["handle"], text=row["text"], created_at=row["created_at"])
        line = f"- [{note.created_at:%Y-%m-%d %H:%M}] {note.text}\n"
        size += len(line)
        if size > MAX_PROMPT_CHARS:
            break
        lines.append(line)
    return "".join(reversed(lines))


def append(handle: str, text: str) -> None:
    """Keep one fact. It is stored as one line, so it can never look like several notes."""
    draft = check(Note, id="", handle=handle, text=one_line(text))
    with change() as db:
        number = insert(db, "notes", draft.model_dump(mode="json", exclude={"id"}))
        audit.add(db, members.sender_in(db, handle), "update_own_memory", f"T{number}", "done")
