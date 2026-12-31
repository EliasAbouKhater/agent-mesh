"""Telegram gateway — maps Telegram messages onto graph invocations.

Each Telegram user_id is looked up in the store to find the matching handle.
If none is registered, the graph routes the message through the pending-join
flow so the user can request access.

Set TELEGRAM_BOT_TOKEN in the environment to enable this. Without a token,
`python -m team_assistant.telegram_gateway` exits cleanly with a hint.
"""

from __future__ import annotations

import logging
import sys

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from . import settings, store
from .graph import invoke

log = logging.getLogger("team_assistant.telegram")


def _handle_for_user(user_id: int) -> str:
    """Find the handle associated with a Telegram user ID.

    Falls back to `tg_<id>` when the user isn't yet in the store, so the graph
    routes them into the pending-join flow.
    """
    for m in store.list_members():
        if m.telegram_user_id == user_id:
            return m.handle
    return f"tg_{user_id}"


async def on_message(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text or not update.effective_user:
        return
    user_id = update.effective_user.id
    text = update.message.text
    handle = _handle_for_user(user_id)
    try:
        reply = invoke(handle, text)
    except Exception:
        log.exception("graph.invoke failed")
        reply = "Sorry — I hit an error handling that. Try again or rephrase."
    await update.message.reply_text(reply or "(no reply)")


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
