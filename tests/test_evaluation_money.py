"""The evaluation's money: the sums are exact, and it stops before it can spend more than it may."""

from __future__ import annotations

import io
import json
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from langchain_core.messages import AIMessage

from evaluation import __main__ as script
from evaluation import money, run
from evaluation.records import Question, Result

PEAK = datetime(2027, 1, 4, 6, 0, tzinfo=timezone.utc)  # a Monday
USAGE = {"input_tokens": 12_345, "output_tokens": 678, "total_tokens": 13_023, "input_token_details": {"cache_read": 2_345}}
COST = Decimal("0.00382767")  # 2345 x 0.006 + 10000 x 0.3 + 678 x 1.2, per million


@pytest.mark.parametrize("at, share", [
    (PEAK, 1), (PEAK.replace(hour=9, minute=59), 1), (PEAK.replace(hour=1), 1),
    (PEAK.replace(hour=10), 2), (PEAK.replace(hour=4), 2), (PEAK.replace(hour=0), 2), (PEAK.replace(day=3), 2),
])
def test_a_request_costs_its_tokens_at_the_price_of_the_hour(at, share):
    assert money.cost("deepseek-flash", USAGE, at) == COST / share


def test_a_model_without_prices_never_runs():
    with pytest.raises(money.NoMoney, match="no prices"):
        money.price_of("another-model")


class Model:
    """Answers with a token count, or without one."""

    def __init__(self, usage):
        self.usage, self.asked = usage, 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.asked += 1
        return AIMessage(content="ok", usage_metadata=self.usage)


def test_the_meter_adds_up_and_refuses_the_request_that_could_go_over():
    meter, model = money.Meter(money.ONE_REQUEST + COST * 2, "deepseek-flash", lambda: PEAK), Model(USAGE)
    llm = money.Metered(model, meter).bind_tools([])
    for _ in range(3):
        llm.invoke([])
    assert (meter.spent, meter.requests, meter.stopped) == (COST * 3, 3, "")
    for _ in range(2):  # it stays shut, also when the app tries again
        with pytest.raises(money.NoMoney, match="limit"):
            llm.invoke([])
    assert model.asked == 3 and "limit" in meter.stopped


def test_an_answer_without_a_token_count_stops_the_question():
    meter, model = money.Meter(Decimal(1), "deepseek-flash"), Model(None)
    for _ in range(2):
        with pytest.raises(money.NoMoney, match="token count"):
            money.Metered(model, meter).invoke([])
    assert model.asked == 1


def questions(count: int) -> list[Question]:
    return [Question(id=f"q{n}", question="?") for n in range(count)]


def answered(question: Question, cost: str = "0.0111") -> Result:
    return Result(id=question.id, question="?", known_answer="", known_pages=[], outcome="right", cost_usd=Decimal(cost))


def test_a_run_stops_before_the_next_question_could_cost_too_much():
    asked: list[str] = []
    with ThreadPoolExecutor(3) as pool:
        results, stopped = run.run(
            questions(9), lambda q: answered(q), pool, Decimal("0.10"), lambda r: asked.append(r.id))
    spent = sum(r.cost_usd for r in results)
    # Five fit: after the fifth 0.0445 is left, less than one question may cost.
    assert [r.id for r in results] == ["q0", "q1", "q2", "q3", "q4"] and sorted(asked) == ["q0", "q1", "q2", "q3", "q4"]
    assert spent == Decimal("0.0555") and "$0.0445 is left" in stopped and "q5, q6, q7, q8" in stopped


def test_too_little_money_asks_nothing_and_enough_asks_all():
    with ThreadPoolExecutor(3) as pool:
        results, stopped = run.run(questions(2), answered, pool, Decimal("0.0499"), print)
        assert results == [] and "q0, q1" in stopped
        results, stopped = run.run(questions(4), answered, pool, Decimal(1), print)
        assert len(results) == 4 and stopped == ""


def test_a_question_whose_process_died_counts_as_failed_and_as_the_most_it_may_cost():
    def dies(question):
        raise RuntimeError("gone")

    with ThreadPoolExecutor(1) as pool:
        results, stopped = run.run(questions(3), dies, pool, Decimal("0.12"), print)
    assert [(r.outcome, r.cost_usd) for r in results] == [("failed", run.ONE_QUESTION)] * 2 and "q2" in stopped


def test_the_balance_is_the_dollars_on_the_account(monkeypatch):
    infos = [{"currency": "CNY", "total_balance": "9.00"}, {"currency": "USD", "total_balance": "1.32"}]
    asked = []

    def urlopen(request, timeout):
        asked.append(request.full_url)
        return io.BytesIO(json.dumps({"balance_infos": infos}).encode())

    monkeypatch.setattr(money.urllib.request, "urlopen", urlopen)
    assert money.balance() == Decimal("1.32") and asked == ["https://api.deepseek.com/user/balance"]
    infos.pop()
    with pytest.raises(money.NoMoney, match="balance"):
        money.balance()


def test_nothing_is_asked_when_the_balance_is_not_known(monkeypatch, capsys):
    def down(request, timeout):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(money.urllib.request, "urlopen", down)
    monkeypatch.setattr(script, "run", lambda *_: pytest.fail("a question was asked"))
    monkeypatch.setattr(script, "load_dotenv", lambda: None)
    assert script.main(["--judge", "cat"]) == 1 and "LLM_API_KEY" in capsys.readouterr().err
    monkeypatch.setenv("LLM_API_KEY", "fake")
    assert script.main(["--judge", "cat"]) == 1 and "balance could not be read" in capsys.readouterr().err
    assert script.main(["--judge", "no-such-judge"]) == 1 and "judge" in capsys.readouterr().err
    assert script.main(["--judge", "cat", "--only", "nope"]) == 1 and "nope" in capsys.readouterr().err
