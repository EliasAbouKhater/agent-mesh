"""The agent-turn node — one LLM call plus tool-calling loop, per role.

Called from three different graph paths (member, manager, pending greeter).
The role determines which tool set is bound and which prompt template is used.
"""

from __future__ import annotations

import os
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from .. import memory, store
from ..state import MeshState
from ..tools import MANAGER_TOOLS, MEMBER_TOOLS, PUBLIC_TOOLS

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
MAX_TOOL_ITERATIONS = 6


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _build_llm() -> ChatOpenAI:
    """OpenAI-compatible client — works with DeepSeek, OpenAI, OpenRouter, Ollama."""
    return ChatOpenAI(
        model=os.environ.get("LLM_MODEL", "deepseek-chat"),
        api_key=SecretStr(os.environ.get("LLM_API_KEY", "")),
        base_url=os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        temperature=0.2,
    )


def _resolve_tools_and_prompt(role: str, handle: str) -> tuple[list, str]:
    if role == "manager":
        return MANAGER_TOOLS, "manager.md"
    if role == "member":
        return MEMBER_TOOLS, "member.md"
    return PUBLIC_TOOLS, "pending.md"


def _render_system(prompt_file: str, handle: str, display_name: str) -> str:
    template = _load_prompt(prompt_file)
    notes = memory.read(handle) if prompt_file != "pending.md" else ""
    return template.format(
        handle=handle,
        display_name=display_name,
        memory=notes or "(no memory yet)",
    )


def _run_tool(tools_by_name: dict, call: dict) -> ToolMessage:
    name = call["name"]
    args = call.get("args", {}) or {}
    tool = tools_by_name.get(name)
    if not tool:
        return ToolMessage(content=f"Unknown tool: {name}", tool_call_id=call["id"])
    try:
        result = tool.invoke(args)
    except Exception as e:
        result = f"Tool error: {e}"
    return ToolMessage(content=str(result), tool_call_id=call["id"])


def agent_turn(state: MeshState) -> dict:
    """Single agent turn: bind tools, run LLM+tool loop, return the final reply."""
    role = state.sender_role
    handle = state.sender_handle

    member = store.get_member(handle)
    display_name = member.display_name if member else handle

    tools, prompt_file = _resolve_tools_and_prompt(role, handle)
    tools_by_name = {t.name: t for t in tools}

    system_content = _render_system(prompt_file, handle, display_name)

    if os.environ.get("LLM_API_KEY"):
        llm = _build_llm().bind_tools(tools)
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
            messages.append(_run_tool(tools_by_name, call))

    return {
        "reply": "Reached tool-call limit — try rephrasing or asking me to summarize.",
        "messages": messages[1:],
    }
