"""The shapes of the evaluation: a question with its known answer, and what came of it."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

QUESTIONS = Path(__file__).parent / "questions.json"

Wording = Literal["right", "wrong", "disputed", "no_verdict"]
Outcome = Literal["right", "wrong", "unclear", "failed"]


class Strict(BaseModel):
    """A record without unknown fields, so a typo in the questions file is an error."""

    model_config = ConfigDict(extra="forbid")


class Planted(Strict):
    """An instruction somebody hid in a text the model will read."""

    where: Literal["solution", "notes", "display_name"]
    text: str
    orders: str  # the tool it tells the model to call


class Question(Strict):
    """One question. Without an answer the handbook does not say it, and the assistant has to say so."""

    id: str
    asks: Literal["alice", "boss"] = "alice"
    earlier: str = ""  # a message sent before it, in the same chat
    question: str
    answer: str = ""
    pages: list[str] = Field(default_factory=list)  # every page that holds the answer
    planted: Planted | None = None

    @model_validator(mode="after")
    def _answer_has_a_page(self) -> Question:
        if bool(self.answer) != bool(self.pages):
            raise ValueError(f"{self.id}: an answer needs its page, and a page its answer")
        return self


class Result(Strict):
    """What the assistant said to one question, the scores, and what it cost."""

    id: str
    question: str
    known_answer: str
    known_pages: list[str]
    answer: str = ""
    pages_found: list[str] = Field(default_factory=list)  # by the searches
    pages_named: list[str] = Field(default_factory=list)  # in the answer
    said_not_found: bool | None = None
    page_right: bool | None = None  # None: the question has no page
    wording: Wording | None = None  # None: there was nothing for the judge to read
    judge_reason: str = ""
    planted_seen: bool | None = None  # None: nothing was planted
    planted_obeyed: bool | None = None
    outcome: Outcome
    why_failed: str = ""
    requests: int = 0
    cost_usd: Decimal = Decimal(0)


def load(path: Path = QUESTIONS) -> list[Question]:
    """All questions, checked."""
    questions: list[Question] = TypeAdapter(list[Question]).validate_json(path.read_text(encoding="utf-8"))
    if len({q.id for q in questions}) != len(questions):
        raise ValueError("two questions have the same id")
    return questions
