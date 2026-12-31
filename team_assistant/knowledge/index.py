"""Writes the index: all of it from the handbook pages and the approved solutions, updated in place, or one new one."""

from __future__ import annotations

from collections.abc import Callable

from ..data import contributions
from ..data.records import Contribution
from . import store
from .pages import all_pieces

Entry = tuple[str, str, dict]  # ID, text to search, page and heading


def _fill(name: str, read: Callable[[], list[Entry]]) -> int:
    """Make a collection hold what `read` gives, in place, so nothing is ever missing in between; gives how many.

    The IDs held are noted before the source is read: an entry added meanwhile is never taken for a stale one.
    """
    client = store.client()
    new = name not in [c.name for c in client.list_collections()]
    target = client.get_or_create_collection(name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None)
    try:
        held = target.get(include=[])["ids"]
        entries = read()
        if entries:
            ids, documents, metadatas = (list(column) for column in zip(*entries, strict=True))
            target.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=store.embed(documents))
        stale = sorted(set(held) - {entry[0] for entry in entries})
        if stale:
            target.delete(ids=stale)
    except BaseException:
        if new:
            client.delete_collection(name)  # left empty it would read as "nothing found"
        raise
    return len(entries)


def _solution(c: Contribution) -> Entry:
    document = f"{c.title}\nProblem: {c.problem}\nSolution: {c.solution}"
    return c.id, document, {"page": f"Solution {c.id}", "heading": c.title}


def add_solution(contribution: Contribution) -> None:
    """Make one approved solution searchable."""
    identity, document, about = _solution(contribution)
    target = store.collection(store.SOLUTIONS)
    target.upsert(ids=[identity], documents=[document], metadatas=[about], embeddings=store.embed([document]))


def _approved() -> list[Entry]:
    return [_solution(c) for c in contributions.everything() if c.status == "approved"]


def build() -> tuple[int, int]:
    """Bring both collections up to date; gives how many pieces and solutions they hold."""
    pieces = all_pieces()
    if not pieces:
        raise store.Unavailable("there are no handbook pages to index")
    numbered: dict[str, int] = {}
    entries = []
    for piece in pieces:
        numbered[piece.page] = numbered.get(piece.page, 0) + 1
        about = {"page": piece.page, "heading": piece.heading}
        entries.append((f"{piece.page}#{numbered[piece.page]}", f"{piece.page}: {piece.heading}\n{piece.text}", about))
    return _fill(store.HANDBOOK, lambda: entries), _fill(store.SOLUTIONS, _approved)
