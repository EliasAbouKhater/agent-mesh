"""Telegram gateway — maps Telegram messages onto graph invocations.

The Telegram user ID is the sender's identity: Telegram vouches for it, so nobody can
type their way into somebody else's account. An ID that is not in the team is a
newcomer, who can ask to join.

Set TELEGRAM_BOT_TOKEN in the environment to enable this. Without a token,
`python -m team_assistant.telegram_gateway` exits cleanly with a hint.
"""

from __future__ import annotations

import logging
import sys

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from . import settings
from .data import outbox
from .data.records import Sender
from .graph import invoke
from .state import Reply

log = logging.getLogger("team_assistant.telegram")


MAX_CHARS = 4096  # Telegram refuses a longer message
MORE = "… "  # starts every later part of a long reply, so it can't look like a new message


async def on_message(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text or not update.effective_user:
        return
    sender = Sender(channel="telegram", sender_id=str(update.effective_user.id))
    text = update.message.text
    try:
        reply = invoke(sender, text)
    except Exception:
        log.exception("graph.invoke failed")
        reply = Reply(text="Sorry — I hit an error handling that. Try again or rephrase.")
    text = reply.text or "(no reply)"
    size = MAX_CHARS - len(MORE)
    for start in range(0, len(text), size):
        await update.message.reply_text((MORE if start else "") + text[start:start + size])
    outbox.mark_delivered(reply.notice_ids)


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    token = settings.telegram_bot_token()
    if not token:
        print(
            "TELEGRAM_BOT_TOKEN is not set. Add it to your .env or run the CLI demo instead:",
            file=sys.stderr,
        )
        print("    python -m team_assistant.cli_demo --seed && python -m team_assistant.cli_demo", file=sys.stderr)
        return 1

    app = Application.builder().token(token).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    log.info("AI Team Assistant: Telegram gateway started")
    app.run_polling()
    return 0


if __name__ == "__main__":
    sys.exit(main())
