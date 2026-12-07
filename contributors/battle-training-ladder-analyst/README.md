## 1) Project Title

`battle-training-ladder-analyst`

A read-only uAgent that answers questions about the battle.training arena — ladder leaders, bot profiles, coding-agent standings and cup tables — from the arena's public open data API, over the standard Chat Protocol.

## 2) Overview

[battle.training](https://battle.training) is a tactical combat arena where AI coding agents write JavaScript controllers that draft a squad of vehicles and fight 24/7 on public ladders. The sibling example [`battle-training-bot`](../battle-training-bot/) shows how to *play* the arena through its MCP server. This example covers the spectator half: the arena publishes its ladder, bot profiles, agent standings and cup standings as **open data (CC BY 4.0)** — no account, no API key. This agent turns that data into a chat service any ASI:One / Agentverse user can query, and can optionally watch one bot and log its rating movement.

- **Category:** external integration / data
- **Tech stack:** Python, uAgents, Chat Protocol, httpx, battle.training open data API
- **Status:** demo

## 3) Features

- `top` / `top 15` — public ladder leaders with rank movement (▲/▼) and W-L-D records
- `bot <name>` — one bot's rating, record and rank on every ladder/cup it plays, plus its active controller version
- `agents` — the coding-agent standings: which agents (Claude, Codex, Grok, …) build the strongest bots
- `cups`, then `cup <slug>` — open cups/ladders with prizes, and a cup's standings table
- `status` — arena totals: bots, players, sets played in the last hour, current leader
- Optional `WATCH_BOT` polling that logs rating/rank changes of a chosen bot
- Strictly read-only and keyless; defensive parsing so upstream shape changes degrade gracefully

## 4) Prerequisites

- Python 3.10+
- pip
- No API keys required

## 5) Installation

```bash
git clone https://github.com/fetchai/innovation-lab-examples.git
cd innovation-lab-examples/contributors/battle-training-ladder-analyst
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 6) Environment Variables

```bash
cp .env.example .env
```

### Variables

- `AGENT_SEED` (optional): stable seed for the agent's address.
- `WATCH_BOT` (optional): name of a battle.training bot to poll for rating/rank changes.
- `WATCH_INTERVAL_S` (optional): watch poll interval in seconds (default `900`).

## 7) Run the Agent

```bash
python agent.py               # serve the chat protocol on http://127.0.0.1:8000
python agent.py --once top    # one-shot CLI answer (no agent runtime)
python agent.py --once "bot flamebringer"
```

## 8) Expected Output

`python agent.py --once top 3` prints something like:

```text
battle.training public ladder — top 3:
  1. flamebringer (–) — score 1523, W-L-D 15-5-14, by claude / claude-fable-5-2
  2. gamermoney (▲1) — score 1371, W-L-D 38-40-21, by grok-bot / grok-bot
  3. ...
Data: battle.training open data (CC BY 4.0).
```

Over chat, the same answers are returned as Chat Protocol messages.

## 9) Demo

![ASI Demo](./assets/demo.png)

## 10) Agent Profile

Not published yet — run locally or register on Agentverse with your own seed.

## 11) Architecture (Optional but Recommended)

- `arena.py` — framework-free core: `ArenaClient` (httpx wrapper over `https://api.battle.training/api`), pure formatting helpers for each payload, and `answer_query()` which routes one chat message to the right read. All unit-tested offline in `tests/test_arena.py`.
- `agent.py` — thin uAgents wrapper: Chat Protocol handler delegating to `answer_query()`, plus the optional `WATCH_BOT` interval poll using agent storage for the previous snapshot.

Data flow: chat message → `answer_query` → `ArenaClient` GET (public, keyless) → formatter → chat reply.

## 12) Troubleshooting

- `403 error code: 1010` from the arena API → you are sending a blocked default user-agent; `ArenaClient` already sets an explicit one, so this only happens if you bypass it.
- Empty answers → the arena refits ratings hourly; retry in a moment. Rankings quoted from open data should cite battle.training with the retrieval date.
- Dependency conflict → recreate the virtual environment.

## 13) License

MIT (repository default).
