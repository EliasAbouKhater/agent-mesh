"""Showing text one person wrote to another, so that only the app can start a new entry or line."""

from __future__ import annotations


def one_line(text: str) -> str:
    """The text on one line, for a place inside a line the app writes."""
    return " ".join(text.split())


def as_entry(text: str) -> str:
    """The text as one list entry that keeps its line breaks: every further line is indented."""
    return "- " + "\n  ".join(text.splitlines())
