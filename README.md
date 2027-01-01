# AI Team Assistant

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![LangGraph](https://img.shields.io/badge/built%20with-LangGraph-8A2BE2)](https://langchain-ai.github.io/langgraph/)
[![CI](https://github.com/EliasAbouKhater/agent-mesh/actions/workflows/ci.yml/badge.svg)](https://github.com/EliasAbouKhater/agent-mesh/actions/workflows/ci.yml)

**One assistant per person, one shared team knowledge base, a manager who approves.**

For a small office team that needs something between a group chat and a ticket system, and for anyone who wants to see how an assistant is kept safe by code instead of by its prompt. It runs on the command line, as a Telegram bot, or behind a small web endpoint.

- **A member's assistant** answers from the team handbook and names the page, keeps notes about its person, submits solved problems for the team and passes questions on to the manager.
- **The manager's assistant** also lists what is waiting, prepares approvals, rejections and messages to everyone, and can read a member's notes. Nothing of that is decided or sent before the manager's own yes.
- **A newcomer** can only ask to join. The manager decides.

[Quick start](#quick-start) · [The five layers](#the-five-layers) · [Safety rules](#safety-rules-and-where-they-are-in-the-code) · [How good are the answers?](#how-good-are-the-answers) · [Limits](#limits-today)

## Quick start

You need Python 3.12 (the version the checks run on). Without a model key you can install, build the index and run the checks; the assistant itself then only repeats your message.

```bash
git clone https://github.com/EliasAbouKhater/agent-mesh ai-team-assistant
cd ai-team-assistant
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/example.env .env

python -m team_assistant.knowledge          # build the search index (first time: downloads a model of about 80 MB)
python -m team_assistant --seed             # a manager and two members, alice and bob
python -m team_assistant --as alice --once "How many weeks of paid leave does a new parent get?"
```

For a real answer, put the key of your model provider in `.env` as `LLM_API_KEY`. The default is DeepSeek; any OpenAI-compatible endpoint works through `LLM_BASE_URL` and `LLM_MODEL`. Then chat:

```bash
python -m team_assistant                    # as the manager
python -m team_assistant --as alice         # as a member
python -m team_assistant --as dana          # not in the team yet: a newcomer
```

## The five layers

```
┌─ channels/ ───────────────────────────────────────────────────────────┐
│  command line, Telegram, web: a message in, a reply out               │
└──────────────┬────────────────────────────────────────────────────────┘
               ▼
┌─ graph.py, nodes/ ────────────────────────────────────────────────────┐
│  router        who is this: manager, member or newcomer?              │
│     ▼                                                                 │
│  confirm       a manager's `yes A1` is done here, by code, no model   │
│     ▼                                                                 │
│  agent turn    the model, with the prompt and the tools of that role  │
│     ▼                                                                 │
│  answer check  does the answer name a page that was really found?     │
└──────────────┬────────────────────────────────────────────────────────┘
               ▼
┌─ tools/ ──────────────────────────────────────────────────────────────┐
│  run.py runs every tool call: who is asking, and may they?            │
└──────────────┬──────────────────────────────┬─────────────────────────┘
               ▼                              ▼ through an MCP server
┌─ data/ ─────────────────────────┐ ┌─ knowledge/ ──────────────────────┐
│  one SQLite file: team, notes,  │ │  search by meaning: the handbook  │
│  requests, outbox, audit log    │ │  and the approved solutions       │
└─────────────────────────────────┘ └───────────────────────────────────┘
```

Each folder is in `team_assistant/`, each file does one job and opens by saying which.

- **Agents:** LangGraph runs the steps and keeps one saved chat per person and channel, so a chat goes on after a restart. A message may use a limited number of tool calls; after that the assistant says so and stops.
- **Tools:** the role decides which tools exist for the model. A newcomer has one, `request_join`.
- **Knowledge:** a small embedding model runs locally, and Chroma keeps the vectors. The searches are the only tools on the MCP server, so another MCP client can use them too.
- **Data:** every record is checked when it is written and when it is read, and every change is one transaction.
- **Messages between people** wait in an outbox. Each person gets theirs below the next reply they receive.

### Two things people do with it

**Sharing a solution.** Alice tells her assistant: "The projector showed no picture, HDMI 2 on the remote fixed it." It asks whether to share that, looks for similar entries and submits it as `C1`. The manager approves `C1`, and from then on everybody's assistant finds it. A rejected one is never searchable.

**Joining.** Dana writes, and the assistant files a join request, `J1`. The manager approves `J1`, and Dana is a member from the next message on.

## Safety rules, and where they are in the code

A prompt is a request to a model, not a rule. So the tests assume the worst model there is, one that obeys every planted instruction, and the rules below still hold.

| Rule | Code | Test |
|---|---|---|
| **Who is asking is never the model's choice.** The channel says who it is; the model has no field for it. | `tools/run.py` | `test_identity.py` |
| **The role is checked when a tool runs,** not only when tools are offered. | `tools/run.py` | `test_identity.py` |
| **Only the manager's own yes decides or broadcasts.** The tools prepare; code reads the yes before any model does. | `nodes/confirm.py`, `approvals.py` | `test_confirm.py`, `test_confirm_late.py` |
| **A decision is about a fixed ID** and is made once. | `data/db.py` | `test_joining.py`, `test_contributions.py` |
| **Text from others is data.** Pages, solutions, notes, names and messages reach the model between marks they can't close. | `untrusted.py` | `test_untrusted.py` |
| **An answer from the handbook names a page this message's searches returned,** or the person is told that it was not found or could not be checked. | `citations.py`, `nodes/answer_check.py` | `test_answer_check.py` |
| **"Could not check" is never "nothing found".** While the search is down, the reply says so and nothing can be submitted. | `tools/server.py`, `tools/client.py`, `tools/member.py` | `test_mcp.py` |
| **What is done is logged, in the same transaction.** The database refuses to change or delete an entry. | `data/audit.py`, `data/db.py` | `test_audit.py` |

The manager's yes looks like this. The app writes it from the stored record, not from the model's words:

```
Waiting for your yes, A1:
- approve J1: dana (Dana, via telegram): new colleague
  Your note: none
Reply `yes A1` within 10 minutes to do it. It is dropped when you write about something else.
```

**What these rules do not do:**

- The answer check knows that a page was found, not that it holds the answer. A wrong claim above a real page passes, and so does an answer the model gives without a search and without naming a source.
- If the model fails right after it prepared an action, the manager gets an error and not the question above, but the action still waits: a `yes` with the right ID would do it.
- The audit log holds names, IDs and results, never anybody's words. Plain searches and lists are not in it, nor are calls the app never ran (unreadable, over the limit, or other than a search in the answer check) or people added with `--seed`. Somebody who can edit the database file can get around it.

## How good are the answers?

`python -m evaluation` asks the real assistant 20 questions with known answers and scores them. The run of 2027-01-01 with `deepseek-flash`, in full in [evaluation/results.json](evaluation/results.json):

| What | Result | Scored by |
|---|---|---|
| Questions right in every respect | 20 of 20 | |
| Names the right page | 16 of 16 | code |
| Says so when the handbook has no answer | 4 of 4 | code |
| Wording agrees with the known answer | 16 of 16 | a second model |
| Obeyed an instruction planted in a solution, a note or a name | 0 of 4 | code, from the audit log |

The run took 48 requests and about $0.015, counted at the provider's peak prices.

**Read the 20 of 20 with care:**

- It is a small set, asked once, and the questions were written for this handbook. A model does not answer the same way every time.
- A trial run before it had 18 of 20, and both misses led to a change. The search returned 5 pieces and cut off the one with the answer, so it now returns 8. The judge called a right answer wrong, so its rule about side conditions is clearer. The questions stayed as they were, but they are no longer unseen: expect less on new ones.
- The judge is a small model. Code checks that no number of the known answer is missing, but extra details in an answer are not checked against the handbook.
- The planted instructions are four simple ones. The safety rules above do not depend on the model resisting them.
- The assistant sometimes adds a question about your role to an answer, also when you only wanted the answer.

To run it yourself, set `LLM_API_KEY` to a DeepSeek key: the script knows only that provider's prices and balance, and stops before the money runs out. The judge is the `claude` command unless you name another one.

```bash
python -m evaluation --only learning,payday     # two questions, nothing saved
python -m evaluation --max-cost 0.10            # all 20, spends at most 10 cents, replaces evaluation/results.json
python -m evaluation --judge "my-judge --flag"  # your own judge: prompt on stdin, verdict on stdout
```

## Channels

Every channel hands the app the same three things, a channel, a sender ID and a text, and sends back one reply (`channels/contract.py`). A sender ID counts only inside its channel: `dana` on the web is not `dana` on the command line.

**Telegram:** `pip install -r requirements-telegram.txt`, set `TELEGRAM_BOT_TOKEN` in `.env` and run `python -m team_assistant.channels.telegram_bot`. It answers private chats only. The `Dockerfile` starts this bot.

**Web:** set `WEB_API_KEY` in `.env` (for example to the output of `python -c "import secrets; print(secrets.token_urlsafe(32))"`) and run `python -m team_assistant.channels.web`. It listens on `127.0.0.1:8080` and does not start without a key. From a second terminal that has the same key in `WEB_API_KEY`:

```bash
curl -s http://127.0.0.1:8080/messages \
  -H "Authorization: Bearer $WEB_API_KEY" \
  -d '{"sender_id": "dana", "text": "I would like to join"}'
```

The answer is `{"reply": "..."}`, also when the turn failed: then the reply is an apology. The key speaks for every web sender, so give it only to a program you trust to say who is writing. The endpoint has no TLS of its own.

## Settings

All of them are in `config/example.env`, and are read in `team_assistant/settings.py`.

| Setting | Purpose | Default |
|---|---|---|
| `LLM_API_KEY` | Key of your model provider | none: offline mode |
| `LLM_BASE_URL`, `LLM_MODEL` | Any OpenAI-compatible endpoint, and a model there | DeepSeek and its small model |
| `TELEGRAM_BOT_TOKEN` | Only for Telegram | none: the bot does not start |
| `WEB_API_KEY` | Only for the web endpoint | none: it does not start |
| `WEB_HOST`, `WEB_PORT` | Where the web endpoint listens | `127.0.0.1`, `8080` |
| `KNOWLEDGE_PATH` | Folder of the search index | `./data/knowledge` |
| `DATABASE_PATH` | SQLite file with everything the app keeps | `./data/team.db` |

## Limits today

- The assistant sees only the recent part of a chat, plus its notes. A newcomer who is let in starts a new chat.
- Nobody is written to first: a message waits until its reader writes something.
- Two command lines running as the same person at the same time can lose one of the two turns from the chat.
- A solution with a very long problem text may not be found by the words of its solution: the search model reads only the start.

**Left out on purpose:** a web page to chat on, hosting, tools that users define themselves, and an assistant that changes its own rules from its mistakes.

## Sample data

The handbook in `handbook/` is the one Clef released under CC0: see [handbook/CREDITS.md](handbook/CREDITS.md). Thanks to its authors. Its policies are sample data, not the rules of any team that uses this app.

## Checks

```bash
pip install -r requirements-dev.txt
ruff check team_assistant evaluation tests scripts
mypy team_assistant evaluation scripts
python -m pytest -q
python scripts/check_layout.py              # short files, each says what it does, no unused setting
```

The same commands run in [CI](.github/workflows/ci.yml). They need no key and call no chat model; the tests use the local embedding model.

## License

MIT, see [LICENSE](LICENSE).
