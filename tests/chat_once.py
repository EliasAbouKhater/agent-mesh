"""The command line in a process of its own, with the echo model: `python -m tests.chat_once --as alice --once hi`."""

from __future__ import annotations

import sys

from team_assistant import cli_demo
from team_assistant.nodes import agent_turn
from tests.fake_model import EchoModel

if __name__ == "__main__":
    agent_turn._build_llm = EchoModel
    sys.exit(cli_demo.main())
