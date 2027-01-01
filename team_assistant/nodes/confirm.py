"""Confirm node: the manager's own yes to a prepared action, read by code before any model sees the message.

Any other message goes on to the assistant, and drops what waited: a yes always answers the last thing shown.
"""

from __future__ import annotations

import re
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from .. import approvals
from ..data import actions, audit
from ..data.db import Refused
from ..state import TeamState

# "yes A3", also with a comma, a # or a full stop; a yes without an ID is only a question which one
YES = re.compile(r"\s*yes\b[\s,:]*(?:#?(a[0-9]{1,18}))?[\s.!]*", re.IGNORECASE)


def confirm(state: TeamState) -> Command[Literal["agent_turn", "__end__"]]:
    """Do what the manager said yes to and end here, or pass the message on."""
    said = YES.fullmatch(state.incoming_text)
    if said and said.group(1):
        return _answered(state, said.group(1).upper())
    waiting = actions.waiting(state.sender)
    if said and waiting:
        audit.record(state.sender, "confirm", waiting.id, "refused")
        reply = f"Nothing was done yet: a yes counts only with the ID, as `yes {waiting.id}`."
        return Command(goto="__end__", update={"reply": reply})
    actions.drop(state.sender)
    return Command(goto="agent_turn")


def _answered(state: TeamState, action_id: str) -> Command[Literal["agent_turn", "__end__"]]:
    """The result for the person; the saved chat gets it without what others wrote, as the model reads that."""
    try:
        reply = approvals.confirm(state.sender, action_id)
        saved = f"{action_id} was done."
    except Refused as reason:
        reply = f"Nothing was done: {reason}."
        saved = f"Nothing was done for {action_id}."
        audit.record(state.sender, "confirm", action_id, "refused")
    messages = [HumanMessage(content=state.incoming_text), AIMessage(content=saved)]
    return Command(goto="__end__", update={"reply": reply, "messages": messages})
