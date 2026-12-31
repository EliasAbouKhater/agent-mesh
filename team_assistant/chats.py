"""Saved chats: one thread per person and channel identity, kept in the database by LangGraph's checkpointer.

The thread is chosen here from what the channel and the team list say, never from anything in a message.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager

from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

from . import settings
from .data.db import BUSY_SECONDS
from .data.records import Sender

MAX_HISTORY_MESSAGES = 30  # how much of the earlier chat the model sees, and how much is kept


def thread(sender: Sender, handle: str) -> RunnableConfig:
    """The chat of this person on this channel. A newcomer has no handle, so joining starts a new chat."""
    return {"configurable": {"thread_id": json.dumps([sender.channel, sender.sender_id, handle])}}


@contextmanager
def saver() -> Iterator[SqliteSaver]:
    """The checkpointer on the app's database. It reads back only message types and our sender."""
    path = settings.database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=BUSY_SECONDS, check_same_thread=False)) as connection:
        yield SqliteSaver(connection, serde=JsonPlusSerializer(allowed_msgpack_modules=[Sender]))


def drop_older(checkpointer: SqliteSaver, config: RunnableConfig) -> None:
    """Delete all but the newest saved copy of a chat: the checkpointer keeps one per turn, and what the chat
    has since forgotten would stay in the older ones."""
    thread_id = config["configurable"]["thread_id"]
    with checkpointer.cursor() as cursor:
        for table in ("checkpoints", "writes"):
            cursor.execute(
                f"DELETE FROM {table} WHERE thread_id = ? AND checkpoint_id < "
                "(SELECT MAX(checkpoint_id) FROM checkpoints WHERE thread_id = ?)",
                (thread_id, thread_id),
            )


def recent(history: Sequence[BaseMessage]) -> list[BaseMessage]:
    """The newest messages within the limit, starting where a turn starts, so no tool call is cut in half."""
    newest = list(history[-MAX_HISTORY_MESSAGES:])
    start = next((i for i, message in enumerate(newest) if isinstance(message, HumanMessage)), len(newest))
    return newest[start:]
