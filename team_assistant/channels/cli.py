"""The command line channel, the default one: no Telegram needed. Your ID there is the name you give.

Usage:
    python -m team_assistant                 # chat as the manager
    python -m team_assistant --as alice      # send as somebody else; a name not in the team is a newcomer
    python -m team_assistant --seed          # seed a manager and 2 sample members
"""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from ..data import members
from ..data.db import Refused, check
from ..data.records import Member, Role, Sender
from .contract import Message, deliver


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


def show(reply: str) -> None:
    """Put a reply on the screen."""
    print(reply, flush=True)


def answer(sender: Sender, text: str) -> None:
    """Answer one message on the screen."""
    deliver(Message(sender=sender, text=text), show)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("--as", dest="handle", default="manager", help="Who sends the messages")
    p.add_argument("--seed", action="store_true", help="Seed the store and exit")
    p.add_argument("--once", help="Send one message and exit (non-interactive)")
    args = p.parse_args(argv)

    if args.seed:
        seed_team()
        return 0

    try:
        sender = check(Sender, channel="cli", sender_id=args.handle)
    except Refused as reason:
        print(f"--as: {reason}", file=sys.stderr)
        return 1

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
