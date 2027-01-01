"""Runs one tool call of the model. Every tool call goes through here, and its result goes back marked as data.

Two things are decided by code and never by the model:
- who is asking: the caller comes from the turn's state and replaces whatever the model sent for it;
- what they may do: the caller's role is looked up again now, not taken from the start of the turn.
"""

from __future__ import annotations

import logging

from langchain_core.messages import ToolCall, ToolMessage

from ..data import members
from ..data.db import Refused
from ..data.records import Sender
from ..state import Caller
from ..untrusted import as_data
from . import client, tools_for

log = logging.getLogger("team_assistant.tools")


# A tool message can carry a note as its artifact: the app puts it below the reply, the model may not say it.
DOWN_NOTE = "Note: the knowledge search is down right now, so the knowledge base could not be checked."


def run_tool(call: ToolCall, sender: Sender, found: set[str] | None) -> ToolMessage:
    """The result of one tool call as a message for the model; a tool that fails never ends the turn.

    `found` names the tools the knowledge server listed this turn, None when it could not be reached.
    """
    member = members.by_sender(sender)
    allowed = {tool.name: tool for tool in tools_for(member.role if member else "newcomer")}
    tool = allowed.get(call["name"])
    searching = tool is None and member is not None and (found is None or call["name"] in found)
    note: str | None = None
    try:
        if searching:
            answer = client.call(call["name"], call["args"])
            result = answer.model_dump_json()
            note = DOWN_NOTE if answer.status == "unavailable" else None
        elif tool is None:
            result = f"'{call['name']}' is not allowed for this person. Nothing was done."
        else:
            caller = Caller(sender=sender, handle=member.handle if member else "")
            arguments: dict[str, object] = {**call["args"], "caller": caller}
            # Invoked as a tool call, so a tool's note comes back with its result.
            ran = tool.invoke({"type": "tool_call", "name": tool.name, "args": arguments, "id": str(call["id"])})
            result, note = str(ran.content), ran.artifact
    except Refused as reason:
        result = f"Refused, nothing was changed: {reason}."
        note = DOWN_NOTE if isinstance(reason, client.SearchDown) else None
    except Exception as error:
        log.exception("tool %s failed", call["name"])
        result = f"Tool error, it did not work: {error}"
    return ToolMessage(content=as_data(call["name"], result), tool_call_id=call["id"], artifact=note)
