"""Self-managed memory tools — an agent can read and extend its own notes.

The `handle` argument is bound at graph-invocation time by wrapping these
tools in a per-agent partial. In the raw LangChain form the LLM must pass it
explicitly; the graph passes the current agent's handle from state.
"""

from __future__ import annotations

from langchain_core.tools import tool

from .. import memory


@tool
def read_own_memory(handle: str) -> str:
    """Return the agent's persistent notes about the user and their work.

    Pass your own `handle` (e.g. 'member_alpha'). Use this at the start of a
    turn if you need to recall past context that isn't in the current thread.
    """
    content = memory.read(handle)
    return content or "(empty — no notes yet)"


@tool
def update_own_memory(handle: str, note: str) -> str:
    """Append a durable fact to the agent's memory file.

    Only save non-trivial facts: user preferences, machines they work on,
    recurring problems, location. Do NOT save conversational fluff or
    ephemeral state.
    """
    memory.append(handle, note)
    return f"Saved note to {handle}'s memory."
