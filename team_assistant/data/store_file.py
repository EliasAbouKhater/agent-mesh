"""The JSON file behind the records: read it, or change it as one step.

Kept simple on purpose: one file, written whole and swapped in at once. The lock works inside one process.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from .. import settings

_LOCK = Lock()


class Refused(Exception):
    """A request the rules don't allow. The text says why; nothing was written."""


def read() -> dict:
    """Everything in the store, as it is now."""
    path = settings.store_path()
    if not path.exists():
        return {name: [] for name in ("members", "join_requests", "contributions", "escalations", "outbox")}
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def change() -> Iterator[dict]:
    """Check and write in one step: `with change() as data`. An error inside means nothing is written."""
    with _LOCK:
        data = read()
        yield data
        path = settings.store_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
            json.dump(data, tmp, indent=2)
        Path(tmp.name).replace(path)


def new_id(rows: list[dict], letter: str) -> str:
    """The next fixed ID of a list, such as J3. Rows are never removed, so an ID is never used again."""
    return f"{letter}{len(rows) + 1}"


def undecided(rows: list[dict], item_id: str) -> dict:
    """The row with this ID, to decide on; refuses one that is not there or already decided."""
    wanted = item_id.strip().lstrip("#").upper()
    row = next((r for r in rows if r["id"] == wanted), None)
    if row is None:
        raise Refused(f"there is no {wanted or 'item without an ID'}")
    if row["status"] != "pending":
        raise Refused(f"{wanted} was already {row['status']}")
    return row
