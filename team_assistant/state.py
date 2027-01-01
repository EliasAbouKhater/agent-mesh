"""The state of one message on its way through the graph.

Nodes read from it and return partial updates that LangGraph merges back in.
"""

from __future__ import annotations

from typing import Annotated, Literal

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from .data.records import Sender

TurnRole = Literal["manager", "member", "newcomer"]


class Caller(BaseModel):
    """Who a tool works for. Set by code from the turn's state; the model neither sees nor fills it."""

    sender: Sender
    handle: str = ""  # empty for a newcomer


class Reply(BaseModel):
    """What goes back to the sender. After sending it, the channel marks its messages as delivered."""

    text: str
    notice_ids: list[str] = Field(default_factory=list)


class TeamState(BaseModel):
    """What the nodes share while one message is answered."""

    # Set by the channel.
    sender: Sender
    incoming_text: str

    # Set by the router.
    role: TurnRole = "newcomer"
    handle: str = ""
    display_name: str = ""

    # The saved chat with the model, and what the sender gets back.
    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    reply: str = ""
    footnotes: list[str] = Field(default_factory=list)  # the app's own notes, shown below the reply
