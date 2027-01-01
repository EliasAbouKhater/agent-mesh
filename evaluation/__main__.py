"""The evaluation of the real assistant. It needs a DeepSeek key in `LLM_API_KEY` and costs a few cents.

Usage:
    python -m evaluation                            # all questions, result in evaluation/results.json
    python -m evaluation --only learning,payday     # some of them, nothing saved
    python -m evaluation --max-cost 0.10            # spend at most this, whatever the balance
    python -m evaluation --judge "my-judge --flag"  # another judge: prompt on stdin, verdict on stdout
"""

from __future__ import annotations

import argparse
import multiprocessing
import os
import shlex
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from functools import partial
from pathlib import Path

from dotenv import load_dotenv

from team_assistant import settings
from team_assistant.knowledge import index

from . import judge, money, report
from .ask import ask
from .records import Question, load
from .run import AT_ONCE, ONE_QUESTION, run

RESULTS = Path(__file__).parent / "results.json"


def _options(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evaluation")
    parser.add_argument("--only", help="IDs of the questions to ask, with commas")
    parser.add_argument("--max-cost", type=Decimal, help="Spend at most this many dollars")
    parser.add_argument("--judge", default=judge.COMMAND, help="Command that grades the wording")
    parser.add_argument("--out", type=Path, help="File for the result (a full run: evaluation/results.json)")
    return parser.parse_args(argv)


def _chosen(only: str | None) -> list[Question]:
    questions = load()
    if only is None:
        return questions
    wanted = {name.strip() for name in only.split(",")}
    unknown = wanted - {q.id for q in questions}
    if unknown:
        raise ValueError(f"no such question: {', '.join(sorted(unknown))}")
    return [q for q in questions if q.id in wanted]


def _balance_after() -> Decimal | None:
    try:
        return money.balance()
    except money.NoMoney:
        return None


def main(argv: list[str] | None = None) -> int:
    """Check everything that costs nothing first, then ask, score and add up."""
    load_dotenv()
    options = _options(argv)
    command = shlex.split(options.judge)
    try:
        questions = _chosen(options.only)
        if not settings.llm_api_key():
            raise ValueError("LLM_API_KEY is not set, and only the real assistant can be evaluated")
        if not command or not shutil.which(command[0]):
            raise ValueError("the judge's command is not installed; name another one with --judge")
        money.price_of(settings.llm_model())
        before = money.balance()
    except (ValueError, money.NoMoney) as problem:
        print(f"Nothing was asked: {problem}.", file=sys.stderr)
        return 1
    may_spend = before if options.max_cost is None else min(before, options.max_cost)
    print(f"Balance ${before}, may spend ${may_spend}, {len(questions)} question(s).", flush=True)

    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(KNOWLEDGE_PATH=f"{folder}/index", DATABASE_PATH=f"{folder}/empty.db")
        index.build()
        ask_one = partial(ask, built_index=Path(folder) / "index", judge_command=command, limit=ONE_QUESTION)
        with ProcessPoolExecutor(AT_ONCE, mp_context=multiprocessing.get_context("spawn")) as pool:
            results, stopped = run(questions, ask_one, pool, may_spend, lambda r: print(report.line(r), flush=True))

    done = report.Report(
        date=f"{datetime.now(timezone.utc):%Y-%m-%d}", model=settings.llm_model(), judge=options.judge,
        stopped=stopped, balance_before_usd=before, balance_after_usd=_balance_after(),
        totals=report.totals(results, len(questions)), results=results,
    )
    print(done.totals.model_dump_json(indent=2))
    print(f"Balance now: ${done.balance_after_usd}")
    out = options.out or (RESULTS if options.only is None else None)
    if out:
        report.save(done, out)
        print(f"Saved in {out}")
    if stopped:
        print(stopped, file=sys.stderr)
    return 1 if stopped or done.totals.failed else 0


if __name__ == "__main__":
    sys.exit(main())
