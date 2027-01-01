"""Showing text one person wrote to another, so that only the app can start a new entry or line, or move a cursor."""

from __future__ import annotations

import unicodedata

# They turn the direction of the text around them, so a line can read differently from what it says.
DIRECTION = set("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def one_line(text: str) -> str:
    """The text on one line, for a place inside a line the app writes."""
    return " ".join(text.split())


def as_entry(text: str) -> str:
    """The text as one list entry that keeps its line breaks: every further line is indented."""
    return "- " + "\n  ".join(text.splitlines())


def printable(text: str) -> str:
    """The text without control codes, which could redraw a terminal; line breaks and tabs stay."""
    return "".join(c for c in text if c in "\n\t" or (unicodedata.category(c) != "Cc" and c not in DIRECTION))
