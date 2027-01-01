"""The loop of model answers and tool calls that the agent turn and the answer check share."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from ..data.records import Sender
from ..tools.run import run_tool

NOT_RUN = "Not run: this message reached its limit of tool calls."
UNREADABLE = "Not run: the arguments of this call could not be read."
ONLY_SEARCH = "Not run: only a search is possible now."


def _readable(response: AIMessage) -> tuple[AIMessage, set[str]]:
    """The answer with every tool call in a form that can be saved and sent again, and the IDs of the broken ones.

    A call whose arguments are not valid JSON would otherwise stay in the saved chat and break later requests.
    """
    if not response.invalid_tool_calls:
        return response, set()
    broken = [
        {"name": str(c["name"] or "unknown"), "args": {}, "id": str(c["id"] or "")}
        for c in response.invalid_tool_calls
    ]
    calls = [*response.tool_calls, *broken]
    return AIMessage(content=response.content, tool_calls=calls), {str(call["id"]) for call in broken}


def talk(
    llm: Any, before: Sequence[BaseMessage], turn: list[BaseMessage], sender: Sender, found: set[str] | None,
    limit: int, only: Collection[str] | None = None,
) -> bool:
    """Let the model answer, with at most `limit` tool calls, and add all of it to `turn`.

    False when it reached the limit without an answer. `only` names the tools that may run, None for all of them.
    """
    made = 0
    while made <= limit:
        response, broken = _readable(llm.invoke([*before, *turn]))
        turn.append(response)
        if not response.tool_calls:
            return True
        for call in response.tool_calls:  # every call gets an answer, also one that is not run
            made += 1
            if made > limit:
                turn.append(ToolMessage(content=NOT_RUN, tool_call_id=call["id"]))
            elif call["id"] in broken:
                turn.append(ToolMessage(content=UNREADABLE, tool_call_id=call["id"]))
            elif only is not None and call["name"] not in only:
                turn.append(ToolMessage(content=ONLY_SEARCH, tool_call_id=call["id"]))
            else:
                turn.append(run_tool(call, sender, found))
    return False
