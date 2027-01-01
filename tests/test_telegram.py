"""The Telegram channel with a fake Telegram: the shared chat, what is missing, and chats side by side."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from team_assistant.channels import contract, telegram_bot
from team_assistant.data.records import Sender
from team_assistant.state import Reply
from tests import shared_chat
from tests.conftest import telegram_update

ROOT = Path(__file__).resolve().parent.parent
IDS = {"boss": 1, "dana": 77}
NO_PACKAGE = "import sys; sys.modules['telegram'] = sys.modules['telegram.ext'] = None\n"


def test_the_shared_chat_on_telegram(telegram):
    shared_chat.run(
        lambda name: Sender(channel="telegram", sender_id=str(IDS[name])),
        lambda name, *script, **message: telegram(IDS[name], *script, **message),
    )


def run_without_package(code: str, tmp_path) -> subprocess.CompletedProcess:
    env = {"PYTHONPATH": str(ROOT), "DATABASE_PATH": str(tmp_path / "other.db"), "TELEGRAM_BOT_TOKEN": "1:fake"}
    command = [sys.executable, "-c", NO_PACKAGE + code]
    return subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)


def test_without_the_package_the_rest_works_and_the_bot_says_what_is_missing(tmp_path):
    chat = run_without_package("from team_assistant.channels import cli; cli.main(['--once', 'hi'])", tmp_path)
    assert (chat.returncode, "offline mode" in chat.stdout) == (0, True), chat.stderr
    bot = run_without_package(
        "from team_assistant.channels import telegram_bot; sys.exit(telegram_bot.main())", tmp_path
    )
    assert bot.returncode == 1
    assert "requirements-telegram.txt" in bot.stderr and "Traceback" not in bot.stderr
    assert "TELEGRAM_BOT_TOKEN" not in bot.stderr  # the token is there


def test_without_a_token_the_bot_says_so(monkeypatch, capsys):
    monkeypatch.setattr(telegram_bot, "load_dotenv", lambda: None)
    assert telegram_bot.main() == 1
    said = capsys.readouterr().err
    assert "TELEGRAM_BOT_TOKEN is not set" in said and "requirements-telegram.txt" not in said


def test_the_bot_reads_messages_side_by_side():
    assert telegram_bot.build_app("1:fake").concurrent_updates > 1


def test_a_slow_chat_holds_up_only_its_own_person(monkeypatch):
    """Two workers, three messages of one person waiting: somebody else is still answered."""
    release = threading.Event()
    sent: list[str] = []

    def invoke(_sender, text):
        if text == "slow":
            assert release.wait(30), "the other chat never got its turn"
        return Reply(text=text)

    async def reply_text(text: str) -> None:
        sent.append(text)
        if text == "quick":
            release.set()

    async def both() -> None:
        messages = [(1, "slow"), (1, "second"), (1, "third"), (2, "quick")]
        await asyncio.gather(*(
            telegram_bot.on_message(telegram_update(user, text, reply_text), None) for user, text in messages
        ))

    monkeypatch.setattr(contract, "invoke", invoke)
    with ThreadPoolExecutor(max_workers=2) as workers:
        monkeypatch.setattr(telegram_bot, "_workers", workers)
        asyncio.run(both())
    assert sent == ["quick", "slow", "second", "third"]


@pytest.mark.parametrize("chat", ["group", "supergroup", "channel"])
def test_only_private_chats_are_answered(team, chat):
    sent: list[str] = []

    async def reply_text(text: str) -> None:
        sent.append(text)

    asyncio.run(telegram_bot.on_message(telegram_update(77, "hi", reply_text, chat), None))
    assert sent == []


@pytest.mark.parametrize("text", ["a" * 10_000, "😀" * 5_000, "a" + "😀" * 5_000, "a" * 4094, "a" * 4095, ""])
def test_a_long_reply_is_split_as_telegram_counts(text):
    cut = telegram_bot.parts(text)
    assert all(len(part.encode("utf-16-le")) // 2 <= 4096 for part in cut)
    assert "".join(part.removeprefix(telegram_bot.MORE) for part in cut) == text
    assert len(cut) == 1 or len(text.encode("utf-16-le")) // 2 > 4094
