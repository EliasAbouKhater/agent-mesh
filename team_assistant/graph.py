"""The path of one message: router -> confirm -> agent_turn -> answer_check, in the sender's saved chat.

The router finds out who is asking. A manager's yes to a prepared action ends at confirm, without a model. The
agent turn picks the prompt and the tools for the role, and the answer check holds its reply against what the
searches returned. What a tool may do is decided in the tools and the data layer, not here.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from . import approvals, chats
from .data import actions, members, outbox
from .data.records import Sender
from .nodes.agent_turn import agent_turn
from .nodes.answer_check import answer_check
from .nodes.confirm import confirm
from .nodes.router import router
from .state import Reply, TeamState
from .text import as_entry


def build_workflow():
    """The nodes and the way between them."""
    workflow = StateGraph(TeamState)
    workflow.add_node("router", router)
    workflow.add_node("confirm", confirm)  # names the next node itself
    workflow.add_node("agent_turn", agent_turn)  # this one too
    workflow.add_node("answer_check", answer_check)
    workflow.add_edge(START, "router")
    workflow.add_edge("router", "confirm")
    workflow.add_edge("answer_check", END)
    return workflow


# Built once; compiled for each message with a checkpointer on the database.
WORKFLOW = build_workflow()


def run_turn(sender: Sender, text: str) -> dict:
    """One message through the graph; the state is saved when the turn is over, so never half a turn."""
    member = members.by_sender(sender)
    with chats.saver() as checkpointer:
        graph = WORKFLOW.compile(checkpointer=checkpointer)
        config = chats.thread(sender, member.handle if member else "")
        state = graph.invoke(TeamState(sender=sender, incoming_text=text), config, durability="exit")
        chats.drop_older(checkpointer, config)
        return state


def invoke(sender: Sender, text: str) -> Reply:
    """Send one message, get the reply. Below it the app adds its own notes, each once, and what waits for this
    person: an action that needs their yes, and messages from others."""
    state = run_turn(sender, text)
    answer = "\n\n".join([state.get("reply", ""), *dict.fromkeys(state.get("footnotes", []))])
    waiting = actions.waiting(sender)
    if waiting:
        answer = f"{answer}\n\n{approvals.question(waiting)}"
    notices = outbox.waiting(sender)
    if notices:
        answer = "\n\n".join([answer, "Messages for you:", *(as_entry(notice.text) for notice in notices)])
    return Reply(text=answer, notice_ids=[notice.id for notice in notices])
