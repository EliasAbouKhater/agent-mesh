"""Router node — decides which agent (or greeter) handles the incoming message.

The router looks the sender up in the store and picks a route based on role.
It runs first in every invocation.
"""

from __future__ import annotations

from .. import store
from ..state import TeamState


def router(state: TeamState) -> dict:
    """Populate `state.route` based on the sender's registration status."""
    member = store.get_member(state.sender_handle)
    if member is None:
        return {"route": "join_request", "sender_role": "pending"}
    if member.role == "manager":
        return {"route": "manager", "sender_role": "manager"}
    if member.role == "member":
        return {"route": "member", "sender_role": "member"}
    return {"route": "unknown"}


def route_selector(state: TeamState) -> str:
    """Edge condition used by LangGraph to pick the next node."""
    return state.route or "unknown"
