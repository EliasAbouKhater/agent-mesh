"""The app's own tools, grouped by who can call them.

The knowledge searches are not here: members and managers find them on the MCP server (see `client.py`).
"""

from langchain_core.tools import BaseTool

from ..state import TurnRole
from .admin import (
    approve_contribution,
    approve_join,
    broadcast,
    inspect_member,
    list_audit_log,
    list_escalations,
    list_pending_contributions,
    list_pending_joins,
    reject_contribution,
    reject_join,
)
from .member import escalate, log_solution, request_join
from .memory_tool import read_own_memory, update_own_memory

MEMBER_TOOLS = [
    log_solution,
    escalate,
    read_own_memory,
    update_own_memory,
]

MANAGER_TOOLS = [
    *MEMBER_TOOLS,
    list_pending_joins,
    approve_join,
    reject_join,
    list_pending_contributions,
    approve_contribution,
    reject_contribution,
    list_escalations,
    broadcast,
    inspect_member,
    list_audit_log,
]

NEWCOMER_TOOLS = [request_join]  # available before joining the team


def tools_for(role: TurnRole) -> list[BaseTool]:
    """The tools a role may use: the model is offered these, and only these run."""
    return {"manager": MANAGER_TOOLS, "member": MEMBER_TOOLS, "newcomer": NEWCOMER_TOOLS}[role]


KNOWN_NAMES = frozenset(tool.name for tool in [*MANAGER_TOOLS, *NEWCOMER_TOOLS])
SEARCH_NAMES = frozenset({"search_knowledge", "check_similar"})  # what counts as a search while the server is down


__all__ = ["KNOWN_NAMES", "MANAGER_TOOLS", "MEMBER_TOOLS", "NEWCOMER_TOOLS", "SEARCH_NAMES", "tools_for"]
