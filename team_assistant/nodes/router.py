"""Router node: finds out who sent the message. It runs first, for every message."""

from __future__ import annotations

from ..data import members
from ..state import TeamState


def router(state: TeamState) -> dict:
    """Fill in the sender's role and names; somebody who is not in the team is a newcomer."""
    member = members.by_sender(state.sender)
    if member is None:
        return {"role": "newcomer", "handle": "", "display_name": ""}
    return {"role": member.role, "handle": member.handle, "display_name": member.display_name}
