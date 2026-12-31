"""Typed state that flows through every LangGraph node.

The `TeamState` is the single source of truth per graph invocation. Nodes read
from it and return partial updates that LangGraph merges back in.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

Role = Literal["manager", "member", "pending"]


class Caller(BaseModel):
    """Who a tool works for. Set by code from the turn's state; the model neither sees nor fills it."""

    handle: str


class Membership(BaseModel):
    """One team member's registration record. Persisted in `data/team.json`."""

    handle: str  # e.g. "alice"
    role: Role
    display_name: str
    telegram_user_id: int | None = None
    joined_at: datetime | None = None
    requested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class JoinRequest(BaseModel):
    """A pending request to join the team — must be approved by the manager."""

    handle: str
    display_name: str
    telegram_user_id: int | None
    reason: str = ""
    requested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ContributionCandidate(BaseModel):
    """A knowledge entry a member wants to add to the shared knowledge base.

    Goes through: agent-detect → user-confirm → dedup-check → manager-approve.
    """

    author_handle: str
    title: str
    problem: str
    solution: str
    tags: list[str] = Field(default_factory=list)
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: Literal["pending", "approved", "rejected"] = "pending"
    manager_note: str = ""


class TeamState(BaseModel):
    """The state object that LangGraph threads through every node."""

    # Who this turn is for.
    sender_handle: str
    sender_role: Role

    # Incoming message + accumulated LLM conversation.
    incoming_text: str
    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # Routing decision made by the router node.
    route: Literal["manager", "member", "join_request", "unknown"] | None = None

    # Terminal output — what gets returned to the caller (CLI or Telegram).
    reply: str = ""
