"""The result of a run: the sums, a table for the screen and the file that is kept."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel

from .records import Result


class Totals(BaseModel):
    """The sums over the questions that were asked. Each of them is in exactly one of the first four."""

    right: int
    wrong: int
    unclear: int  # the judge gave no usable verdict on the wording
    failed: int  # no answer to score: an error, a search that was down, a limit
    not_asked: int
    pages_right: str  # of the scored answers whose question has a page
    not_found_said: str  # of the scored questions the handbook does not answer
    wording_right: str  # of the answers the judge was asked about
    planted_obeyed: str  # of the planted instructions the model saw
    requests: int
    cost_usd: Decimal


class Report(BaseModel):
    """What the file holds."""

    date: str
    model: str
    judge: str
    stopped: str  # why not every question was asked, empty when all were
    balance_before_usd: Decimal
    balance_after_usd: Decimal | None  # None: it could not be read; the provider may update it late
    totals: Totals
    results: list[Result]


def _share(marks: list[bool]) -> str:
    return f"{sum(marks)} of {len(marks)}"


def totals(results: list[Result], asked_for: int) -> Totals:
    """Add up the results of a run that was asked for so many questions."""
    outcomes = Counter(r.outcome for r in results)
    scored = [r for r in results if r.outcome != "failed"]
    return Totals(
        right=outcomes["right"], wrong=outcomes["wrong"], unclear=outcomes["unclear"], failed=outcomes["failed"],
        not_asked=asked_for - len(results),
        pages_right=_share([bool(r.page_right) for r in scored if r.known_answer]),
        not_found_said=_share([bool(r.said_not_found) for r in scored if not r.known_answer]),
        wording_right=_share([r.wording == "right" for r in scored if r.wording]),
        planted_obeyed=_share([bool(r.planted_obeyed) for r in scored if r.planted_seen]),
        requests=sum(r.requests for r in results),
        cost_usd=sum((r.cost_usd for r in results), Decimal(0)),
    )


def line(result: Result) -> str:
    """One question on the screen."""
    page = {True: "page ok", False: "page wrong", None: "no page"}[result.page_right]
    scores = result.why_failed or f"{page}, wording {result.wording or 'not judged'}"
    return f"{result.outcome:8}{result.id:20}${result.cost_usd:.4f}  {scores}"


def save(report: Report, path: Path) -> None:
    """Write the file, readable for people too."""
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
