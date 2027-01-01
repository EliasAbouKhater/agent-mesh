"""The MCP server with the knowledge tools: `python -m team_assistant.tools.server` (stdio).

Only searches are here. Notes and admin tools stay inside the app, where code knows who is asking.
The app starts this server itself; any other MCP client can use it too.
"""

from __future__ import annotations

import logging
from typing import Annotated

from dotenv import load_dotenv
from fastmcp import FastMCP
from pydantic import Field

from .answer import Answer, Source

log = logging.getLogger("team_assistant.server")
mcp = FastMCP("team-knowledge")
Limit = Annotated[int, Field(ge=1, le=10)]
RESULTS = 8  # with 5, the piece that holds the answer was sometimes cut off behind others of its kind


def _search(collections: list[str], query: str, top_k: int, nothing: str) -> Answer:
    """The nearest pieces over the collections; any failure is `unavailable`."""
    try:
        from ..knowledge import search  # loaded only when something is searched, so listing is quick

        hits = [hit for name in collections for hit in search.nearest(name, query, top_k)]
    except Exception as error:
        log.warning("knowledge search failed: %s", error)
        why = f"The knowledge search is down ({error}). This does not say whether an entry exists."
        return Answer(status="unavailable", message=why)
    if not hits:
        return Answer(status="not_found", message=nothing)
    hits = sorted(hits, key=lambda hit: hit.distance)[:top_k]
    found = [Source(page=h.page, heading=h.heading, text=h.text) for h in hits]
    return Answer(status="found", message=f"{len(found)} result(s), closest first.", results=found)


@mcp.tool
def search_knowledge(query: str, top_k: Limit = RESULTS) -> Answer:
    """Search the team handbook and the approved solutions by meaning.

    Use it for any question about how the team works (leave, benefits, policies, meetings) or a problem
    somebody may have solved before. `query` is a full question, such as "How long is new parent leave?".
    Returns the closest pieces with their page, says that nothing was found, or that the search is down.
    """
    return _search(["handbook", "solutions"], query, top_k, "Nothing in the handbook or the solutions matches.")


@mcp.tool
def check_similar(title: str, problem: str, top_k: Limit = 3) -> Answer:
    """Look for approved solutions that already cover a problem. Call it before submitting a new one.

    Example: title="Projector shows no picture", problem="The meeting room screen stays black on HDMI".
    """
    return _search(["solutions"], f"{title}\nProblem: {problem}", top_k, "No similar approved solution.")


if __name__ == "__main__":
    load_dotenv()
    mcp.run(show_banner=False, log_level="ERROR")
