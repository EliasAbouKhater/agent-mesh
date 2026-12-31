"""Questions and problems a member passes on to the manager."""

from __future__ import annotations

from . import outbox
from .records import Escalation, Sender
from .store_file import Refused, change, new_id, read


def everything() -> list[Escalation]:
    """All escalations, oldest first."""
    return [Escalation(**row) for row in read()["escalations"]]


def send(from_handle: str, message: str) -> Escalation:
    """Keep the escalation and put it in every manager's outbox, in one step."""
    with change() as data:
        managers = [m for m in data["members"] if m["role"] == "manager" and m["handle"] != from_handle]
        if not managers:
            raise Refused("there is no other manager to send this to")
        rows = data["escalations"]
        escalation = Escalation(id=new_id(rows, "E"), from_handle=from_handle, message=message)
        rows.append(escalation.model_dump(mode="json"))
        for manager in managers:
            outbox.put(data, Sender(**manager["sender"]), f"Escalation {escalation.id} from {from_handle}: {message}")
    return escalation
