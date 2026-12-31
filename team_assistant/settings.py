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


def knowledge_backend_url() -> str:
    """Address of the knowledge search service; empty means there is none."""
    return os.environ.get("KNOWLEDGE_BACKEND_URL", "").strip().rstrip("/")


def knowledge_path() -> Path:
    """Folder of the search index over the handbook and the approved solutions."""
    return Path(os.environ.get("KNOWLEDGE_PATH", "").strip() or "./data/knowledge")


def database_path() -> Path:
    """SQLite file with everything the app keeps."""
    return Path(os.environ.get("DATABASE_PATH", "").strip() or "./data/team.db")
