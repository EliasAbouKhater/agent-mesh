"""The SQLite database behind the records: its tables, reading, and changing as one step.

Every change takes the write lock before it reads, so what it checks is still true when it writes,
also with several processes on one file. IDs are counted by the database and never used twice.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .. import settings

BUSY_SECONDS = 10.0  # how long a writer waits for another one

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS members (handle TEXT PRIMARY KEY, role TEXT NOT NULL, display_name TEXT NOT NULL,
       channel TEXT NOT NULL, sender_id TEXT NOT NULL, joined_at TEXT NOT NULL, UNIQUE (channel, sender_id))""",
    """CREATE TABLE IF NOT EXISTS join_requests (n INTEGER PRIMARY KEY AUTOINCREMENT, handle TEXT NOT NULL,
       display_name TEXT NOT NULL, channel TEXT NOT NULL, sender_id TEXT NOT NULL, reason TEXT NOT NULL,
       requested_at TEXT NOT NULL, status TEXT NOT NULL, manager_note TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS contributions (n INTEGER PRIMARY KEY AUTOINCREMENT, author_handle TEXT NOT NULL,
       title TEXT NOT NULL, problem TEXT NOT NULL, solution TEXT NOT NULL, tags TEXT NOT NULL,
       submitted_at TEXT NOT NULL, status TEXT NOT NULL, manager_note TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS escalations (n INTEGER PRIMARY KEY AUTOINCREMENT, from_handle TEXT NOT NULL,
       message TEXT NOT NULL, sent_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS notes (n INTEGER PRIMARY KEY AUTOINCREMENT, handle TEXT NOT NULL,
       text TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS outbox (n INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT NOT NULL,
       sender_id TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL, delivered INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS actions (n INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT NOT NULL,
       sender_id TEXT NOT NULL, kind TEXT NOT NULL, item_id TEXT NOT NULL, text TEXT NOT NULL, shown TEXT NOT NULL,
       prepared_at TEXT NOT NULL, status TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS audit (n INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, channel TEXT NOT NULL,
       sender_id TEXT NOT NULL, handle TEXT NOT NULL, action TEXT NOT NULL, item_id TEXT NOT NULL,
       result TEXT NOT NULL)""",
    """CREATE TRIGGER IF NOT EXISTS audit_stays BEFORE UPDATE ON audit
       BEGIN SELECT RAISE(ABORT, 'the audit log is only added to'); END""",
    """CREATE TRIGGER IF NOT EXISTS audit_is_kept BEFORE DELETE ON audit
       BEGIN SELECT RAISE(ABORT, 'the audit log is only added to'); END""",
)

Record = TypeVar("Record", bound=BaseModel)


class Refused(Exception):
    """A request the rules don't allow. The text says why; nothing was written."""


def check(model: type[Record], **fields: Any) -> Record:
    """A record that passes its rules; a broken one is refused with the reason."""
    try:
        return model(**fields)
    except ValidationError as error:
        why = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        raise Refused(f"not a valid {model.__name__} ({why})") from error


def nest_sender(row: sqlite3.Row, name: str) -> dict[str, Any]:
    """A row's fields, with its two sender columns put together under `name`, as the records have them."""
    fields = dict(row)
    fields[name] = {"channel": fields.pop("channel"), "sender_id": fields.pop("sender_id")}
    return fields


def mark_decided(db: sqlite3.Connection, table: str, number: int, status: str, note: str) -> None:
    """Keep the manager's decision on a row that `undecided_row` gave out, inside the same change."""
    db.execute(f"UPDATE {table} SET status = ?, manager_note = ? WHERE n = ?", (status, note, number))


def connect() -> sqlite3.Connection:
    """A new connection, with the tables in place."""
    path = settings.database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=BUSY_SECONDS, isolation_level=None, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    for statement in SCHEMA:
        connection.execute(statement)
    return connection


def query(sql: str, *values: Any) -> list[sqlite3.Row]:
    """The rows of one SELECT."""
    connection = connect()
    try:
        return connection.execute(sql, values).fetchall()
    finally:
        connection.close()


@contextmanager
def change() -> Iterator[sqlite3.Connection]:
    """Check and write in one step: `with change() as db`. An error inside means nothing is written."""
    connection = connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.execute("COMMIT")
    finally:
        connection.close()  # closing without the commit rolls everything back


def insert(db: sqlite3.Connection, table: str, values: dict[str, Any]) -> int:
    """Write one new row; gives the number the database counted for it. Table and names come from code only."""
    names, marks = ", ".join(values), ", ".join("?" for _ in values)
    cursor = db.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", tuple(values.values()))
    return int(cursor.lastrowid or 0)


def undecided_row(db: sqlite3.Connection, table: str, letter: str, item_id: str) -> sqlite3.Row:
    """The row with this ID, such as J3, to decide on; refuses one that is not there or already decided."""
    wanted = item_id.strip().lstrip("#").upper()
    number = wanted.removeprefix(letter)
    row = None
    if wanted.startswith(letter) and number.isascii() and number.isdigit() and len(number) < 19:
        row = db.execute(f"SELECT * FROM {table} WHERE n = ?", (int(number),)).fetchone()
    if row is None:
        raise Refused(f"there is no {wanted or 'item without an ID'}")
    if row["status"] != "pending":
        raise Refused(f"{wanted} was already {row['status']}")
    return row
