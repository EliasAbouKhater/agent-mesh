"""Asks the questions a few at a time, and only while the money surely covers the next one."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Executor, Future, wait
from decimal import Decimal

from .records import Question, Result

AT_ONCE = 3
ONE_QUESTION = Decimal("0.05")  # no question may cost more than this; the meter in ask.py keeps to it


def run(
    questions: list[Question], ask: Callable[[Question], Result], pool: Executor, money: Decimal,
    tell: Callable[[Result], None],
) -> tuple[list[Result], str]:
    """The results in the order of the questions, and why it stopped early (empty when it did not).

    What the questions under way could cost is kept back, so together they never go over `money`.
    """
    waiting = deque(questions)
    under_way: dict[Future[Result], Question] = {}
    results: dict[str, Result] = {}
    while waiting or under_way:
        while waiting and len(under_way) < AT_ONCE and money >= ONE_QUESTION * (len(under_way) + 1):
            question = waiting.popleft()
            under_way[pool.submit(ask, question)] = question
        if not under_way:
            break
        for future in wait(under_way, return_when=FIRST_COMPLETED).done:
            result = _result(future, under_way.pop(future))
            money -= result.cost_usd
            results[result.id] = result
            tell(result)
    stopped = ""
    if waiting:
        stopped = (
            f"Stopped before the money runs out: ${money:.4f} is left to spend, and one question may cost up to "
            f"${ONE_QUESTION}. Not asked: {', '.join(q.id for q in waiting)}."
        )
    return [results[q.id] for q in questions if q.id in results], stopped


def _result(future: Future[Result], question: Question) -> Result:
    """What came of one question. When its process died nobody knows the cost, so it counts as the most it may be."""
    try:
        return future.result()
    except Exception as error:
        return Result(
            id=question.id, question=question.question, known_answer=question.answer, known_pages=question.pages,
            outcome="failed", why_failed=type(error).__name__, cost_usd=ONE_QUESTION,
        )
