"""Saved chats: they go on after a restart, stay with their person, and are cut only between turns."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from team_assistant import chats
from team_assistant.data import notes
from team_assistant.graph import invoke, run_turn
from team_assistant.nodes import agent_turn
from tests.conftest import person
from tests.fake_model import EchoModel, EndlessModel

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def echo(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setattr(agent_turn, "_build_llm", EchoModel)


def say(name: str, text: str) -> str:
    return invoke(person(name), text).text


def one_process(name: str, text: str) -> str:
    command = [sys.executable, "-m", "tests.chat_once", "--as", name, "--once", text]
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True, timeout=60).stdout.strip()


def test_a_chat_goes_on_after_a_restart(team, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    assert one_process("alice", "my desk is by the window") == "heard: my desk is by the window"
    assert one_process("alice", "where do I sit?") == "heard: my desk is by the window | where do I sit?"


def test_two_people_in_turn_never_see_each_others_messages(team, echo):
    say("alice", "alice one")
    say("bob", "bob one")
    assert say("alice", "alice two") == "heard: alice one | alice two"
    assert say("bob", "bob two") == "heard: bob one | bob two"


def test_a_chat_belongs_to_one_channel_identity_and_one_member(team, echo, telegram):
    say("stranger", "before anything")
    assert "before anything" not in say("Stranger", "another identity")
    say("alice", "from the command line")
    other = telegram(1, "ok").seen[0]
    assert "from the command line" not in str(other)
    assert chats.thread(person("a"), "b") != chats.thread(person('a", "b'), "")


def test_joining_starts_a_new_chat(team, play, telegram):
    telegram(77, [("request_join", {"handle": "dana", "display_name": "Dana"})], "asked")
    play("boss", [("approve_join", {"request_id": "J1"})], "ok")
    shown = telegram(77, "welcome").seen[0]
    assert [m.type for m in shown] == ["system", "human"]


def assert_whole(messages):
    """Every tool call has its answer right after it, and no answer stands alone."""
    open_calls: set[str] = set()
    for message in messages:
        if message.type == "tool":
            assert message.tool_call_id in open_calls
            open_calls.remove(message.tool_call_id)
            continue
        assert not open_calls
        if message.type == "ai":
            assert not message.invalid_tool_calls
            open_calls = {call["id"] for call in message.tool_calls}
    assert not open_calls


@pytest.mark.parametrize("limit", range(1, 12))
def test_the_model_sees_recent_messages_and_never_half_a_tool_call(team, play, monkeypatch, limit):
    monkeypatch.setattr(chats, "MAX_HISTORY_MESSAGES", limit)
    two = [("read_own_memory", {}), ("read_own_memory", {})]
    for _ in range(3):
        play("alice", two, "done")  # a turn is five messages
    play("alice", "short")  # and this one two
    last = play("alice", "now").seen[0]
    history = last[1:-1]
    assert len(history) <= limit
    assert len(history) == max(n for n in (0, 2, 7, 12, 17) if n <= limit)
    assert not history or history[0].type == "human"
    assert_whole(history)
    monkeypatch.delenv("LLM_API_KEY")  # offline: read the saved chat without another turn
    saved = run_turn(person("alice"), "offline")["messages"]
    assert len(saved) <= limit + 2  # what the model no longer sees is not kept either


def test_a_model_that_calls_tools_for_ever_is_stopped_with_a_message(team, play, monkeypatch):
    model = EndlessModel(("update_own_memory", {"note": "again"}))
    monkeypatch.setattr(agent_turn, "_build_llm", lambda: model)
    monkeypatch.setenv("LLM_API_KEY", "fake")
    assert say("alice", "go") == agent_turn.LIMIT_REPLY
    assert len(model.seen) == agent_turn.MAX_TOOL_CALLS + 1
    assert notes.read("alice").count("again") == agent_turn.MAX_TOOL_CALLS
    monkeypatch.delenv("LLM_API_KEY")
    saved = run_turn(person("alice"), "next")["messages"]
    assert saved[-1].content == agent_turn.LIMIT_REPLY  # the saved chat says how that turn ended
    assert_whole(saved)


def test_the_limit_counts_calls_not_answers_of_the_model(team, play):
    many = [("update_own_memory", {"note": "again"})] * 20
    model = play("alice", many)
    assert model.reply == agent_turn.LIMIT_REPLY
    assert notes.read("alice").count("again") == agent_turn.MAX_TOOL_CALLS
    later = play("alice", "fine")
    assert later.reply == "fine"
    assert_whole(later.seen[0])


def test_exactly_the_limit_still_gets_an_answer(team, play):
    calls = [("read_own_memory", {})] * agent_turn.MAX_TOOL_CALLS
    assert play("alice", calls, "all read").reply == "all read"


def test_a_call_that_cannot_be_read_is_answered_and_saved_whole(team, play, script_model):
    broken = {"name": "escalate", "args": "{not json", "id": "bad", "error": None, "type": "invalid_tool_call"}
    model = script_model()
    answers = [AIMessage(content="", invalid_tool_calls=[broken]), AIMessage(content="sorry")]

    def invoke_broken(messages):
        model.seen.append(list(messages))
        return answers.pop(0)

    model.invoke = invoke_broken
    assert say("alice", "go") == "sorry"
    assert model.seen[1][-1].content == agent_turn.UNREADABLE
    assert_whole(model.seen[1])
    later = play("alice", "ok").seen[0]
    assert_whole(later)
    assert "go" in [m.content for m in later]


def test_a_turn_that_fails_leaves_no_half_of_itself(team, play):
    with pytest.raises(IndexError):
        play("alice", [("read_own_memory", {})])  # the model gives no second answer
    shown = play("alice", "again").seen[0]
    assert [m.type for m in shown] == ["system", "human"]
