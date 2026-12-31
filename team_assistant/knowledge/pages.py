"""Cuts the handbook pages into pieces for the index: one per heading, a long one in several parts."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

PAGES_DIR = Path(__file__).resolve().parents[2] / "handbook" / "pages"
MAX_CHARS = 1000  # about what the embedding model reads of one text

HEADING = re.compile(r"^(#{1,6})\s*(.*?)\s*$")


@dataclass(frozen=True)
class Piece:
    """A part of one page, with the headings it stands under."""

    page: str
    heading: str
    text: str


def plain(markdown: str) -> str:
    """The words without link addresses and HTML tags; a table row becomes one line."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"<tr>(.*?)</tr>", lambda row: " ".join(re.sub(r"<[^>]*>", " ", row[1]).split()), text, flags=re.S)
    text = re.sub(r"</?[a-zA-Z][^>]*>", "", text)
    return "\n".join(line.strip() for line in text.splitlines())


def parts(text: str) -> Iterator[str]:
    """The text in parts of at most MAX_CHARS, cut between lines, a longer line between words."""
    part = ""
    for line in filter(None, text.splitlines()):
        for word_number, word in enumerate(line.split()):
            if part and len(part) + 1 + len(word) > MAX_CHARS:
                yield part
                part = word
            else:
                part = f"{part}{' ' if word_number else chr(10)}{word}" if part else word
    if part:
        yield part


def split(page: str, markdown: str) -> list[Piece]:
    """The pieces of one page. A heading with no text of its own gives none."""
    pieces: list[Piece] = []
    headings: list[tuple[int, str]] = []
    body: list[str] = []

    def close() -> None:
        heading = " > ".join(title for _, title in headings) or page
        pieces.extend(Piece(page, heading, part) for part in parts(plain("\n".join(body))))
        body.clear()

    for line in markdown.splitlines():
        found = HEADING.match(line)
        if not found:
            body.append(line)
            continue
        close()
        level = len(found[1])
        headings[:] = [kept for kept in headings if kept[0] < level]
        headings.append((level, found[2]))
    close()
    return pieces


def all_pieces() -> list[Piece]:
    """Every piece of every page, always in the same order."""
    pieces = []
    for path in sorted(PAGES_DIR.glob("*.md")):
        pieces += split(path.stem, path.read_text(encoding="utf-8"))
    return pieces
