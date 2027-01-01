"""One chat that every channel has to carry: join, approve, ask, contribute, decide.

A channel brings two things: `sender_of(name)`, who that name is there, and `turn(name, *script, text=...)`, which
sends one message of theirs through the channel with a scripted model and gives that model back with `.reply`.
"""

from __future__ import annotations

from collections.abc import Callable

from team_assistant.data import contributions, members, outbox
from team_assistant.data.records import Member, Sender
from team_assistant.tools.answer import Answer
from tests.fake_model import FakeModel

QUESTION = {"query": "How long is new parent leave?"}
SOLUTION = {"title": "Projector", "problem": "No picture in the meeting room", "solution": "Use HDMI 2"}


def run(sender_of: Callable[[str], Sender], turn: Callable[..., FakeModel]) -> None:
    """Play the whole chat and check what each person got and what was kept."""
    members.add(Member(handle="boss", role="manager", display_name="Boss", sender=sender_of("boss")))

    asked = turn("dana", [("request_join", {"handle": "dana", "display_name": "Dana"})], "asked")
    assert list(asked.schemas) == ["request_join"]
    assert asked.reply == "asked"
    prepared = turn("boss", [("approve_join", {"request_id": "J1"})], "please confirm")
    assert "Waiting for your yes, A1:\n- approve J1: dana" in prepared.reply
    assert members.by_sender(sender_of("dana")) is None
    assert turn("boss", text="yes A1").reply == "Approved J1: dana (Dana) is now a member."

    answered = turn("dana", [("search_knowledge", QUESTION)], "see New Parent Leave")
    assert answered.reply.startswith("see New Parent Leave")
    assert "J1 to join was approved" in answered.reply
    assert Answer.model_validate_json(answered.results[0]).results[0].page == "New Parent Leave"
    assert members.by_sender(sender_of("dana")).handle == "dana"

    turn("dana", [("log_solution", SOLUTION)], "submitted")
    turn("boss", [("approve_contribution", {"contribution_id": "C1", "note": "good"})], "please confirm")
    turn("boss", text="Yes, A2.")
    assert [(c.author_handle, c.status) for c in contributions.everything()] == [("dana", "approved")]
    heard = turn("dana", "thanks").reply
    assert "C1 'Projector' was approved. Note: good" in heard
    assert outbox.waiting(sender_of("dana")) == []
