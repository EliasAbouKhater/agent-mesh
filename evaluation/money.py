"""What the evaluation may spend: the prices, the balance, and a meter around the chat model.

The prices stand here and nowhere else. Every amount is a Decimal in US dollars.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, NamedTuple

from langchain_core.messages import AIMessage, BaseMessage

from team_assistant import settings

MILLION = 1_000_000


class Price(NamedTuple):
    """Dollars per million tokens, at peak hours."""

    cached: Decimal  # input the provider still had from an earlier request
    fresh: Decimal  # all other input
    output: Decimal


# From https://api-docs.deepseek.com/quick_start/pricing, read on 2027-01-01.
PRICES = {"deepseek-flash": Price(cached=Decimal("0.006"), fresh=Decimal("0.3"), output=Decimal("1.2"))}
PEAK_HOURS = (*range(1, 4), *range(6, 10))  # UTC, Monday to Friday
OFF_PEAK = Decimal("0.5")

# Kept back before every request: more than one of this app's requests costs, at peak hours.
ONE_REQUEST = Decimal("0.015")


class NoMoney(Exception):
    """The evaluation can't go on without spending more than it may, or without knowing what it spends."""


def price_of(model: str) -> Price:
    """The prices of a model; without them nothing may run."""
    if model not in PRICES:
        raise NoMoney(f"no prices for the model {model!r} in evaluation/money.py")
    return PRICES[model]


def cost(model: str, usage: dict, at: datetime) -> Decimal:
    """What one request cost. Chinese public holidays are off-peak too; the script does not know them, so on
    those it counts up to double, never too little."""
    price = price_of(model)
    cached = usage.get("input_token_details", {}).get("cache_read") or 0
    full = (
        cached * price.cached + (usage["input_tokens"] - cached) * price.fresh + usage["output_tokens"] * price.output
    ) / MILLION
    at = at.astimezone(timezone.utc)
    return full if at.weekday() < 5 and at.hour in PEAK_HOURS else full * OFF_PEAK


def balance() -> Decimal:
    """What is left on the DeepSeek account of `LLM_API_KEY`."""
    url = settings.llm_base_url().rstrip("/").removesuffix("/v1") + "/user/balance"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {settings.llm_api_key()}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            infos = json.loads(answer.read())["balance_infos"]
        return next(Decimal(info["total_balance"]) for info in infos if info["currency"] == "USD")
    except Exception as error:  # whatever it was, the balance is not known
        raise NoMoney(f"the balance could not be read ({type(error).__name__})") from error


class Meter:
    """Counts what the requests of one question cost, and refuses one that could go over the limit."""

    def __init__(self, limit: Decimal, model: str, clock: Callable[[], datetime] | None = None):
        self.limit = limit
        self.model = model
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.spent = Decimal(0)
        self.requests = 0
        self.stopped = ""  # why, also when the app caught the exception
        self.last_sent: list[BaseMessage] = []  # the newest request: it repeats all that was said and searched

    def check(self) -> None:
        """Before a request: is there room for one more?"""
        if self.spent + ONE_REQUEST > self.limit:
            self._stop(f"the limit of ${self.limit} for one question is reached")
        if self.stopped:
            raise NoMoney(self.stopped)

    def add(self, answer: AIMessage) -> None:
        """After a request: count its tokens."""
        self.requests += 1
        if not answer.usage_metadata:
            self._stop("the model's answer came without a token count")
            raise NoMoney(self.stopped)
        self.spent += cost(self.model, dict(answer.usage_metadata), self.clock())

    def _stop(self, why: str) -> None:
        self.stopped = self.stopped or why


class Metered:
    """The app's chat model with the meter around it. Counted here, as the app does not save every request."""

    def __init__(self, llm: Any, meter: Meter):
        self.llm = llm
        self.meter = meter

    def bind_tools(self, tools: Any) -> Metered:
        """The same model with tools, on the same meter."""
        return Metered(self.llm.bind_tools(tools), self.meter)

    def invoke(self, messages: Any) -> AIMessage:
        """One request, counted."""
        self.meter.check()
        self.meter.last_sent = list(messages)
        answer = self.llm.invoke(messages)
        self.meter.add(answer)
        return answer
