"""LangGraph assembly — the mesh state graph.

Flow:

    START
      ↓
    router  (decides: manager / member / join_request)
      ↓
    agent_turn  (single node, tool-set + prompt selected by role)
      ↓
    END

The graph is deliberately thin: role-based routing + one agent turn. All
tool orchestration (tool calls, dedup checks, approval writes) happens
INSIDE the tool implementations, which are LangGraph-agnostic. That keeps the
graph readable and the tools reusable outside of LangGraph.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .nodes.agent_turn import agent_turn
from .nodes.router import route_selector, router
from .state import MeshState


def build_graph():
    """Compile and return the mesh graph. Cached at module scope by the caller."""
    workflow = StateGraph(MeshState)

    workflow.add_node("router", router)
    workflow.add_node("agent_turn", agent_turn)

    workflow.add_edge(START, "router")
    workflow.add_conditional_edges(
        "router",
        route_selector,
        {
            "manager": "agent_turn",
            "member": "agent_turn",
            "join_request": "agent_turn",
            "unknown": END,
        },
    )
    workflow.add_edge("agent_turn", END)

    return workflow.compile()


# Module-level singleton — build once, invoke many times.
GRAPH = build_graph()


def invoke(handle: str, text: str) -> str:
    """Convenience wrapper — send one message, get the reply."""
    initial = MeshState(sender_handle=handle, sender_role="pending", incoming_text=text)
    result = GRAPH.invoke(initial)
    return result.get("reply", "")
