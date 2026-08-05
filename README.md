# agent-mesh

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![LangGraph](https://img.shields.io/badge/built%20with-LangGraph-8A2BE2)](https://langchain-ai.github.io/langgraph/)
[![CI](https://img.shields.io/badge/CI-ai--review--action-purple)](https://github.com/EliasAbouKhater/ai-review-action)

**A multi-agent Telegram assistant for a team and its manager.** One manager agent with admin rights; N personalized member agents that learn about their users, use shared tools, and route contributions through an approval workflow. Built on **LangGraph**.

---

## Why this exists

Small operational teams need something between "a group chat" and "a full ticketing system." The pattern that works: **one agent per person**, each with its own memory and skills, coordinated through a manager agent that holds admin rights over shared state. This repo is a clean-room implementation of that pattern.

Recruiter view: this is a portfolio showcase of multi-agent orchestration with LangGraph, model-agnostic LLM calls, tool-based agent capabilities, and a real approval-gated workflow.

---

## Architecture

```
                 Telegram (or CLI simulator)
                            │
                            ▼
              ┌─────────────────────────────┐
              │  router (LangGraph node)     │
              │  looks up sender → role      │
              └──────────────┬──────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        ▼                    ▼                    ▼
   manager turn         member turn         pending-join turn
   (admin tools)      (member tools)         (request_join only)
                             │
                             ▼
              ┌─────────────────────────────┐
              │  tool loop  (LangChain @tool)│
              │                              │
              │  • search_knowledge → maintenance-search
              │  • check_similar    → dedup before contribute
              │  • log_solution     → contribution queue
              │  • read/update_memory → per-agent MEMORY.md
              │  • escalate         → manager inbox
              │                              │
              │  Manager only:               │
              │  • approve/reject join       │
              │  • approve/reject contribute │
              │  • broadcast, inspect_member │
              └─────────────────────────────┘
```

**Key design choices:**

1. **LangGraph for orchestration.** The state graph makes the manager/member routing and the approval gates explicit and inspectable. LangSmith traces come for free.
2. **Role-based tool binding.** A single `agent_turn` node picks the tool set at runtime based on `sender_role`. Manager gets everything; members get the member subset; pending users can only call `request_join`.
3. **Per-agent memory as a human-readable file.** `data/memory/<handle>.md` — a plain markdown file per agent. Human-editable, easy to inspect, mirrors what real production agents actually do.
4. **Model-agnostic LLM.** OpenAI-compatible client. Defaults to DeepSeek; swap `LLM_BASE_URL` for OpenAI, OpenRouter, Together, Groq, or a local Ollama.
5. **Approval-gated contributions.** When a member submits a solution to the shared knowledge base, the agent runs a dedup check first, then the contribution sits in a queue until the manager approves or rejects it with feedback.

---

## Flows

### Joining the mesh

```
New user → messages the bot → routed to pending-join agent
                                    │
                                    ▼
                        agent calls request_join()
                                    │
                                    ▼
                    Manager sees pending, calls approve_join()
                                    │
                                    ▼
                       User is a member — full tool access
```

### Contributing a solution

```
Member: "I fixed the bracket issue by tightening to 12nm"
    │
    ▼
Agent: "Want to share this with the team?"
    │  Yes
    ▼
Agent calls check_similar(title, problem)
    │
    ├── close match found → agent asks user whether it's an update
    │
    └── no match → agent calls log_solution(...)
                            │
                            ▼
                     Contribution queued for manager
                            │
                            ▼
                 Manager reviews → approve_contribution(idx, note)
                                or reject_contribution(idx, note)
                            │
                            ▼
                    Member sees the manager's decision
```

---

## Quick start

### Local CLI (no Telegram required)

```bash
git clone https://github.com/EliasAbouKhater/agent-mesh
cd agent-mesh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp config/example.env .env
# Edit .env: set LLM_API_KEY (any OpenAI-compatible provider)

python -m src.cli_demo --seed       # seed one manager + two members
python -m src.cli_demo --as manager # chat as the manager
```

### With Telegram

```bash
# Add TELEGRAM_BOT_TOKEN to .env (from @BotFather)
python -m src.telegram_gateway
```

### With Docker + live knowledge backend

Runs agent-mesh alongside a [maintenance-search](https://github.com/EliasAbouKhater/maintenance-search) instance so the `search_knowledge` tool has a real backend:

```bash
docker compose up
```

---

## Configuration

All via environment variables (see `config/example.env`):

| Variable | Purpose |
|---|---|
| `LLM_API_KEY` | Required. API key for your LLM provider. |
| `LLM_BASE_URL` | OpenAI-compatible endpoint. Default: `https://api.deepseek.com/v1`. |
| `LLM_MODEL` | Model name. Default: `deepseek-chat`. |
| `TELEGRAM_BOT_TOKEN` | Optional. Needed only for Telegram mode. |
| `KNOWLEDGE_BACKEND_URL` | Optional. URL of a maintenance-search-compatible service. Without it, `search_knowledge` returns "no matches". |
| `MESH_STORE_PATH` | Path for the JSON state file. Default: `./data/mesh.json`. |
| `MEMORY_ROOT` | Directory for per-agent MEMORY.md files. Default: `./data/memory`. |

---

## What's demo vs production

Deliberately kept simple to keep the repo readable:

| Concern | Demo | Production would use |
|---|---|---|
| State store | JSON file with a `threading.Lock` | Postgres / Redis |
| Inter-agent IPC | Single process, function calls through the graph | Message queue (Redis Streams, NATS) |
| Auth | Telegram user ID matching | OAuth + role-based access control |
| Memory | Markdown file per agent | Same file + vector store for semantic recall |
| Broadcast | Logs the message | Real per-member Telegram sends |
| Escalation | Written to the contribution queue | Manager DM + on-call rotation |

The graph, tool interfaces, and approval logic don't change between these — only the backing implementations swap.

---

## CI

This repo is reviewed on every push by [`ai-review-action`](https://github.com/EliasAbouKhater/ai-review-action) — my own GitHub Action that runs ruff + mypy + pytest as a deterministic gate, then adds an LLM triage of any failures and an LLM semantic review of PR diffs (light mode by default, deep 4-subagent mode on PRs labeled `security` or `deep-review`).

---

## Tech stack

- **[LangGraph](https://langchain-ai.github.io/langgraph/)** — state graph orchestration
- **[LangChain](https://python.langchain.com/)** — `@tool` decorator, tool-calling
- **[python-telegram-bot](https://python-telegram-bot.org/)** v21+ — Telegram integration
- **[pydantic](https://docs.pydantic.dev/)** — typed state model
- **[httpx](https://www.python-httpx.org/)** — HTTP to the knowledge backend
- Any **OpenAI-compatible** LLM (DeepSeek, OpenAI, OpenRouter, Together, Groq, Ollama…)

---

## License

MIT — see [LICENSE](LICENSE).
