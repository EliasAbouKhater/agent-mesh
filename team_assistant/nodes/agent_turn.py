"""The agent-turn node — the model's answer to one message, per role. What it says goes on to the answer check.

The role (manager, member or newcomer) determines which tool set is bound and which prompt template is used.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.types import Command
from pydantic import SecretStr

from .. import chats, citations, settings
from ..data import notes
from ..state import TeamState, TurnRole
from ..tools import client, tools_for
from ..tools.run import DOWN_NOTE, notes_left
from ..untrusted import RULE, as_data
from .talk import talk

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
PROMPTS = {"manager": "manager.md", "member": "member.md", "newcomer": "newcomer.md"}
MAX_TOOL_CALLS = 8  # per message
LIMIT_REPLY = (
    "I stopped: this message reached the limit of tool calls. What was already done stays done; "
    "ask me for one thing at a time."
)


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def build_llm() -> ChatOpenAI:
    """OpenAI-compatible client — works with DeepSeek, OpenAI, OpenRouter, Ollama."""
    return ChatOpenAI(
        model=settings.llm_model(),
        api_key=SecretStr(settings.llm_api_key()),
        base_url=settings.llm_base_url(),
        temperature=0.2,
    )


def system_message(state: TeamState, down: bool) -> SystemMessage:
    """The prompt of the role. The person's name and notes are text somebody wrote, so they go in as data."""
    kept = notes.read(state.handle) if state.handle else ""
    written = _load_prompt(PROMPTS[state.role]).format(
        handle=state.handle,
        display_name=as_data("display name", state.display_name),
        memory=as_data("notes", kept) if kept else "(no memory yet)",
    )
    if state.role != "newcomer":
        written += f"\n{citations.RULE}\n"
    written += f"\n{RULE}"
    if down:
        written += f"\n\n{DOWN_NOTE} Tell the user; nothing can be submitted until it is back."
    return SystemMessage(content=written)


def list_searches(role: TurnRole) -> list[dict] | None:
    """What the knowledge server offers right now, None when it can't be reached. A newcomer gets no search."""
    return [] if role == "newcomer" else client.list_tools()


def agent_turn(state: TeamState) -> Command[Literal["answer_check", "__end__"]]:
    """One message: the model answers, using tools up to the limit, with the earlier chat before it."""
    if not settings.llm_api_key():
        # Offline / test fallback: no LLM call, just echo the message.
        reply = f"[offline mode] Received from {state.handle or 'a newcomer'}: {state.incoming_text}"
        return Command(goto="__end__", update={"reply": reply})

    listed = list_searches(state.role)
    found = None if listed is None else {t["function"]["name"] for t in listed}
    llm = build_llm().bind_tools([*tools_for(state.role), *(listed or [])])

    history = chats.recent(state.messages)
    forgotten = [RemoveMessage(id=str(m.id)) for m in state.messages[: len(state.messages) - len(history)]]
    before = [system_message(state, down=listed is None), *history]  # the system prompt is never saved
    turn: list[BaseMessage] = [HumanMessage(content=state.incoming_text)]
    answered = talk(llm, before, turn, state.sender, found, MAX_TOOL_CALLS)
    if not answered:
        turn.append(AIMessage(content=LIMIT_REPLY))
    # What the person must know, whatever the model says.
    footnotes = [*([DOWN_NOTE] if listed is None else []), *notes_left(turn)]
    update = {"reply": str(turn[-1].content), "messages": [*forgotten, *turn], "footnotes": footnotes}
    return Command(goto="answer_check" if answered else "__end__", update=update)
