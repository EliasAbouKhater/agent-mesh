"""One message through the graph: each kind of sender gets the right role, and works without a key."""

from __future__ import annotations

import pytest

from team_assistant.graph import GRAPH, invoke
from tests.conftest import person


@pytest.mark.parametrize(("name", "role"), [("boss", "manager"), ("alice", "member"), ("stranger", "newcomer")])
def test_router_sets_the_role(team, name, role):
    assert GRAPH.invoke({"sender": person(name), "incoming_text": "hi"})["role"] == role


def test_offline_mode_answers_without_a_key(team):
    assert "offline mode" in invoke(person("alice"), "hi").text
    assert "offline mode" in invoke(person("stranger"), "hi").text
