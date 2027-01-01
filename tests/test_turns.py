"""One turn at a time per person: a second message waits, somebody else's does not."""

from __future__ import annotations

import threading

import pytest

from team_assistant.channels import contract
from team_assistant.state import Reply
from tests.conftest import person


@pytest.fixture
def held(monkeypatch):
    """Turns that wait for `release` when their text is "slow"; `started` lists the texts that began."""
    started: list[str] = []
    release = threading.Event()

    def invoke(_sender, text):
        started.append(text)
        if text == "slow":
            assert release.wait(30)
        return Reply(text=text)

    monkeypatch.setattr(contract, "invoke", invoke)
    yield started, release
    release.set()


def in_background(name: str, text: str, sent: list[str]) -> threading.Thread:
    message = contract.Message(sender=person(name), text=text)
    thread = threading.Thread(target=contract.deliver, args=(message, sent.append), daemon=True)
    thread.start()
    return thread


def test_the_same_person_waits_and_another_does_not(held):
    started, release = held
    sent: list[str] = []
    slow = in_background("alice", "slow", sent)
    second = in_background("alice", "second", sent)
    in_background("bob", "quick", sent).join(30)
    second.join(0.3)
    assert sent == ["quick"]
    assert "second" not in started
    release.set()
    slow.join(30)
    second.join(30)
    assert sent == ["quick", "slow", "second"]
