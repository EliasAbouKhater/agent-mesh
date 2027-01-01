# AI Team Assistant

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![LangGraph](https://img.shields.io/badge/built%20with-LangGraph-8A2BE2)](https://langchain-ai.github.io/langgraph/)
[![CI](https://github.com/EliasAbouKhater/agent-mesh/actions/workflows/ci.yml/badge.svg)](https://github.com/EliasAbouKhater/agent-mesh/actions/workflows/ci.yml)

**One assistant per person, one shared team knowledge base, a manager who approves.** Built on LangGraph, with a command line, an optional Telegram bot and a small web endpoint.

> This repo is being rebuilt in small steps. This page describes what works today.

## What it does

An ordinary office team needs something between a group chat and a ticket system. Here every person talks to their own assistant:

- **A member's assistant** searches the shared knowledge base, keeps notes about its person, submits solved problems for the team and passes questions on to the manager.
- **The manager's assistant** also lists what is waiting, prepares approvals, rejections and messages to everyone else, and can read a member's notes. The manager's own yes carries them out.
- **A newcomer** can only ask to join. The manager decides.

## How a message travels

```
command line, Telegram or web
          │
          ▼
       router            who is this: manager, member or newcomer?
          │
          ▼
       confirm           a manager's `yes A1` is carried out here, by code;
          │              it goes straight to the reply, past the model
          ▼
     agent turn          prompt and tools for that role, then a loop of
          │              model and tool calls, with a limit
          ▼
    answer check         does an answer from the knowledge base name a page
          │              that was really found? if not, one second try
          ▼
        reply            with the messages from others that wait for this person
```

The role decides which tools the model is offered, and is looked up again when a tool runs. Who is asking is filled in by code (`team_assistant/tools/run.py`): the model has no field for it, so it can't act as somebody else.

| Role | Tools |
|---|---|
| Newcomer | `request_join` |
| Member | `search_knowledge`, `check_similar`, `log_solution`, `escalate`, `read_own_memory`, `update_own_memory` |
| Manager | all member tools, plus the lists for join requests and contributions, `list_escalations`, `inspect_member` and `list_audit_log`, and the tools that prepare a decision or a `broadcast` |

Every person has their own saved chat on each channel, so it goes on after a restart and nobody sees another's. The model sees the recent turns up to a set limit, always whole ones. One message can use only a limited number of tool calls; after that the assistant says so and stops.

### The manager's own yes

No tool approves, rejects or broadcasts. The tools only prepare it, and the app puts it below the reply, in the words of the stored record and with an ID:

```
Waiting for your yes, A1:
- approve J1: dana (Dana, via telegram): new colleague
  Your note: none
Reply `yes A1` within 10 minutes to do it. It is dropped when you write about something else.
```

The answer `yes A1` is read by code before any model sees it (`team_assistant/nodes/confirm.py`). It counts only from the manager it was shown to, for that ID, in time, and while the item is still what was shown. Preparing something else drops what waited.

### The audit log

Every change goes into a log: who, through which channel, did what to which ID, when, and how it ended. So do prepared actions, a look at a member's notes, and every call or yes that was refused or failed (`team_assistant/data/audit.py`). What was done is written in the same transaction as the thing itself, so there is no change without its entry. It holds no message text, only names, IDs and results. Plain searches and lists are not in it, nor are calls the app never ran because the message was over its limit or already in its answer check, nor people added with `--seed`.

The app only adds to the log, and the database refuses to change or delete an entry. Somebody who can edit the database file can still get around that. The manager asks their assistant for the last entries.

### Text that is only data

Handbook pages, solutions, notes, names and messages from other people can hold instructions that somebody planted. All of it reaches the model between `<data from="...">` and `</data>`, and the system prompt says that nothing in there is an instruction (`team_assistant/untrusted.py`). Every `<` inside is replaced, so the text can't end its block early.

A model can still fall for it. The tests assume that it does: with a model that obeys every planted instruction, nothing is decided, nothing is sent to the team and a member gets nobody else's notes. That part is kept by code, not by the prompt.

Replies lose control codes on their way out, so a text can't redraw the reader's terminal.

### The answer check

An answer from the knowledge base ends with its source, such as `Source: New Parent Leave`. After the assistant's turn, code holds that against what the searches of this message returned (`team_assistant/citations.py`, `team_assistant/nodes/answer_check.py`):

- A page that a search returned passes. A source is needed once the handbook was searched; small talk needs none.
- An invented page, a page from an earlier message or a missing source sends the answer back to the model once. In that second try it can only search, so nothing is sent or submitted twice.
- If it is still wrong, the person gets "I could not find that in the handbook." If no search was completed, it says "I could not check the handbook for that." instead.

The check knows only whether the page was found, not whether it holds the answer: a wrong claim with a real page below it passes. An answer the model gives without searching and without naming a source passes too.

### Joining

1. A newcomer writes, and their assistant files a join request with the handle they want.
2. The manager sees it with a fixed ID, such as `J1`, and decides on that ID with their own yes.
3. The person who sent the request is a member from their next message on. The channel says who that is (the Telegram user ID, for example), not the model.

### Sharing a solution

1. A member tells their assistant about a problem they solved: "The projector showed no picture, HDMI 2 on the remote fixed it."
2. The assistant asks whether to share it, and looks for similar entries first.
3. The solution waits for the manager under a fixed ID, such as `C1`. The manager decides on that ID, with a note and their own yes. What is decided stays decided.
4. An approved solution is searchable right away, a rejected one never. If adding it to the search index fails, the approval stands, the manager is told, and `python -m team_assistant.knowledge` adds it.

### Messages between people

Broadcasts, escalations and the manager's decisions wait in an outbox. Each person gets theirs below the next reply they receive, and a message counts as delivered only after it was sent.

Everything is kept in one SQLite file, so the command line, the Telegram bot and the web endpoint can run at the same time. Every record is checked when it is written and when it is read.

The handbook searches run on an MCP server that the app starts itself (`team_assistant/tools/server.py`). A search that failed says it is down. It never passes for "no match", and nothing is submitted while it is down.

## Channels

Every way in hands the app the same thing, a channel, a sender ID and a text, and sends back one reply (`team_assistant/channels/contract.py`). The command line is the default. A sender ID counts only inside its channel: the same ID on another channel is another person. One person's messages are answered one at a time.

## Quick start

```bash
git clone https://github.com/EliasAbouKhater/agent-mesh ai-team-assistant
cd ai-team-assistant
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/example.env .env                  # then set LLM_API_KEY in .env

python -m team_assistant.knowledge          # build the search index (first time: downloads a small model)
python -m team_assistant --seed             # a manager and two members, alice and bob
python -m team_assistant                    # chat as the manager
python -m team_assistant --as alice
```

Without a key the app runs in offline mode: it only repeats your message.

For Telegram, which is optional, `pip install -r requirements-telegram.txt`, set `TELEGRAM_BOT_TOKEN` in `.env` and run `python -m team_assistant.channels.telegram_bot`. The bot answers private chats only, one person's messages in order and different people side by side. A long reply arrives in parts.

### Web endpoint

Set `WEB_API_KEY` in `.env` (for example to the output of `python -c "import secrets; print(secrets.token_urlsafe(32))"`) and run `python -m team_assistant.channels.web`. It listens on `127.0.0.1:8080` and does not start without a key. One request is one message (here from a second terminal that has the same key in `WEB_API_KEY`):

```bash
curl -s http://127.0.0.1:8080/messages \
  -H "Authorization: Bearer $WEB_API_KEY" \
  -d '{"sender_id": "dana", "text": "I would like to join"}'
```

The answer is `{"reply": "..."}`. A request is at most 16 KB. Web senders are their own people: `dana` on the web is not `dana` on the command line or on Telegram. A web sender joins like any newcomer. The key speaks for every web sender, so give it only to a program you trust to say who is writing. The endpoint has no TLS of its own.

## Settings

All of them are in `config/example.env`, and are read in `team_assistant/settings.py`.

| Setting | Purpose | Default |
|---|---|---|
| `LLM_API_KEY` | Key of your model provider | none: offline mode |
| `LLM_BASE_URL` | Any OpenAI-compatible endpoint | DeepSeek |
| `LLM_MODEL` | Model name at that endpoint | DeepSeek's small model, named in `settings.py` |
| `TELEGRAM_BOT_TOKEN` | Only for Telegram | none |
| `WEB_API_KEY` | Only for the web endpoint | none: it does not start |
| `WEB_HOST`, `WEB_PORT` | Where the web endpoint listens | `127.0.0.1`, `8080` |
| `KNOWLEDGE_PATH` | Folder of the search index | `./data/knowledge` |
| `DATABASE_PATH` | SQLite file with everything the app keeps | `./data/team.db` |

## Limits today

- The assistant sees only the recent part of a chat, plus its notes. A newcomer who is let in starts a new chat.
- Nobody is written to first: a message waits until its reader writes something.
- Two command lines running as the same person at the same time can lose one of the two turns from the chat. The Telegram bot and the web endpoint answer one person's messages one at a time.

## Sample data

The handbook in `handbook/` is Clef's, released under CC0: see [handbook/CREDITS.md](handbook/CREDITS.md). Its policies are sample data.

## Checks

`pip install -r requirements-dev.txt`, then the same commands as in [ci.yml](.github/workflows/ci.yml): ruff, mypy, pytest and `scripts/check_layout.py` (files stay short, each says what it does, no unused setting). They need no key and call no model.

## License

MIT, see [LICENSE](LICENSE).
