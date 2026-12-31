"""The house-rule check itself: it finds a setting nobody reads, however it is written."""

from __future__ import annotations

import pytest

from scripts.check_layout import unread_settings


@pytest.mark.parametrize("line", ["UNUSED=1", "UNUSED=", "# UNUSED=1", "export UNUSED=1", "  UNUSED = 1"])
def test_unread_setting_is_found(line):
    assert unread_settings(f"# a comment\nUSED=1\n{line}\n", ['import os\nos.environ.get("USED")']) == ["UNUSED"]


@pytest.mark.parametrize("code", ['os.environ.get("NAME", "")', 'os.environ["NAME"]', 'os.getenv("NAME")'])
def test_each_way_of_reading_counts(code):
    assert unread_settings("NAME=1", [code]) == []


@pytest.mark.parametrize("code", ['"""NAME is a setting."""', "# NAME", 'os.environ["NAME"] = "1"', 'x = "NAME"'])
def test_a_mention_is_not_a_read(code):
    assert unread_settings("NAME=1", [code]) == ["NAME"]
