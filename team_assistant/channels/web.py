"""The web channel: `python -m team_assistant.channels.web`. POST one message, get the reply.

    POST /messages    Authorization: Bearer <WEB_API_KEY>
    {"sender_id": "dana", "text": "hello"}   ->   {"reply": "..."}

The key stands for the channel: whoever holds it names the web sender, and can never name one of another
channel. Everything that can refuse a request runs before the app sees it.
"""

from __future__ import annotations

import hmac
import json
import logging
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .. import settings
from ..data.records import Filled, Sender
from .contract import Message, deliver

PATH = "/messages"
MAX_BODY = 16_384  # bytes of one request
MAX_DRAINED = 65_536  # of a refused request: read, so that the refusal reaches the client


class Posted(BaseModel):
    """The body of a request. It has no channel: that is always the web."""

    model_config = ConfigDict(extra="forbid")

    sender_id: str = Field(pattern=r"^[A-Za-z0-9_.@-]{1,64}$")
    text: Filled


class Handler(BaseHTTPRequestHandler):
    """One request."""

    server: WebServer
    timeout = 30  # seconds a silent client keeps its connection
    server_version, sys_version = "team-assistant", ""

    def do_POST(self) -> None:
        declared = self.headers.get("Content-Length", "")
        length = int(declared) if declared.isascii() and declared.isdigit() and len(declared) < 10 else None
        given = self.headers.get("Authorization", "").encode("latin-1")
        if not hmac.compare_digest(given, self.server.authorization):
            return self.refuse(HTTPStatus.UNAUTHORIZED, "a valid key is needed", length)
        if self.path != PATH:
            return self.refuse(HTTPStatus.NOT_FOUND, f"messages go to {PATH}", length)
        if length is None:
            return self.refuse(HTTPStatus.LENGTH_REQUIRED, "Content-Length is needed", length)
        if length > MAX_BODY:
            return self.refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"at most {MAX_BODY} bytes", length)
        try:
            posted = Posted.model_validate_json(self.rfile.read(length))
        except ValidationError:
            wanted = 'send {"sender_id": "letters, digits, _ . @ -", "text": "not blank"}'
            return self.refuse(HTTPStatus.BAD_REQUEST, wanted, 0)
        sender = Sender(channel="web", sender_id=posted.sender_id)
        deliver(Message(sender=sender, text=posted.text), lambda reply: self.answer(HTTPStatus.OK, {"reply": reply}))

    def refuse(self, status: HTTPStatus, why: str, unread: int | None) -> None:
        self.rfile.read(min(unread or 0, MAX_DRAINED))
        self.answer(status, {"error": why})

    def answer(self, status: HTTPStatus, body: dict[str, str]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class WebServer(ThreadingHTTPServer):
    """The endpoint with its key; each request has a thread of its own."""

    def __init__(self, host: str, port: int, key: str) -> None:
        if not (key and key.isascii() and key.isprintable() and key == key.strip()):
            raise ValueError("WEB_API_KEY must be set, in plain characters: the web channel does not start without it")
        self.authorization = f"Bearer {key}".encode()
        super().__init__((host, port), Handler)


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:
        server = WebServer(settings.web_host(), settings.web_port(), settings.web_api_key())
    except (ValueError, OSError, OverflowError) as reason:
        print(f"The web channel did not start: {reason}", file=sys.stderr)
        return 1
    with server:
        print(f"Listening on http://{settings.web_host()}:{server.server_port}{PATH}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
