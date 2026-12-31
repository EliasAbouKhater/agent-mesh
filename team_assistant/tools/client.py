"""The app's side of the MCP server: find its tools and call them, one server process per request.

A process of its own for each request reads the index as it is now, also right after a decision.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from .. import settings
from ..data.db import Refused
from .answer import Answer

SERVER_MODULE = "team_assistant.tools.server"
TIMEOUT_SECONDS = 60.0  # loading the embedding model takes a few of these
ROOT = Path(__file__).resolve().parents[2]
DOWN = "The knowledge search is down. This does not say whether an entry exists."

log = logging.getLogger("team_assistant.client")


class SearchDown(Refused):
    """Something was not done because the search could not run."""


def server() -> Any:
    """How to reach the server: started by us, talking over stdin and stdout. It gets no keys."""
    env = {"KNOWLEDGE_PATH": str(settings.knowledge_path().resolve()), "PYTHONPATH": str(ROOT)}
    return StdioTransport(sys.executable, ["-m", SERVER_MODULE], env=env, keep_alive=False)


def _ask(request: Callable[[Client], Awaitable[Any]]) -> Any:
    """One request on a new connection, in a thread of its own: the Telegram bot already runs an event loop."""

    async def connected() -> Any:
        async with Client(server(), timeout=TIMEOUT_SECONDS, init_timeout=TIMEOUT_SECONDS) as client:
            return await request(client)

    with ThreadPoolExecutor(max_workers=1) as thread:
        return thread.submit(asyncio.run, connected()).result()


def list_tools() -> list[dict] | None:
    """The server's tools in the form a chat model is given them; None when the server can't be reached."""
    try:
        tools = _ask(lambda client: client.list_tools())
    except Exception as error:
        log.warning("the knowledge server can't be reached: %s", error)
        return None
    return [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
        for t in tools
    ]


def call(name: str, arguments: dict) -> Answer:
    """One tool call. A server that can't be reached gives `unavailable`; a wrong call raises ValueError."""
    try:
        result = _ask(lambda client: client.call_tool(name, arguments, raise_on_error=False))
        if not result.is_error:
            return Answer.model_validate(result.structured_content)
    except Exception as error:
        log.warning("the knowledge server did not answer: %s", error)
        return Answer(status="unavailable", message=DOWN)
    raise ValueError(" ".join(getattr(part, "text", "") for part in result.content))
