"""Builds the search index: `python -m team_assistant.knowledge`. Safe to run again at any time."""

from __future__ import annotations

from dotenv import load_dotenv

from .index import build

if __name__ == "__main__":
    load_dotenv()
    pieces, solutions = build()
    print(f"Index built: {pieces} handbook pieces, {solutions} approved solutions.")
