"""The agent-turn node — the model's calls and tool calls for one message, per role.

The role (manager, member or newcomer) determines which tool set is bound and which prompt template is used.
"""

from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from .. import chats, settings
from ..data import notes
from ..state import TeamState
from ..tools import client, tools_for
from ..tools.run import DOWN_MARK, run_tool

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
PROMPTS = {"manager": "manager.md", "member": "member.md", "newcomer": "newcomer.md"}
MAX_TOOL_CALLS = 8  # per message
NOT_RUN = "Not run: this message reached its limit of tool calls."
UNREADABLE = "Not run: the arguments of this call could not be read."
LIMIT_REPLY = (
    "I stopped: this message reached the limit of tool calls. What was already done stays done; "
    "ask me for one thing at a time."
)
DOWN_NOTE = "Note: the knowledge search is down right now, so the knowledge base could not be checked."


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _build_llm() -> ChatOpenAI:
    """OpenAI-compatible client — works with DeepSeek, OpenAI, OpenRouter, Ollama."""
    return ChatOpenAI(
        model=settings.llm_model(),
        api_key=SecretStr(settings.llm_api_key()),
        base_url=settings.llm_base_url(),
        temperature=0.2,
    )


def _render_system(prompt_file: str, handle: str, display_name: str) -> str:
    template = _load_prompt(prompt_file)
    kept = notes.read(handle) if handle else ""
    return template.format(
        handle=handle,
        display_name=display_name,
        memory=kept or "(no memory yet)",
    )


def _readable(response: AIMessage) -> tuple[AIMessage, set[str]]:
    """The answer with every tool call in a form that can be saved and sent again, and the IDs of the broken ones.

    A call whose arguments are not valid JSON would otherwise stay in the saved chat and break later requests.
    """
    if not response.invalid_tool_calls:
        return response, set()
    broken = [
        {"name": str(c["name"] or "unknown"), "args": {}, "id": str(c["id"] or "")}
        for c in response.invalid_tool_calls
    ]
    calls = [*response.tool_calls, *broken]
    return AIMessage(content=response.content, tool_calls=calls), {str(call["id"]) for call in broken}


def agent_turn(state: TeamState) -> dict:
    """One message: the model answers, using tools up to the limit, with the earlier chat before it."""
    system_content = _render_system(PROMPTS[state.role], state.handle, state.display_name)

    if not settings.llm_api_key():
        # Offline / test fallback: no LLM call, just echo the message.
        return {"reply": f"[offline mode] Received from {state.handle or 'a newcomer'}: {state.incoming_text}"}

    # A newcomer gets no search. For the others the server says at run time what it offers.
    listed = [] if state.role == "newcomer" else client.list_tools()
    found = None if listed is None else {t["function"]["name"] for t in listed}
    if listed is None:
        system_content += f"\n\n{DOWN_NOTE} Tell the user; nothing can be submitted until it is back."
    llm = _build_llm().bind_tools([*tools_for(state.role), *(listed or [])])

    history = chats.recent(state.messages)
    forgotten = [RemoveMessage(id=str(m.id)) for m in state.messages[: len(state.messages) - len(history)]]
    before = [SystemMessage(content=system_content), *history]  # the system prompt is never saved
    turn: list = [HumanMessage(content=state.incoming_text)]
    made = 0

    def finished(reply: str) -> dict:
        """The reply, with a line from the app when the search could not run; the model may not say it."""
        down = found is None or any(getattr(m, "artifact", None) == DOWN_MARK for m in turn)
        return {"reply": f"{reply}\n\n{DOWN_NOTE}" if down else reply, "messages": [*forgotten, *turn]}

    while made <= MAX_TOOL_CALLS:
        response, broken = _readable(llm.invoke([*before, *turn]))
        turn.append(response)
        if not response.tool_calls:
            return finished(str(response.content))
        for call in response.tool_calls:  # every call gets an answer, also one that is not run
            made += 1
            if made > MAX_TOOL_CALLS:
                turn.append(ToolMessage(content=NOT_RUN, tool_call_id=call["id"]))
            elif call["id"] in broken:
                turn.append(ToolMessage(content=UNREADABLE, tool_call_id=call["id"]))
            else:
                turn.append(run_tool(call, state.sender, found))

    turn.append(AIMessage(content=LIMIT_REPLY))
    return finished(LIMIT_REPLY)
