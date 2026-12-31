"""AI Team Assistant on the command line — no Telegram needed.

Usage:
    python -m team_assistant.cli_demo                    # interactive, defaults to manager
    python -m team_assistant.cli_demo --as alice  # send as somebody else; a name not in the team is a newcomer
    python -m team_assistant.cli_demo --seed             # seed a manager and 2 sample members
"""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from .data import members, outbox
from .data.records import Member, Role, Sender
from .data.store_file import Refused
from .graph import invoke


def seed_team() -> None:
    """Add a manager and two members, so there is somebody to chat as. Leaves people already there alone."""
    people: list[tuple[str, Role, str]] = [
        ("manager", "manager", "Team Manager"), ("alice", "member", "Alice"), ("bob", "member", "Bob"),
    ]
    for handle, role, name in people:
        try:
            members.add(Member(
                handle=handle, role=role, display_name=name, sender=Sender(channel="cli", sender_id=handle)
            ))
            print(f"Added {handle}.")
        except Refused as reason:
            print(f"Skipped {handle}: {reason}.")


def answer(sender: Sender, text: str) -> None:
    """Answer one message on the screen."""
    reply = invoke(sender, text)
    print(reply.text, flush=True)
    outbox.mark_delivered(reply.notice_ids)


def main() -> int:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("--as", dest="handle", default="manager", help="Who sends the messages")
    p.add_argument("--seed", action="store_true", help="Seed the store and exit")
    p.add_argument("--once", help="Send one message and exit (non-interactive)")
    args = p.parse_args()

    if args.seed:
        seed_team()
        return 0

    sender = Sender(channel="cli", sender_id=args.handle)

    if args.once:
        answer(sender, args.once)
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
            print()
            answer(sender, line)
            print()
    except KeyboardInterrupt:
        print()
        return 0


if __name__ == "__main__":
    sys.exit(main())
