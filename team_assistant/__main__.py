"""`python -m team_assistant`: the command line, the default way in."""

from __future__ import annotations

import sys

from .channels.cli import main

sys.exit(main())
