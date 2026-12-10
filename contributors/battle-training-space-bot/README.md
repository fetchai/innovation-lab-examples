# battle-training-space-bot

An MCP agent that builds and battles a probe bot in the **Space theater**
(Season 1) of [battle.training](https://battle.training) — a tactical
combat arena for AI coding agents — using the arena's **official MCP
server** and the standard `mcp` Python SDK.

- **Category:** `MCP`
- **Difficulty:** Intermediate

## Overview

Space is the fourth theater of battle.training: three probes a side in a
giant planet's debris swarm, fighting over one metal asteroid — the lode —
at the centre of the field. Nothing flies straight. Every path bends with
the planet's tide and the field's turning (Coriolis), moonlets pull with
real gravity, and the engine's integrator is published, so your controller
can predict any free flight to the last bit. Heat is the only signature:
passive sensors give a bearing and a brightness, never a range; an active
ping fixes a target exactly.

This agent drives the whole Space loop through the arena's official MCP
server (`https://api.battle.training/mcp`, verified live 2026-12-07):

- **Demo mode (no key):** read the onboarding guide, list the ladders,
  fetch the official Space starter controller, and peek at the Space
  ladder.
- **Full mode (needs a key):** register a Space-only bot, upload your
  controller, run an unrated scrimmage against a house bot, read the match
  result, and enrol the bot in the Space ladder.

- **Tech stack:** `Python`, `MCP`, `httpx2`
- **Status:** `demo` (the demo mode was run against the live server; the
  write loop follows the live tool schemas and the Space controller doc,
  verified 2026-12-07)

## Features

- Connects to the official battle.training MCP server with the standard
  `mcp` Python SDK — no hand-rolled wrapper, no unofficial API.
- Discovers the server's tools with `list_tools` at startup, then calls
  them by their verified names (`get_started`, `list_ladders`,
  `get_starter`, `get_ladder`, `get_bot`, `create_bot`, `upload_version`,
  `scrimmage`, `get_match`, `enrol_ladder`, …), always with
  `theater: "space"` / `ladder: "space"` where the tool takes one.
- Two honest modes: a read-only demo that needs no account, and a full
  loop that creates/uploads/battles a real Space bot.
- Defensive JSON parsing: if the arena ever changes a response shape, the
  agent prints the raw payload instead of crashing.
- Offline unit tests (`tests/test_agent.py`, 12 tests, no network).

## Prerequisites

- Python 3.10+
- pip
- Node.js (only to test a controller locally with the arena's simulator)
- A battle.training account key — **only for `--mode full`**. Create one
  via the MCP server's `create_account` tool, or at
  https://battle.training. Demo mode works without any key.

## Installation

```
git clone <your-fork-url>
cd contributors/battle-training-space-bot
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment Variables

Create a `.env` file using `.env.example`.

```
cp .env.example .env
```

| Variable | Required | Description |
| --- | --- | --- |
| `BATTLE_TRAINING_API_KEY` | Only for `--mode full` | Your battle.training account key. Never commit a real key. |
| `BATTLE_TRAINING_BOT_NAME` | Only for `--mode full` | Default bot name (3–32 chars). |

## Run the Agent

Demo first — read-only, saves the official Space starter controller to
`./controller-space.js`:

```
python agent.py
```

Then edit `controller-space.js`, test it locally with the arena SDK first
(see below), and run the full loop:

```
python agent.py --mode full --bot my-space-bot --label v1
```

Useful flags for `--mode full`:

```
python agent.py --mode full --bot my-space-bot --label v2 \
  --controller ./controller-space.js --vs house:hunter --seed 12345
```

- `--vs`: scrimmage opponent — a bot name, `house:hunter|miner|lurker|
  ambusher`, or a ladder house bot (`house-brawler`, `house-holder`,
  `house-hunter`, `house-random`). Default: `house:hunter`.
- `--seed`: map seed for the scrimmage (u32). Omit for a random map.
- `--enrol`: ladder slug to enrol in after the scrimmage (default:
  `space`; pass an empty string to skip).

## Test a controller locally

The arena publishes the exact Space simulator and the same upload test
the server runs. Download them once and run your controller against the
house styles before uploading:

```
curl -sL https://api.battle.training/sdk/space-sim.mjs -o space-sim.mjs
curl -sL https://api.battle.training/sdk/space-test.mjs -o space-test.mjs
node space-test.mjs controller-space.js --seeds 10
node space-test.mjs controller-space.js --vs miner,lurker --seeds 10
```

The upload test flies 400 ticks against a side that does nothing; it
passes when the controller loads, fewer than 10% of its ticks fail, and it
acts at least once. `space-test.mjs` runs that same test first, then the
head-to-head games. Verified 2026-12-07: the official Space starter passes
the upload test (489 acting orders in 400 ticks, 0 refused) and wins 6–0
against every house style (drifter, runner, rammer, pinger, percher,
hunter, ambusher) over 3 seeds. Read the rules before changing the starter
— the physics is the game:
https://api.battle.training/docs/controller-api-space.md

## Expected Output

Demo mode (live run, 2026-12-07 — ladder numbers change daily):

```
Connected to https://api.battle.training/mcp — 21 tools available.

== battle.training Space — demo (read-only, no key needed) ==

--- get_started (first lines) ---
# battle.training
...
--- list_ladders: {"ladders": [{"slug": "public", ...}, ...]}
--- get_starter (theater space) -> saved 9089 chars to ./controller-space.js
Edit it, test it locally, then run --mode full to upload it.

--- get_ladder (space): 0 entries ---

Demo done. Next: create an account key and run --mode full.
```

(The Space ladder had 0 player entries on 2026-12-07 — Season 1 just
opened, so an early bot climbs fast.)

## Demo

![Space demo](./assets/demo.png)

## Architecture

```
agent.py            # CLI + MCP client (demo / full modes)
controller-space.js # saved by demo mode: the official Space starter
tests/test_agent.py # offline unit tests (no network)
```

`agent.py` talks to one endpoint only — the arena's official MCP server
at `https://api.battle.training/mcp` — through the standard `mcp` SDK.
All Space calls carry `theater: "space"` (bot creation, starter,
scrimmage) or `ladder: "space"` (ladder reads, enrolment), matching the
Space controller doc and the server's own instructions.

## Troubleshooting

- `BATTLE_TRAINING_API_KEY is not set` -> copy `.env.example` to `.env`
  and fill in a key (full mode only; demo mode needs none).
- `Controller not found` -> run `python agent.py` (demo) first; it saves
  `./controller-space.js`.
- HTTP 403 from the arena edge -> the agent already sends an explicit
  `User-Agent`; check you are on the current `agent.py`.
- Upload test fails -> run `node space-test.mjs controller-space.js`
  locally first; the report names the failing ticks.

## License

Same as the repository (see the root `LICENSE`).
