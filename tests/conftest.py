"""Test config — keep the database and index in a temp dir per test, no keys."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
from types import SimpleNamespace

import pytest

from team_assistant.channels.telegram_bot import on_message
from team_assistant.data import members, outbox
from team_assistant.data.db import change
from team_assistant.data.records import Member, Sender
from team_assistant.graph import invoke
from team_assistant.knowledge import index
from team_assistant.nodes import agent_turn
from team_assistant.tools import client
from team_assistant.tools.server import mcp
from tests.fake_model import FakeModel

YES_TO = re.compile(r"Reply `(yes A\d+)`")  # what the app asks the manager to write


@pytest.fixture(scope="session")
def built_index(tmp_path_factory):
    """The handbook indexed once, with the real local model; every test gets its own copy."""
    folder = tmp_path_factory.mktemp("index")
    before = dict(os.environ)
    os.environ.update(KNOWLEDGE_PATH=str(folder / "knowledge"), DATABASE_PATH=str(folder / "empty.db"))
    try:
        index.build()
    finally:
        os.environ.clear()
        os.environ.update(before)
    return folder / "knowledge"


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch, built_index):
    """Point the database and the index at a fresh temp dir for every test."""
    shutil.copytree(built_index, tmp_path / "knowledge")
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "knowledge"))
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "team.db"))


@pytest.fixture(autouse=True)
def server_in_process(monkeypatch):
    """The same MCP server over the same protocol, without a process per request. test_mcp.py starts real ones."""
    monkeypatch.setattr(client, "server", lambda: mcp)


@pytest.fixture(autouse=True)
def no_outside_services(monkeypatch):
    """No key: the agent runs in offline mode unless a test sets up its own fake."""
    for name in ("LLM_API_KEY", "TELEGRAM_BOT_TOKEN", "WEB_API_KEY", "WEB_HOST", "WEB_PORT"):
        monkeypatch.delenv(name, raising=False)


def person(name: str) -> Sender:
    """Somebody on the command line: their name is their identity there."""
    return Sender(channel="cli", sender_id=name)


@pytest.fixture
def team():
    """A manager and two members, on the command line."""
    for handle, role in (("boss", "manager"), ("alice", "member"), ("bob", "member")):
        members.add(Member(handle=handle, role=role, display_name=handle.title(), sender=person(handle)))


@pytest.fixture
def script_model(monkeypatch):
    """Put a scripted model in place of the real one: script_model([("tool", {...})], "done")."""
    monkeypatch.setenv("LLM_API_KEY", "fake")

    def use(*script) -> FakeModel:
        model = FakeModel(*script)
        monkeypatch.setattr(agent_turn, "_build_llm", lambda: model)
        return model

    return use


@pytest.fixture
def play(script_model):
    """One message on the command line with a scripted model: play("alice", [("tool", {...})], "done")."""

    def run(name: str, *script, text: str = "hello") -> FakeModel:
        model = script_model(*script)
        reply = invoke(person(name), text)
        outbox.mark_delivered(reply.notice_ids)
        model.reply = reply.text
        assert model.script == [], "the script was not played to its end"
        return model

    return run


@pytest.fixture
def boss_does(play):
    """The manager has each action prepared and says yes to the ID shown: gives the result of each."""

    def run(*calls) -> list[str]:
        results = []
        for call in calls:
            asked = YES_TO.search(play("boss", [call], "prepared").reply)
            assert asked, f"{call[0]} was not put before the manager"
            results.append(play("boss", text=asked.group(1)).reply)
        return results

    return run


def decided(module, item_id: str, approve: bool, note: str = ""):
    """A decision straight in the data layer, for tests about what comes after it."""
    with change() as db:
        return module.decide(db, item_id, approve, note)


def telegram_update(user_id: int, text: str, reply_text, chat: str = "private"):
    """What Telegram hands the bot for one message, as far as the bot reads it."""
    return SimpleNamespace(
        message=SimpleNamespace(text=text, reply_text=reply_text),
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(type=chat),
    )


@pytest.fixture
def telegram(script_model):
    """One Telegram message through the real handler: telegram(77, [("tool", {...})], "done")."""

    def run(user_id: int, *script, text: str = "hello", offline: bool = False) -> FakeModel:
        model = script_model(*script)
        sent: list[str] = []

        async def reply_text(part: str) -> None:
            if offline:
                raise ConnectionError("Telegram is not there")
            sent.append(part)

        asyncio.run(on_message(telegram_update(user_id, text, reply_text), None))
        model.parts, model.reply = sent, "".join(sent)
        return model

    return run
