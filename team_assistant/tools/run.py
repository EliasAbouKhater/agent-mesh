"""Runs one tool call of the model. Every tool call goes through here, and its result goes back marked as data.

Two things are decided by code and never by the model:
- who is asking: the caller comes from the turn's state and replaces whatever the model sent for it;
- what they may do: the caller's role is looked up again now, not taken from the start of the turn.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from typing import TypedDict

from langchain_core.messages import BaseMessage, ToolCall, ToolMessage

from ..data import audit, members
from ..data.db import Refused
from ..data.records import AuditResult, Sender
from ..state import Caller
from ..untrusted import as_data
from . import KNOWN_NAMES, SEARCH_NAMES, client, tools_for

log = logging.getLogger("team_assistant.tools")


# The app puts this note below the reply, as the model may not say it.
DOWN_NOTE = "Note: the knowledge search is down right now, so the knowledge base could not be checked."

# The argument that names what a tool is about. Only an ID, or the handle of a member, goes into the audit log.
ITEM_FIELDS = {
    "approve_join": "request_id", "reject_join": "request_id",
    "approve_contribution": "contribution_id", "reject_contribution": "contribution_id",
    "inspect_member": "handle",
}


class Trace(TypedDict):
    """What a call leaves for the app, as the artifact of its message; the model does not see it."""

    tool: str
    status: str  # of a search its own (found, not_found, unavailable), else how the call ended
    pages: list[str]  # what a search returned
    note: str  # for the person, empty for none


def traces(messages: Iterable[BaseMessage]) -> list[Trace]:
    """What the calls among these messages left; a call that was not run left nothing."""
    return [m.artifact for m in messages if isinstance(m, ToolMessage) and m.artifact]


def notes_left(messages: Iterable[BaseMessage]) -> list[str]:
    """The notes for the person among them."""
    return [trace["note"] for trace in traces(messages) if trace["note"]]


def _log_not_done(call: ToolCall, sender: Sender, found: set[str] | None, result: AuditResult) -> None:
    """Put a call that did nothing in the audit log, without a word the model made up."""
    name = call["name"] if call["name"] in KNOWN_NAMES | SEARCH_NAMES | (found or set()) else "unknown_tool"
    named = str(call["args"].get(ITEM_FIELDS.get(name, ""), ""))
    item = named.strip().lstrip("#").upper()
    try:
        if not re.fullmatch(r"[JC][0-9]{1,18}", item):
            member = members.by_handle(named)
            item = member.handle if member else ""
        audit.record(sender, name, item, result)
    except Exception:  # nothing was done, so the turn can go on
        log.exception("a call that was %s is missing in the audit log", result)


def run_tool(call: ToolCall, sender: Sender, found: set[str] | None) -> ToolMessage:
    """The result of one tool call as a message for the model; a tool that fails never ends the turn.

    `found` names the tools the knowledge server listed this turn, None when it could not be reached.
    """
    member = members.by_sender(sender)
    allowed = {tool.name: tool for tool in tools_for(member.role if member else "newcomer")}
    tool = allowed.get(call["name"])
    # Whether a call is allowed never depends on the server being up, so a refusal is told and logged as one.
    searches = SEARCH_NAMES if found is None else found
    searching = tool is None and member is not None and call["name"] in searches
    note = status = ""
    pages: list[str] = []
    ended: AuditResult = "done"  # what was done is logged where it is written
    try:
        if searching:
            answer = client.call(call["name"], call["args"])
            result = answer.model_dump_json()
            status, pages = answer.status, [source.page for source in answer.results]
            if answer.status == "unavailable":
                ended, note = "failed", DOWN_NOTE
        elif tool is None:
            result = f"'{call['name']}' is not allowed for this person. Nothing was done."
            ended = "not_allowed"
        else:
            caller = Caller(sender=sender, handle=member.handle if member else "")
            arguments: dict[str, object] = {**call["args"], "caller": caller}
            result = str(tool.invoke(arguments))
    except Refused as reason:
        ended = "refused"
        result = f"Refused, nothing was changed: {reason}."
        note = DOWN_NOTE if isinstance(reason, client.SearchDown) else ""
    except Exception as error:
        log.exception("tool %s failed", call["name"])
        ended = "failed"
        result = f"Tool error, it did not work: {error}"
    if ended != "done":
        _log_not_done(call, sender, found, ended)
    left = Trace(tool=call["name"], status=status or ended, pages=pages, note=note)
    return ToolMessage(content=as_data(call["name"], result), tool_call_id=call["id"], artifact=left)
