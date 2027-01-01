"""The records the app keeps, each with its rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Role = Literal["manager", "member"]
Status = Literal["pending", "approved", "rejected"]
Channel = Literal["cli", "telegram", "web"]
AuditResult = Literal["prepared", "done", "refused", "not_allowed", "failed"]

# Somebody's name in the team. One spelling only, and safe as a file name.
HANDLE_PATTERN = r"^[a-z][a-z0-9_]{1,30}$"
Handle = Annotated[str, StringConstraints(pattern=HANDLE_PATTERN)]


# Text somebody has to fill in.
Filled = Annotated[str, StringConstraints(pattern=r"\S")]
NoteText = Annotated[str, StringConstraints(pattern=r"\S", max_length=1_000)]


def canonical_handle(typed: str) -> str:
    """The one spelling of a handle that is stored and compared."""
    return typed.strip().lower()


def now() -> datetime:
    """The time records are stamped with."""
    return datetime.now(timezone.utc)


class Sender(BaseModel):
    """Who a message came from: an ID that counts only inside its channel. The channel is set by its own code."""

    model_config = ConfigDict(frozen=True)

    channel: Channel
    sender_id: Filled


class Member(BaseModel):
    """Somebody in the team."""

    handle: Handle
    role: Role
    display_name: Filled
    sender: Sender
    joined_at: datetime = Field(default_factory=now)


class JoinRequest(BaseModel):
    """Somebody who wants to join; the manager decides."""

    id: str  # J1, J2, ...
    handle: Handle
    display_name: Filled
    sender: Sender
    reason: str = ""
    requested_at: datetime = Field(default_factory=now)
    status: Status = "pending"
    manager_note: str = ""


class Contribution(BaseModel):
    """A solved problem a member wants to share; the manager decides."""

    id: str  # C1, C2, ...
    author_handle: Handle
    title: Filled
    problem: Filled
    solution: Filled
    tags: list[str] = Field(default_factory=list)
    submitted_at: datetime = Field(default_factory=now)
    status: Status = "pending"
    manager_note: str = ""


class Escalation(BaseModel):
    """Something a member passed on to the manager."""

    id: str  # E1, E2, ...
    from_handle: Handle
    message: Filled
    sent_at: datetime = Field(default_factory=now)


class Note(BaseModel):
    """A lasting fact an assistant keeps about its person."""

    id: str  # T1, T2, ...
    handle: Handle
    text: NoteText
    created_at: datetime = Field(default_factory=now)


class Action(BaseModel):
    """Something the manager's assistant prepared; it is done only when the manager says yes to its ID."""

    id: str  # A1, A2, ...
    by: Sender
    kind: Literal["approve_join", "reject_join", "approve_contribution", "reject_contribution", "broadcast"]
    item_id: str = ""  # J1 or C1; empty for a broadcast
    text: str = ""  # the note, the reason or the message to the team
    shown: Filled  # what the manager reads before saying yes
    prepared_at: datetime = Field(default_factory=now)
    status: Literal["waiting", "done", "dropped"] = "waiting"


class Notice(BaseModel):
    """A message that waits for its reader."""

    id: str  # N1, N2, ...
    to: Sender
    text: Filled
    created_at: datetime = Field(default_factory=now)
    delivered: bool = False


class AuditEntry(BaseModel):
    """One line of the audit log. The patterns leave no room for anybody's words."""

    id: str  # L1, L2, ...
    at: datetime = Field(default_factory=now)
    by: Sender
    handle: Annotated[str, StringConstraints(pattern=rf"{HANDLE_PATTERN}|^$")]  # empty for a newcomer
    action: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,40}$")]
    item_id: Annotated[str, StringConstraints(pattern=rf"^[A-Z][0-9]{{1,18}}$|{HANDLE_PATTERN}|^$")] = ""
    result: AuditResult
