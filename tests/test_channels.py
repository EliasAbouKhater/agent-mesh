"""The shared chat on every channel, each driven the way it is used."""

from __future__ import annotations

import pytest

from team_assistant.channels import cli, contract
from tests import shared_chat
from tests.conftest import person


@pytest.fixture
def command_line(script_model, capsys):
    """One message through the real command line: `--as name --once text`."""

    def turn(name: str, *script, text: str = "hello"):
        model = script_model(*script)
        assert cli.main(["--as", name, "--once", text]) == 0
        model.reply = capsys.readouterr().out.removesuffix("\n")
        assert model.script == [], "the script was not played to its end"
        return model

    return turn


def test_the_shared_chat_on_the_command_line(command_line):
    shared_chat.run(person, command_line)


def test_a_sender_without_an_id_is_refused(capsys):
    assert cli.main(["--as", " ", "--once", "hi"]) == 1
    assert "sender_id" in capsys.readouterr().err


def test_a_turn_that_fails_is_answered_and_keeps_the_waiting_messages(team, play, monkeypatch, boss_does):
    boss_does(("broadcast", {"message": "Office closed"}))

    def fails(_sender, _text):
        raise OSError("no model")

    sent: list[str] = []
    with monkeypatch.context() as patch:
        patch.setattr(contract, "invoke", fails)
        contract.deliver(contract.Message(sender=person("alice"), text="hi"), sent.append)
    assert sent == [contract.ERROR_REPLY]
    assert "Office closed" in play("alice", "hi").reply
