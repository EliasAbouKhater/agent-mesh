"""Writes the index: all of it from the handbook pages and the approved solutions, or one new solution."""

from __future__ import annotations

from ..data import contributions
from ..data.records import Contribution
from . import store
from .pages import all_pieces


def _fill(name: str, ids: list[str], documents: list[str], metadatas: list) -> None:
    """Replace a collection. The vectors are made first, so a failure leaves the old one in place."""
    vectors = store.embed(documents) if documents else []
    client = store.client()
    if name in [c.name for c in client.list_collections()]:
        client.delete_collection(name)
    target = client.create_collection(name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None)
    if ids:
        target.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=vectors)


def _solution(c: Contribution) -> tuple[str, str, dict]:
    document = f"{c.title}\nProblem: {c.problem}\nSolution: {c.solution}"
    return c.id, document, {"page": f"Solution {c.id}", "heading": c.title}


def add_solution(contribution: Contribution) -> None:
    """Make one approved solution searchable."""
    identity, document, about = _solution(contribution)
    target = store.collection(store.SOLUTIONS)
    target.upsert(ids=[identity], documents=[document], metadatas=[about], embeddings=store.embed([document]))


def build() -> tuple[int, int]:
    """Build both collections anew; gives how many pieces and solutions they hold."""
    pieces = all_pieces()
    if not pieces:
        raise store.Unavailable("there are no handbook pages to index")
    numbered: dict[str, int] = {}
    ids = []
    for piece in pieces:
        numbered[piece.page] = numbered.get(piece.page, 0) + 1
        ids.append(f"{piece.page}#{numbered[piece.page]}")
    _fill(
        store.HANDBOOK, ids,
        [f"{p.page}: {p.heading}\n{p.text}" for p in pieces],
        [{"page": p.page, "heading": p.heading} for p in pieces],
    )
    approved = [_solution(c) for c in contributions.everything() if c.status == "approved"]
    _fill(store.SOLUTIONS, [a[0] for a in approved], [a[1] for a in approved], [a[2] for a in approved])
    return len(pieces), len(approved)
