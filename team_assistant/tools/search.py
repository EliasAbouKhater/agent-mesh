"""Knowledge-base tools: ask the knowledge search service.

`search_knowledge` looks something up, `check_similar` looks for duplicates before a solution is submitted.
A search ends in one of three ways, and the model is told which: found, nothing there, or could not check.
"""

from __future__ import annotations

import logging

import httpx
from langchain_core.tools import tool

from .. import settings
from ..text import one_line

TIMEOUT_SECONDS = 10.0
COULD_NOT_CHECK = "Could not check the knowledge base: {why}. Tell the user; this does not say whether an entry exists."

log = logging.getLogger("team_assistant.search")


class SearchUnavailable(Exception):
    """The search did not run, so nothing is known about the answer. The text says why."""


def _search(query: str, top_k: int) -> list[dict]:
    """The entries the service found; an empty list means it looked and found nothing."""
    url = settings.knowledge_backend_url()
    if not url:
        raise SearchUnavailable("no search service is set up")
    try:
        response = httpx.post(f"{url}/search", json={"query": query, "top_k": top_k}, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        answer = response.json()
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        log.warning("knowledge search failed: %s", error)
        raise SearchUnavailable("the search service did not answer properly") from error
    hits = answer.get("results") if isinstance(answer, dict) else None
    if not isinstance(hits, list) or not all(isinstance(hit, dict) for hit in hits):
        raise SearchUnavailable("the search service sent an answer in an unknown form")
    return hits


def _describe(number: int, hit: dict) -> str:
    """One entry as text for the model."""
    lines = [f"{number}. **{one_line(str(hit.get('title') or '(untitled)'))}** (id: {one_line(str(hit.get('id', '?')))})"]
    for name in ("problem", "solution"):
        if hit.get(name):
            lines.append(f"   {name.title()}: {one_line(str(hit[name]))[:200]}")
    return "\n".join(lines)


@tool
def search_knowledge(query: str, top_k: int = 5) -> str:
    """Search the shared knowledge base for solutions similar to `query`.

    Use this when a user describes a problem and you want to check whether
    someone has already solved it. Returns the best matches, says that nothing
    was found, or says that it could not check.
    """
    try:
        hits = _search(query, top_k)
    except SearchUnavailable as error:
        return COULD_NOT_CHECK.format(why=error)
    if not hits:
        return "No matches found in the shared knowledge base."
    return "\n".join([f"{len(hits)} match(es) for: {query}", *(_describe(n, h) for n, h in enumerate(hits, 1))])


@tool
def check_similar(title: str, problem: str, top_k: int = 3) -> str:
    """Check whether a solution overlaps with existing entries.

    Call this BEFORE submitting a new solution to the manager. If similar
    entries exist, consider whether the user's solution should update one of
    them instead of adding a duplicate. It can also say that it could not check.
    """
    try:
        hits = _search(f"{title}. {problem}", top_k)
    except SearchUnavailable as error:
        return COULD_NOT_CHECK.format(why=error)
    if not hits:
        return "No similar entries found: safe to submit as a new contribution."
    found = [f"{len(hits)} similar entry/entries:", *(_describe(n, h) for n, h in enumerate(hits, 1))]
    return "\n".join([*found, "If any of these overlap significantly, tell the user before submitting."])
