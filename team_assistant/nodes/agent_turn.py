"""The agent-turn node — one LLM call plus tool-calling loop, per role.

Called from three different graph paths (member, manager, pending greeter).
The role determines which tool set is bound and which prompt template is used.
"""

from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from .. import memory, settings, store
from ..state import Caller, TeamState
from ..tools import tools_for
from ..tools.run import run_tool

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
PROMPTS = {"manager": "manager.md", "member": "member.md", "pending": "pending.md"}
MAX_TOOL_ITERATIONS = 6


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
    notes = memory.read(handle) if prompt_file != "pending.md" else ""
    return template.format(
        handle=handle,
        display_name=display_name,
        memory=notes or "(no memory yet)",
    )


def agent_turn(state: TeamState) -> dict:
    """Single agent turn: bind tools, run LLM+tool loop, return the final reply."""
    role = state.sender_role
    handle = state.sender_handle

    member = store.get_member(handle)
    display_name = member.display_name if member else handle

    caller = Caller(handle=handle)
    system_content = _render_system(PROMPTS[role], handle, display_name)

    if settings.llm_api_key():
        llm = _build_llm().bind_tools(tools_for(role))
    else:
        # Offline / test fallback: no LLM call, just echo the message.
        return {"reply": f"[offline mode] Received from {handle}: {state.incoming_text}"}

    messages = [
        SystemMessage(content=system_content),
        *state.messages,
        HumanMessage(content=state.incoming_text),
    ]

    for _ in range(MAX_TOOL_ITERATIONS):
        response: AIMessage = llm.invoke(messages)
        messages.append(response)
        tool_calls = getattr(response, "tool_calls", None) or []
        if not tool_calls:
            return {"reply": response.content, "messages": messages[1:]}  # drop system from persistence
        for call in tool_calls:
            messages.append(run_tool(call, caller))

    return {
        "reply": "Reached tool-call limit — try rephrasing or asking me to summarize.",
        "messages": messages[1:],
    }
