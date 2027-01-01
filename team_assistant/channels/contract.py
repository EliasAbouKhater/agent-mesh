"""The one contract of every channel: a message in (channel, sender ID, text), a reply out.

A channel's code says who the sender is, and the ID counts only inside that channel. It then hands the message
here, together with its way of sending a reply.
"""

from __future__ import annotations

import logging
import threading
import weakref
from collections.abc import Callable

from pydantic import BaseModel

from ..data import outbox
from ..data.records import Sender
from ..graph import invoke
from ..state import Reply
from ..text import printable

log = logging.getLogger("team_assistant.channels")

ERROR_REPLY = "Sorry, I hit an error handling that. Try again or rephrase."
NO_REPLY = "(no reply)"

# One turn at a time per person: two at once would each save the chat, and the later one would drop the other.
_turns: weakref.WeakValueDictionary[Sender, threading.Lock] = weakref.WeakValueDictionary()
_guard = threading.Lock()


class Message(BaseModel):
    """One message in, as every channel gives it."""

    sender: Sender  # the channel and the sender's ID there
    text: str


def deliver(message: Message, send: Callable[[str], None]) -> None:
    """Answer one message through the channel's `send`.

    The messages that waited for this person count as delivered only when `send` returned.
    """
    with _guard:
        turn = _turns.setdefault(message.sender, threading.Lock())
    with turn:
        try:
            reply = invoke(message.sender, message.text)
        except Exception:
            log.exception("could not answer a message")
            reply = Reply(text=ERROR_REPLY)
        send(printable(reply.text) or NO_REPLY)
        outbox.mark_delivered(reply.notice_ids)
