"""The one shape of every answer of the knowledge tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Source(BaseModel):
    """One piece that was found, with where it comes from."""

    page: str  # a handbook page, or "Solution C1"
    heading: str
    text: str


class Answer(BaseModel):
    """What a search ends in. `unavailable` means it could not look, never that nothing is there."""

    status: Literal["found", "not_found", "unavailable"]
    message: str
    results: list[Source] = Field(default_factory=list)
