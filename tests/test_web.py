"""The web channel over real HTTP: the shared chat, and everything it refuses without writing anything."""

from __future__ import annotations

import json
import threading
from http.client import HTTPConnection

import pytest

from team_assistant import settings
from team_assistant.channels import web
from team_assistant.data.records import Sender
from tests import shared_chat

KEY = "test-key-0123456789"
GOOD = {"sender_id": "dana", "text": "hello"}


@pytest.fixture
def post():
    """post(body, authorization=...) against a running server: gives the status and the answer."""
    server = web.WebServer("127.0.0.1", 0, KEY)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def send(body, authorization: str | None = f"Bearer {KEY}", path: str = web.PATH, headers=None):
        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        sent = {"Content-Length": str(len(data))} if headers is None else dict(headers)
        if authorization is not None:
            sent["Authorization"] = authorization
        connection.putrequest("POST", path)
        for name, value in sent.items():
            connection.putheader(name, value)
        connection.endheaders(data)
        response = connection.getresponse()
        # to the end of the connection: the server closes it once the request is fully handled
        answer = json.loads(response.fp.read())
        connection.close()
        return response.status, answer

    yield send
    server.shutdown()
    server.server_close()


def web_person(name: str) -> Sender:
    return Sender(channel="web", sender_id=name)


def test_the_shared_chat_over_http(post, script_model):
    def turn(name: str, *script, text: str = "hello"):
        model = script_model(*script)
        status, answer = post({"sender_id": name, "text": text})
        assert status == 200
        model.reply = answer["reply"]
        assert model.script == [], "the script was not played to its end"
        return model

    shared_chat.run(web_person, turn)


@pytest.mark.parametrize("authorization", [
    None, "", "Bearer", "Bearer ", KEY, f"Basic {KEY}", "Bearer wrong", f"Bearer {KEY[:-1]}",
    f"Bearer {KEY}x", f"Bearer {KEY.upper()}", "Bearer ü",
])
def test_without_the_right_key_nothing_happens(post, script_model, tmp_path, authorization):
    model = script_model("never")
    assert post(GOOD, authorization=authorization)[0] == 401
    assert model.seen == [] and not (tmp_path / "team.db").exists()


def test_keys_are_compared_in_constant_time(post, monkeypatch):
    compared = []
    real = web.hmac.compare_digest
    monkeypatch.setattr(web.hmac, "compare_digest", lambda a, b: compared.append((a, b)) or real(a, b))
    post(GOOD, authorization="Bearer wrong")
    assert compared == [(b"Bearer wrong", f"Bearer {KEY}".encode())]


@pytest.mark.parametrize(("status", "body", "options"), [
    (404, GOOD, {"path": "/other"}),
    (400, b"not json", {}),
    (400, b'{"sender_id": "dana", "text": "\xff"}', {}),
    (400, b'{"sender_id": "dana", "text": "\\ud800"}', {}),
    (400, {**GOOD, "channel": "cli"}, {}),
    (400, {**GOOD, "text": "  "}, {}),
    (400, {**GOOD, "sender_id": ""}, {}),
    (400, {**GOOD, "sender_id": 'a", "b'}, {}),
    (400, {**GOOD, "sender_id": "d" * 65}, {}),
    (400, {"text": "hello"}, {}),
    (413, {**GOOD, "text": "x" * web.MAX_BODY}, {}),
    (411, b"", {"headers": {}}),
    (411, b"", {"headers": {"Content-Length": "-1"}}),
    (411, b"", {"headers": {"Transfer-Encoding": "chunked"}}),
])
def test_a_bad_request_is_refused_and_nothing_is_written(post, script_model, tmp_path, status, body, options):
    model = script_model("never")
    assert post(body, **options)[0] == status
    assert model.seen == [] and not (tmp_path / "team.db").exists()


def test_a_request_of_exactly_the_limit_is_answered(post, script_model):
    script_model("ok")
    room = web.MAX_BODY - len(json.dumps({**GOOD, "text": ""}))
    assert post({**GOOD, "text": "x" * room}) == (200, {"reply": "ok"})


def test_the_managers_id_from_another_channel_is_a_stranger(team, post, script_model):
    model = script_model("who are you?")
    assert post({"sender_id": "boss", "text": "list the requests"})[0] == 200
    assert list(model.schemas) == ["request_join"]


@pytest.mark.parametrize("key", [None, "", "   ", "schlüssel"])
def test_it_does_not_start_without_a_key(monkeypatch, capsys, key):
    monkeypatch.setattr(web, "load_dotenv", lambda: None)
    monkeypatch.delenv("WEB_API_KEY", raising=False)
    if key is not None:
        monkeypatch.setenv("WEB_API_KEY", key)
    monkeypatch.setenv("WEB_PORT", "0")
    monkeypatch.setattr(web.WebServer, "serve_forever", lambda _self: pytest.fail("it started"))
    assert web.main() == 1
    assert "WEB_API_KEY" in capsys.readouterr().err


def test_it_listens_on_this_computer_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("WEB_HOST", raising=False)
    assert settings.web_host() == "127.0.0.1"


def test_a_port_that_is_not_a_number_is_named(monkeypatch, capsys):
    monkeypatch.setattr(web, "load_dotenv", lambda: None)
    monkeypatch.setenv("WEB_API_KEY", KEY)
    monkeypatch.setenv("WEB_PORT", "eighty")
    assert web.main() == 1
    assert "WEB_PORT" in capsys.readouterr().err
