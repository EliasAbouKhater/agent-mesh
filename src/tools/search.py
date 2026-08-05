"""Knowledge-base tools — hit the external maintenance-search service.

`search_knowledge` is what members call when they want to look up past
solutions. `check_similar` is the dedup helper used by the contribution flow
before submitting a new entry to the manager.

If `KNOWLEDGE_BACKEND_URL` is unset, both tools return an empty result set
rather than erroring — keeps the demo runnable offline.
"""

from __future__ import annotations

import os

import httpx
from langchain_core.tools import tool

KNOWLEDGE_BACKEND_URL = os.environ.get("KNOWLEDGE_BACKEND_URL", "").rstrip("/")
DEFAULT_TIMEOUT = 10.0


def _post_search(query: str, top_k: int) -> list[dict]:
    if not KNOWLEDGE_BACKEND_URL:
        return []
    try:
        r = httpx.post(
            f"{KNOWLEDGE_BACKEND_URL}/search",
            json={"query": query, "top_k": top_k},
            timeout=DEFAULT_TIMEOUT,
        )
        r.raise_for_status()
        return r.json().get("results", [])
    except (httpx.HTTPError, ValueError):
        return []


@tool
def search_knowledge(query: str, top_k: int = 5) -> str:
    """Search the shared knowledge base for solutions similar to `query`.

    Use this when a user describes a problem and you want to check whether
    someone has already solved it. Returns the top-k matches as a plain-text
    summary or a note that nothing was found.
    """
    hits = _post_search(query, top_k)
    if not hits:
        return "No matches found in the shared knowledge base."
    lines = [f"Top {len(hits)} match(es) for: {query}", ""]
    for i, h in enumerate(hits, 1):
        title = h.get("title") or h.get("equipment") or "(untitled)"
        problem = h.get("problem", "")[:200]
        solution = h.get("solution", "")[:200]
        lines.append(f"{i}. **{title}**")
        if problem:
            lines.append(f"   Problem: {problem}")
        if solution:
            lines.append(f"   Solution: {solution}")
        lines.append("")
    return "\n".join(lines)


@tool
def check_similar(title: str, problem: str, top_k: int = 3) -> str:
    """Check whether a proposed contribution overlaps with existing entries.

    Call this BEFORE submitting a new solution to the manager. Combines title
    and problem into a search query. If similar entries exist, consider whether
    the user's solution should update one of them instead of adding a duplicate.
    """
    query = f"{title}. {problem}"
    hits = _post_search(query, top_k)
    if not hits:
        return "No similar entries found — safe to submit as a new contribution."
    lines = [f"Found {len(hits)} potentially-similar entry/entries:", ""]
    for i, h in enumerate(hits, 1):
        title_h = h.get("title") or h.get("equipment") or "(untitled)"
        lines.append(f"{i}. **{title_h}** (id: {h.get('id', '?')})")
        if h.get("problem"):
            lines.append(f"   {h['problem'][:200]}")
        lines.append("")
    lines.append("If any of these overlap significantly, tell the user before submitting.")
    return "\n".join(lines)
