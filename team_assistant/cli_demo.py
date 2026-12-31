"""AI Team Assistant on the command line — no Telegram needed.

Usage:
    python -m team_assistant.cli_demo                    # interactive, defaults to manager
    python -m team_assistant.cli_demo --as alice  # send as a specific handle
    python -m team_assistant.cli_demo --seed             # seed a manager and 2 sample members
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

from . import store
from .graph import invoke
from .state import Membership


def seed_team() -> None:
    """Seed a manager + two pre-approved members for a runnable demo."""
    now = datetime.now(timezone.utc)
    store.upsert_member(
        Membership(handle="manager", role="manager", display_name="Team Manager",
                   joined_at=now, requested_at=now)
    )
    store.upsert_member(
        Membership(handle="alice", role="member", display_name="Alice",
                   joined_at=now, requested_at=now)
    )
    store.upsert_member(
        Membership(handle="bob", role="member", display_name="Bob",
                   joined_at=now, requested_at=now)
    )
    print("Seeded: manager, alice, bob.")


def main() -> int:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("--as", dest="handle", default="manager", help="Handle to send messages as")
    p.add_argument("--seed", action="store_true", help="Seed the store and exit")
    p.add_argument("--once", help="Send one message and exit (non-interactive)")
    args = p.parse_args()

    if args.seed:
        seed_team()
        return 0

    if args.once:
        print(invoke(args.handle, args.once))
        return 0

    print(f"AI Team Assistant (as {args.handle}) — ctrl-D to quit")
    try:
        while True:
            try:
                line = input(f"{args.handle}> ").strip()
            except EOFError:
                print()
                return 0
            if not line:
                continue
            reply = invoke(args.handle, line)
            print(f"\n{reply}\n")
    except KeyboardInterrupt:
        print()
        return 0


if __name__ == "__main__":
    sys.exit(main())
