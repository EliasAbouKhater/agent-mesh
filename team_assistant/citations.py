"""What an answer from the knowledge base must say about its source, and how code checks that.

The check is about the page's name only: that a search of this message really returned it. A page that was returned
but does not hold the answer still passes.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import NamedTuple

NOT_FOUND = "I could not find that in the handbook."
NOT_CHECKED = "I could not check the handbook for that."
RULE = (
    "## Naming the source\n\n"
    "After `search_knowledge`, end your reply with a line `Source: <page>`: the `page` of the result that holds the "
    "answer, spelled as it is there, without its heading. Put `;` between several pages. If no result answers the "
    f"question, reply with exactly this sentence and nothing else: {NOT_FOUND} Never name a page that no search "
    "returned for the user's last message: search again instead. A reply that needs no search needs no source. "
    "The app checks this."
)

# Why a reply is not sent, in words for the model.
UNKNOWN_PAGE = "it names a source that is not exactly a page a search returned for this message"
NO_PAGE = "it does not name its source"
NO_SEARCH = "it says that nothing was found, but no search of the handbook was completed"

# A line that starts with "Source:", also bold or as a list item, or "(Source: ...)" anywhere. Not the word inside a
# sentence: "set the source: HDMI 2" is ordinary office talk.
LINE = re.compile(r"[\s>#*_•-]*sources?[*_\s]*:[*_\s]*(.*)", re.IGNORECASE)
IN_BRACKETS = re.compile(r"[(\[][*_\s]*sources?[*_\s]*:([^()\[\]]*)[)\]]", re.IGNORECASE)
BULLET = re.compile(r"\s*(?:[-*•]|\d+[.)])\s+")
NO_NAME = {"", "none", "n/a"}


class Verdict(NamedTuple):
    """The reply that may be sent, or why it may not."""

    reply: str
    wrong: str = ""


def canonical(name: str) -> str:
    """One spelling for a name: without case, markup, quotes, extra spaces and a full stop at the end."""
    return " ".join(re.sub(r"[*_`\[\]\"“”]", "", name).split()).rstrip(" .,").casefold()


def _written(reply: str) -> Iterator[str]:
    """Every text that stands where a source is named."""
    yield from IN_BRACKETS.findall(reply)
    lines = reply.splitlines()
    for number, line in enumerate(lines):
        found = LINE.fullmatch(line)
        if not found:
            continue
        if found.group(1).strip():
            yield found.group(1)
            continue
        below = "\n".join(lines[number + 1:]).lstrip("\n").splitlines()  # "Sources:" with the pages under it
        for entry in below:
            if not entry.strip():
                break
            yield BULLET.sub("", entry, count=1)


def _names(text: str, known: set[str]) -> Iterator[str]:
    """The single names in one such text. A page's own name can hold a comma or an "and", so a part is only split
    further while it is no known page as a whole."""
    for part in text.split(";"):
        if canonical(part) in known:
            yield canonical(part)
            continue
        for piece in part.split(","):
            piece = re.sub(r"^and\s+", "", piece.strip(), flags=re.IGNORECASE)
            whole = canonical(piece)
            yield from [whole] if whole in known else map(canonical, re.split(r"\s+and\s+", piece))


def named(reply: str, pages: Iterable[str]) -> set[str]:
    """The pages a reply names as its source, in their one spelling; `pages` are the names that are known."""
    known = {canonical(page) for page in pages}
    return {name for text in _written(reply) for name in _names(text, known)} - NO_NAME


def without_source(reply: str) -> str:
    """The reply without what it says about its source."""
    kept = [line for line in reply.splitlines() if not LINE.fullmatch(line)]
    return IN_BRACKETS.sub("", "\n".join(kept)).strip()


def check(reply: str, pages: Iterable[str], searched: bool, needed: bool) -> Verdict:
    """Hold a reply against the pages the searches of this message returned.

    `searched`: a search of the handbook was completed, so a source is needed. `needed`: it is needed anyway.
    """
    known = {canonical(page) for page in pages}
    sources = named(reply, known)
    if sources - known:
        return Verdict(reply, UNKNOWN_PAGE)
    if sources:
        return Verdict(reply)
    if canonical(NOT_FOUND) in canonical(reply):
        # Whatever else it says has no source, so only the sentence stays.
        return Verdict(NOT_FOUND) if searched else Verdict(reply, NO_SEARCH)
    return Verdict(reply, NO_PAGE if searched or needed else "")
