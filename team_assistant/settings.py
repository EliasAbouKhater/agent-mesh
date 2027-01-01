"""Every setting the app reads from the environment, in one place.

Read at call time, not at import, so values from a `.env` file loaded at start-up count too.
A setting that is missing or left blank gets its default.
"""

from __future__ import annotations

import os
from pathlib import Path


def llm_api_key() -> str:
    """Key of the model provider; empty means offline mode."""
    return os.environ.get("LLM_API_KEY", "").strip()


def llm_base_url() -> str:
    """Any OpenAI-compatible endpoint."""
    return os.environ.get("LLM_BASE_URL", "").strip() or "https://api.deepseek.com/v1"


def llm_model() -> str:
    """Name of the chat model at that endpoint."""
    return os.environ.get("LLM_MODEL", "").strip() or "deepseek-flash"


def telegram_bot_token() -> str:
    """Token of the Telegram bot; empty means Telegram is off."""
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()


def web_api_key() -> str:
    """Key a caller of the web channel must send; without one that channel does not start."""
    return os.environ.get("WEB_API_KEY", "").strip()


def web_host() -> str:
    """Address the web channel listens on; only this computer unless set."""
    return os.environ.get("WEB_HOST", "").strip() or "127.0.0.1"


def web_port() -> int:
    """Port of the web channel."""
    value = os.environ.get("WEB_PORT", "").strip() or "8080"
    if not value.isdecimal():
        raise ValueError(f"WEB_PORT must be a number, not {value!r}")
    return int(value)


def knowledge_path() -> Path:
    """Folder of the search index over the handbook and the approved solutions."""
    return Path(os.environ.get("KNOWLEDGE_PATH", "").strip() or "./data/knowledge")


def database_path() -> Path:
    """SQLite file with everything the app keeps."""
    return Path(os.environ.get("DATABASE_PATH", "").strip() or "./data/team.db")
