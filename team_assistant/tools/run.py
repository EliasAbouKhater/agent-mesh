"""Runs one tool call of the model. Every tool call goes through here.

Two things are decided by code and never by the model:
- who is asking: the caller comes from the turn's state and replaces whatever the model sent for it;
- what they may do: the caller's role is looked up again now, not taken from the start of the turn.
"""

from __future__ import annotations

import logging

from langchain_core.messages import ToolMessage

from .. import store
from ..state import Caller
from . import tools_for

log = logging.getLogger("team_assistant.tools")


def run_tool(call: dict, caller: Caller) -> ToolMessage:
    """The result of one tool call as a message for the model; a tool that fails never ends the turn."""
    member = store.get_member(caller.handle)
    allowed = {tool.name: tool for tool in tools_for(member.role if member else "pending")}
    tool = allowed.get(call["name"])
    if tool is None:
        result = f"'{call['name']}' is not allowed for this person. Nothing was done."
    else:
        try:
            result = str(tool.invoke({**(call.get("args") or {}), "caller": caller}))
        except Exception as error:
            log.exception("tool %s failed", tool.name)
            result = f"Tool error, it did not work: {error}"
    return ToolMessage(content=result, tool_call_id=call["id"])
