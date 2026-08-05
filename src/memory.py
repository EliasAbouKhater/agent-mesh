"""Per-agent MEMORY.md helper — read on prompt build, append on `update_own_memory`.

Facts are re-injected verbatim into the agent's system prompt every turn. This
stays deliberately transparent: any human can read a member's memory by
opening the file.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

MEMORY_ROOT = Path(os.environ.get("MEMORY_ROOT", "./data/memory"))
MAX_MEMORY_CHARS = 8_000  # cap what we inject into every prompt

_LOCK = Lock()


def _path(handle: str) -> Path:
    return MEMORY_ROOT / f"{handle}.md"


def read(handle: str) -> str:
    """Return the agent's memory content, or empty string if none yet."""
    p = _path(handle)
    if not p.exists():
        return ""
    text = p.read_text(encoding="utf-8")
    if len(text) > MAX_MEMORY_CHARS:
        return text[-MAX_MEMORY_CHARS:]  # keep the most recent facts
    return text


def append(handle: str, note: str) -> None:
    """Append a timestamped fact to the agent's memory file."""
    with _LOCK:
        p = _path(handle)
        p.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        entry = f"- [{stamp}] {note.strip()}\n"
        with p.open("a", encoding="utf-8") as f:
            f.write(entry)
