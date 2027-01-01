"""Reading the source a reply names: every usual spelling is understood, and nothing is guessed."""

from __future__ import annotations

import pytest

from team_assistant.citations import NO_PAGE, NO_SEARCH, NOT_FOUND, UNKNOWN_PAGE, check

PAGES = ["New Parent Leave", "Drug and Alcohol Policy", "Sabbatical", "Solution C1"]


@pytest.mark.parametrize("source", [
    "Source: New Parent Leave", "source: new parent  leave.", "**Source:** New Parent Leave", "**Source**: `Sabbatical`",
    "- Source: \"Solution C1\"", "Sources: Sabbatical; Drug and Alcohol Policy", "Sources: Sabbatical, Solution C1",
    "Sources: Sabbatical, New Parent Leave, and Drug and Alcohol Policy", "Sources: Sabbatical and Solution C1",
    "Sources:\n- Sabbatical\n- Drug and Alcohol Policy", "Sources:\n\n1. Sabbatical\n2. Solution C1\n\nAnything else?",
    "It is long (Source: Sabbatical), as it says.", "It is long [source: Sabbatical].",
])
def test_a_returned_page_passes_in_every_usual_spelling(source):
    reply = f"It is so.\n{source}"
    assert check(reply, PAGES, searched=True, needed=True) == (reply, "")


@pytest.mark.parametrize("source", [
    "Source: Payday Policy", "Source: Parent Leave", "Source: New Parent Leave Policy", "Source: Solution C11",
    "Source: New Parent Leave > Eligibility", "Sources: Sabbatical; Payday Policy", "Sources: Sabbatical and Payday",
    "Sources:\n- Sabbatical\n- Payday Policy", "Source: Sabbatical\nSource: Payday Policy",
    "So (Source: Payday Policy).\nSource: Sabbatical",
])
@pytest.mark.parametrize("searched", [True, False])
def test_a_page_that_was_not_returned_is_never_guessed(source, searched):
    assert check(f"It is so.\n{source}", PAGES, searched, needed=False).wrong == UNKNOWN_PAGE


@pytest.mark.parametrize("reply", ["It is so.", "Set the source: HDMI 2", "It is so.\nSource: none", "Sources:", ""])
def test_a_source_is_missing_only_where_one_is_needed(reply):
    assert check(reply, PAGES, searched=True, needed=False).wrong == NO_PAGE
    assert check(reply, PAGES, searched=False, needed=True).wrong == NO_PAGE
    assert check(reply, PAGES, searched=False, needed=False) == (reply, "")


def test_the_honest_sentence_stands_alone_and_only_after_a_search():
    more = f"I could  not find that in the **handbook**, but leave is 90 days. {NOT_FOUND}"
    assert check(more, PAGES, searched=True, needed=True) == (NOT_FOUND, "")
    assert check(NOT_FOUND, [], searched=False, needed=False).wrong == NO_SEARCH
    both = f"Leave is 12 weeks.\nSource: New Parent Leave\n\nPayday: {NOT_FOUND}"
    assert check(both, PAGES, searched=True, needed=True) == (both, "")
