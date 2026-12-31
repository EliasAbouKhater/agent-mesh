"""Finds what is close enough in meaning to a question. An empty result means it looked and found nothing."""

from __future__ import annotations

from dataclasses import dataclass

from . import store

# Cosine distance, 0 is the same meaning. Anything further away counts as not found.
MAX_DISTANCE = 0.62


@dataclass(frozen=True)
class Hit:
    page: str
    heading: str
    text: str
    distance: float


def nearest(name: str, query: str, limit: int) -> list[Hit]:
    """The closest pieces of one collection within MAX_DISTANCE, nearest first."""
    target = store.collection(name)
    try:
        count = target.count()
        if not count:
            if name == store.HANDBOOK:
                raise store.Unavailable("the handbook index is empty")
            return []
        found = target.query(query_embeddings=store.embed([query]), n_results=min(limit, count))
    except store.Unavailable:
        raise
    except Exception as error:
        raise store.Unavailable("the search failed") from error
    documents, metadatas, distances = found["documents"], found["metadatas"], found["distances"]
    assert documents is not None and metadatas is not None and distances is not None  # asked for by default
    return [
        Hit(str(about["page"]), str(about["heading"]), text, distance)
        for text, about, distance in zip(documents[0], metadatas[0], distances[0], strict=True)
        if distance <= MAX_DISTANCE
    ]
