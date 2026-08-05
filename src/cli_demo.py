"""Local CLI simulator — run the mesh without Telegram.

Usage:
    python -m src.cli_demo                    # interactive, defaults to manager
    python -m src.cli_demo --as member_alpha  # send as a specific handle
    python -m src.cli_demo --seed             # seed a manager and 2 sample members
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

from . import store
from .graph import invoke
from .state import Membership


def seed_mesh() -> None:
    """Seed a manager + two pre-approved members for a runnable demo."""
    now = datetime.now(timezone.utc)
    store.upsert_member(
        Membership(handle="manager", role="manager", display_name="Team Manager",
                   joined_at=now, requested_at=now)
    )
    store.upsert_member(
        Membership(handle="member_alpha", role="member", display_name="Alpha",
                   joined_at=now, requested_at=now)
    )
    store.upsert_member(
        Membership(handle="member_bravo", role="member", display_name="Bravo",
                   joined_at=now, requested_at=now)
    )
    print("Seeded: manager, member_alpha, member_bravo.")


def main() -> int:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("--as", dest="handle", default="manager", help="Handle to send messages as")
    p.add_argument("--seed", action="store_true", help="Seed the store and exit")
    p.add_argument("--once", help="Send one message and exit (non-interactive)")
    args = p.parse_args()

    if args.seed:
        seed_mesh()
        return 0

    if args.once:
        print(invoke(args.handle, args.once))
        return 0

    print(f"agent-mesh CLI (as {args.handle}) — ctrl-D to quit")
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
