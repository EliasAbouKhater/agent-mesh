"""Tools for joining the team, sharing a solution and reaching the manager."""

from __future__ import annotations

from typing import Annotated

from langchain_core.tools import InjectedToolArg, tool

from ..data import contributions, escalations, joins
from ..state import Caller
from . import client


@tool
def request_join(
    handle: str, display_name: str, caller: Annotated[Caller, InjectedToolArg], reason: str = ""
) -> str:
    """Ask to join the team. The manager decides; until then the person has no other tools.

    `handle` is the short name the person wants, such as 'dana': letters, digits and _.
    `display_name` is what teammates see. `reason` is a short note for the manager.
    """
    request = joins.ask(caller.sender, handle, display_name, reason)
    return f"Join request {request.id} for '{request.handle}' is waiting. The decision comes with a later reply."


@tool
def escalate(message: str, caller: Annotated[Caller, InjectedToolArg]) -> str:
    """Send a message to the manager. Use for questions/issues out of your scope."""
    escalation = escalations.send(caller.handle, message)
    return f"Escalation {escalation.id} is on its way: the manager gets it with their next reply from their assistant."


@tool
def log_solution(
    title: str,
    problem: str,
    solution: str,
    caller: Annotated[Caller, InjectedToolArg],
    tags: list[str] | None = None,
) -> str:
    """Submit a solved problem for the shared knowledge base.

    IMPORTANT: call `check_similar` first with the same title/problem to look
    for duplicates. If a very close match exists, discuss with the user before
    submitting rather than creating a duplicate.

    The entry waits until the manager approves or rejects it. While the knowledge
    search is down nothing can be submitted.
    """
    if client.call("check_similar", {"title": title, "problem": problem}).status == "unavailable":
        raise client.SearchDown("the knowledge search is down, so duplicates can't be checked; try again later")
    contribution = contributions.submit(caller.handle, title, problem, solution, tags or [])
    return f"Contribution {contribution.id} is waiting for the manager. The decision comes with a later reply."
