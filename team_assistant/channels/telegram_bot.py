"""The Telegram channel, optional: `python -m team_assistant.channels.telegram_bot`.

The Telegram user ID is the sender's identity: Telegram vouches for it, so nobody can type their way into
somebody else's account. Only private chats are answered. The `telegram` package is imported only to run
the bot, so everything else works without it.
"""

from __future__ import annotations

import asyncio
import logging
import sys
import weakref
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from dotenv import load_dotenv

from .. import settings
from ..data.records import Sender
from .contract import Message, deliver

if TYPE_CHECKING:
    from telegram import Update
    from telegram.ext import Application, ContextTypes

log = logging.getLogger("team_assistant.telegram")

MAX_UNITS = 4096  # Telegram refuses a longer message; it counts UTF-16 units, an emoji is two
MORE = "… "  # starts every later part of a long reply, so it can't look like a new message
MAX_TURNS = 32  # turns of different people that run at the same time

_workers = ThreadPoolExecutor(max_workers=MAX_TURNS, thread_name_prefix="telegram-turn")
# A person's next message waits here, in the event loop, so a queue of theirs takes up no worker.
_queues: weakref.WeakValueDictionary[Sender, asyncio.Lock] = weakref.WeakValueDictionary()


def parts(text: str) -> list[str]:
    """The text in pieces Telegram accepts."""
    cut: list[str] = []
    start = units = 0
    for index, character in enumerate(text):
        width = 2 if ord(character) > 0xFFFF else 1
        if units + width > MAX_UNITS - len(MORE):
            cut.append(text[start:index])
            start, units = index, 0
        units += width
    cut.append(text[start:])
    return [(MORE if number else "") + part for number, part in enumerate(cut)]


async def on_message(update: Update, _ctx: ContextTypes.DEFAULT_TYPE | None) -> None:
    """Answer one text message, without holding up other people's chats."""
    received, user, chat = update.message, update.effective_user, update.effective_chat
    if not received or not received.text or not user or not chat or chat.type != "private":
        return  # in a group the reply, with the messages waiting for this person, would be read by everyone
    sender = Sender(channel="telegram", sender_id=str(user.id))
    loop = asyncio.get_running_loop()

    def send(reply: str) -> None:
        """Called from the worker thread; returns when every part was sent."""
        for part in parts(reply):
            asyncio.run_coroutine_threadsafe(received.reply_text(part), loop).result()

    queue = _queues.get(sender)
    if queue is None:
        queue = _queues[sender] = asyncio.Lock()
    async with queue:
        await loop.run_in_executor(_workers, deliver, Message(sender=sender, text=received.text), send)


def build_app(token: str) -> Application:
    """The bot, reading messages side by side."""
    from telegram.ext import Application, MessageHandler, filters

    app = Application.builder().token(token).concurrent_updates(True).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    return app


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # the request log of the HTTP library holds the token in every address
    logging.getLogger("httpx").setLevel(logging.WARNING)

    token = settings.telegram_bot_token()
    missing = [] if token else ["TELEGRAM_BOT_TOKEN is not set: add it to your .env."]
    try:
        import telegram.ext  # noqa: F401
    except ImportError as error:
        missing.append(f"The Telegram package is missing ({error}): pip install -r requirements-telegram.txt")
    if missing:
        print("\n".join(["Telegram is off.", *missing]), file=sys.stderr)
        print("The command line works without it: python -m team_assistant", file=sys.stderr)
        return 1

    app = build_app(token)
    log.info("AI Team Assistant: Telegram bot started")
    app.run_polling()
    return 0


if __name__ == "__main__":
    sys.exit(main())
