"""Runs one tool call of the model. Every tool call goes through here.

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
from . import tools_for

log = logging.getLogger("team_assistant.tools")


def run_tool(call: ToolCall, sender: Sender) -> ToolMessage:
    """The result of one tool call as a message for the model; a tool that fails never ends the turn."""
    member = members.by_sender(sender)
    allowed = {tool.name: tool for tool in tools_for(member.role if member else "newcomer")}
    tool = allowed.get(call["name"])
    if tool is None:
        result = f"'{call['name']}' is not allowed for this person. Nothing was done."
    else:
        caller = Caller(sender=sender, handle=member.handle if member else "")
        arguments: dict[str, object] = {**call["args"], "caller": caller}
        try:
            result = str(tool.invoke(arguments))
        except Refused as reason:
            result = f"Refused, nothing was changed: {reason}."
        except Exception as error:
            log.exception("tool %s failed", tool.name)
            result = f"Tool error, it did not work: {error}"
    return ToolMessage(content=result, tool_call_id=call["id"])
