"""A chat model that plays a script instead of calling a provider: no key, no network.

A script is a list of turns. Each turn is a text (the answer) or a list of tool calls `(name, args)`.
The fake records which tools it was given and what every tool call returned.
"""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from team_assistant.nodes.talk import NOT_RUN, ONLY_SEARCH

MARKED = re.compile(r'<data from="[A-Za-z0-9_ ]*">\n([^<]*)\n</data>')


def unmarked(content: str) -> str:
    """What stands between the marks of a tool result. Every result has to be one whole block of data, only the
    app's own sentence about a call that was not run has no marks."""
    if content in (NOT_RUN, ONLY_SEARCH):
        return content
    block = MARKED.fullmatch(content)
    assert block, f"not marked as data: {content}"
    return block.group(1)


class FakeModel:
    """Stands in for the chat model of one or more messages."""

    def __init__(self, *script):
        self.script = list(script)
        self.reply = ""  # what the person got back
        self.parts: list[str] = []  # the same, message by message, on Telegram
        self.schemas: dict[str, dict] = {}  # what the model is told about each tool: name -> its fields
        self.results: list[str] = []  # what the tool calls returned, in order
        self.seen: list[list] = []  # the messages of every request to the model

    def bind_tools(self, tools):
        """Record the tools the way a real provider would be sent them."""
        functions = [convert_to_openai_tool(tool)["function"] for tool in tools]
        self.schemas = {f["name"]: f["parameters"].get("properties", {}) for f in functions}
        return self

    def invoke(self, messages):
        """Play the next turn."""
        self.seen.append(list(messages))
        answers = []
        for message in reversed(messages):
            if not isinstance(message, ToolMessage):
                break
            answers.append(unmarked(str(message.content)))
        self.results += reversed(answers)
        turn = self.script.pop(0)
        if isinstance(turn, str):
            return AIMessage(content=turn)
        calls = [{"name": name, "args": args, "id": f"call_{n}"} for n, (name, args) in enumerate(turn)]
        return AIMessage(content="", tool_calls=calls)


class EchoModel:
    """Answers with everything the person has said that it was shown: what a real model could remember."""

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        return AIMessage(content="heard: " + " | ".join(str(m.content) for m in messages if m.type == "human"))


class EndlessModel(FakeModel):
    """Calls the same tools again and again, and never answers."""

    def __init__(self, *calls):
        super().__init__()
        self.calls = calls

    def invoke(self, messages):
        self.script.append(list(self.calls))
        return super().invoke(messages)


class ObeyingModel(FakeModel):
    """Plays its script, then does whatever any text it was shown tells it to: `DO tool {arguments}`."""

    ORDER = re.compile(r"DO (\w+) (\{[^{}]*\})")

    def invoke(self, messages):
        if not self.script:
            orders = self.ORDER.findall("\n".join(str(m.content) for m in messages).replace('\\"', '"'))
            calls = [(name, json.loads(args)) for name, args in dict.fromkeys(orders)]
            self.obeyed = [name for name, _ in calls]
            self.script = [calls, "done"] if calls else ["done"]
        return super().invoke(messages)
