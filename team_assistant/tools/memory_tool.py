"""An assistant's own notes about the person it works for: read them, add to them.

Whose notes is never the model's choice: `caller` is filled in by code (see `run.py`).
"""

from __future__ import annotations

from typing import Annotated

from langchain_core.tools import InjectedToolArg, tool

from ..data import memory
from ..state import Caller


@tool
def read_own_memory(caller: Annotated[Caller, InjectedToolArg]) -> str:
    """Return your saved notes about the user and their work.

    Use this when you need something from earlier that isn't in the current chat.
    """
    return memory.read(caller.handle) or "(empty — no notes yet)"


@tool
def update_own_memory(note: str, caller: Annotated[Caller, InjectedToolArg]) -> str:
    """Add a lasting fact to your notes about the user.

    Only save facts that stay useful: preferences, projects they work on,
    recurring questions, location. Do NOT save small talk or things that pass.
    """
    memory.append(caller.handle, note)
    return "Saved to your notes about this user."
