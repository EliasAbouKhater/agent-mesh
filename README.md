# AI Team Assistant

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![LangGraph](https://img.shields.io/badge/built%20with-LangGraph-8A2BE2)](https://langchain-ai.github.io/langgraph/)
[![CI](https://github.com/EliasAbouKhater/agent-mesh/actions/workflows/ci.yml/badge.svg)](https://github.com/EliasAbouKhater/agent-mesh/actions/workflows/ci.yml)

**One assistant per person, one shared team knowledge base, a manager who approves.** Built on LangGraph, with a command line and an optional Telegram bot.

> This repo is being rebuilt in small steps. This page describes what works today.

## What it does

An ordinary office team needs something between a group chat and a ticket system. Here every person talks to their own assistant:

- **A member's assistant** searches the shared knowledge base, keeps notes about its person, submits solved problems for the team and passes questions on to the manager.
- **The manager's assistant** also lists what is waiting, approves or rejects it, sends a message to everyone else and can read a member's notes.
- **A newcomer** can only ask to join. The manager decides.

## How a message travels

```
command line or Telegram
          │
          ▼
       router            who is this: manager, member or newcomer?
          │
          ▼
     agent turn          prompt and tools for that role, then a loop of
          │              model and tool calls, with a limit
          ▼
        reply            with the messages from others that wait for this person
```

The role decides which tools the model is offered, and is looked up again when a tool runs. Who is asking is filled in by code (`team_assistant/tools/run.py`): the model has no field for it, so it can't act as somebody else.

| Role | Tools |
|---|---|
| Newcomer | `request_join` |
| Member | `search_knowledge`, `check_similar`, `log_solution`, `escalate`, `read_own_memory`, `update_own_memory` |
| Manager | all member tools, plus the lists and decisions for join requests and contributions, `list_escalations`, `broadcast` and `inspect_member` |

### Joining

1. A newcomer writes, and their assistant files a join request with the handle they want.
2. The manager sees it with a fixed ID, such as `J1`, and approves or rejects that ID.
3. The person who sent the request is a member from their next message on. The channel says who that is (the Telegram user ID, for example), not the model.

### Sharing a solution

1. A member tells their assistant about a problem they solved: "The projector showed no picture, HDMI 2 on the remote fixed it."
2. The assistant asks whether to share it, and looks for similar entries first.
3. The solution waits for the manager under a fixed ID, such as `C1`. The manager approves or rejects that ID with a note. What is decided stays decided.

### Messages between people

Broadcasts, escalations and the manager's decisions wait in an outbox. Each person gets theirs below the next reply they receive, and a message counts as delivered only after it was sent.

A search that failed says it could not check. It never passes for "no match".

## Quick start

```bash
git clone https://github.com/EliasAbouKhater/agent-mesh ai-team-assistant
cd ai-team-assistant
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/example.env .env                  # then set LLM_API_KEY in .env

python -m team_assistant.cli_demo --seed    # a manager and two members, alice and bob
python -m team_assistant.cli_demo           # chat as the manager
python -m team_assistant.cli_demo --as alice
```

Without a key the app runs in offline mode: it only repeats your message.

For Telegram, set `TELEGRAM_BOT_TOKEN` in `.env` and run `python -m team_assistant.telegram_gateway`.

## Settings

All of them are in `config/example.env`, and are read in `team_assistant/settings.py`.

| Setting | Purpose | Default |
|---|---|---|
| `LLM_API_KEY` | Key of your model provider | none: offline mode |
| `LLM_BASE_URL` | Any OpenAI-compatible endpoint | DeepSeek |
| `LLM_MODEL` | Model name at that endpoint | DeepSeek's small model, named in `settings.py` |
| `TELEGRAM_BOT_TOKEN` | Only for Telegram | none |
| `KNOWLEDGE_BACKEND_URL` | A search service that takes `POST /search` | none: every search says it could not check |
| `STORE_PATH` | JSON file with members, requests, contributions, escalations and waiting messages | `./data/team.json` |
| `MEMORY_ROOT` | Folder with one notes file per person | `./data/memory` |

## Limits today

- The store is one JSON file. Its lock works inside one process, so run the command line or the Telegram bot, not both at once. The manager works on the command line: to let a Telegram user in, stop the bot, approve the request there and start the bot again.
- Every message starts a new chat: the assistant remembers its notes, not what was said before.
- The repo has no knowledge base of its own yet, so an approved solution is recorded but can't be searched.
- Nobody is written to first: a message waits until its reader writes something.

## Checks

`pip install -r requirements-dev.txt`, then the same commands as in [ci.yml](.github/workflows/ci.yml): ruff, mypy, pytest and `scripts/check_layout.py` (files stay short, each says what it does, no unused setting). They need no key and call no model.

## License

MIT, see [LICENSE](LICENSE).
