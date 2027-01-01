"""The answer-check node: an answer from the knowledge base names a page that a search really returned.

The rule is in `citations.py`. A reply that breaks it goes back to the model once. When that does not help, the
person gets an honest sentence instead of the reply.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from .. import chats, citations
from ..state import TeamState
from ..tools.run import DOWN_NOTE, notes_left, traces
from . import agent_turn
from .talk import talk

log = logging.getLogger("team_assistant.answer_check")

MAX_REPAIR_CALLS = 2
REPAIR = (
    "This is the app, not the user. Your last reply was not sent, because {why}. Reply to the user's message again. "
    f"You can search again, at most {MAX_REPAIR_CALLS} times; no other tool runs now. End with a line "
    "`Source: <page>`, with a page that a search returned for this message. If none of them answers the question, "
    f"reply with exactly this sentence: {citations.NOT_FOUND}"
)
STAYS_DONE = "What was already done for this message stays done."


def _checked(reply: str, turn: Sequence[BaseMessage], needed: bool) -> citations.Verdict:
    """The reply held against what the tools of this message left behind."""
    left = traces(turn)
    pages = [page for trace in left for page in trace["pages"]]
    return citations.check(reply, pages, _searched(turn), needed)


def _searched(turn: Sequence[BaseMessage]) -> bool:
    """Whether the handbook was really looked at: a search that failed or was down does not count."""
    return any(t["tool"] == "search_knowledge" and t["status"] in ("found", "not_found") for t in traces(turn))


def _repair(
    state: TeamState, earlier: list[BaseMessage], turn: list[BaseMessage], why: str
) -> tuple[list[BaseMessage], list[str]]:
    """The model's second try: what was said and searched in it, and the app's notes from it.

    When its last message is no answer, there was none.
    """
    listed = agent_turn.list_searches(state.role)
    found = None if listed is None else {t["function"]["name"] for t in listed}
    again: list[BaseMessage] = [HumanMessage(content=REPAIR.format(why=why))]
    try:
        llm = agent_turn.build_llm()
        before = [agent_turn.system_message(state, down=listed is None), *chats.recent(earlier), *turn]
        # Only searches run, so nothing is sent or submitted twice.
        talk(llm.bind_tools(listed) if listed else llm, before, again, state.sender, found,
             MAX_REPAIR_CALLS, only=found or ())
    except Exception:  # the turn itself worked, so the person still gets an honest reply
        log.exception("the second try for an answer failed")
    return again, [*([DOWN_NOTE] if listed is None else []), *notes_left(again)]


def answer_check(state: TeamState) -> dict:
    """Let the reply pass, or replace it: by the second try, or by a sentence that claims nothing."""
    start = max(i for i, message in enumerate(state.messages) if isinstance(message, HumanMessage))
    earlier, turn = state.messages[:start], state.messages[start:]
    verdict = _checked(state.reply, turn, needed=False)
    again: list[BaseMessage] = []
    notes: list[str] = []
    if verdict.wrong:
        again, notes = _repair(state, earlier, turn, verdict.wrong)
        last = again[-1]
        answered = isinstance(last, AIMessage) and not last.tool_calls
        # Taking the source away does not make the same claim better, so now one is needed in any case.
        verdict = _checked(str(last.content) if answered else "", [*turn, *again], needed=True)
    reply = verdict.reply
    if verdict.wrong:
        reply = citations.NOT_FOUND if _searched([*turn, *again]) else citations.NOT_CHECKED
    if not again and reply == state.reply:
        return {}
    if reply in (citations.NOT_FOUND, citations.NOT_CHECKED) and any(t["status"] == "done" for t in traces(turn)):
        reply = f"{reply} {STAYS_DONE}"  # the reply that told about it is gone
    # The saved chat keeps what the person got, in the place of the reply they did not get.
    messages = [AIMessage(content=reply, id=turn[-1].id)]
    return {"reply": reply, "messages": messages, "footnotes": [*state.footnotes, *notes]}
