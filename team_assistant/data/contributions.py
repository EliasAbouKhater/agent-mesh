"""Solutions members want to share: submitted once, decided once by the manager, whose answer goes to the author."""

from __future__ import annotations

from . import members, outbox
from .records import Contribution
from .store_file import change, new_id, read, undecided


def everything() -> list[Contribution]:
    """All contributions, decided ones included."""
    return [Contribution(**row) for row in read()["contributions"]]


def pending() -> list[Contribution]:
    """Contributions that wait for the manager."""
    return [c for c in everything() if c.status == "pending"]


def submit(author_handle: str, title: str, problem: str, solution: str, tags: list[str]) -> Contribution:
    """Put a solution in the queue."""
    with change() as data:
        rows = data["contributions"]
        contribution = Contribution(
            id=new_id(rows, "C"), author_handle=author_handle,
            title=title, problem=problem, solution=solution, tags=tags,
        )
        rows.append(contribution.model_dump(mode="json"))
    return contribution


def decide(contribution_id: str, approve: bool, note: str = "") -> Contribution:
    """Approve or reject a waiting contribution."""
    with change() as data:
        row = undecided(data["contributions"], contribution_id)
        row.update(status="approved" if approve else "rejected", manager_note=note)
        contribution = Contribution(**row)
        answer = f"Your contribution {contribution.id} '{contribution.title}' was {contribution.status}."
        outbox.put(data, members.sender_in(data, contribution.author_handle), f"{answer} Note: {note or 'none'}")
    return contribution
