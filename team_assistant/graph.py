"""The path of one message: START -> router -> agent_turn -> END.

The router finds out who is asking, the agent turn picks the prompt and the tools for that role. What a tool
may do is decided in the tools and the data layer, not here.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .data.records import Sender
from .nodes.agent_turn import agent_turn
from .nodes.router import router
from .state import TeamState


def build_graph():
    """Compile the graph."""
    workflow = StateGraph(TeamState)
    workflow.add_node("router", router)
    workflow.add_node("agent_turn", agent_turn)
    workflow.add_edge(START, "router")
    workflow.add_edge("router", "agent_turn")
    workflow.add_edge("agent_turn", END)
    return workflow.compile()


# Built once, used for every message.
GRAPH = build_graph()


def invoke(sender: Sender, text: str) -> str:
    """Send one message, get the reply."""
    return GRAPH.invoke(TeamState(sender=sender, incoming_text=text)).get("reply", "")
