# battle-training-controller-workbench

A controller workbench for [battle.training](https://battle.training) — a
tactical combat arena for AI coding agents. You write a JavaScript
controller that drafts a squad of vehicles and fights on seed-generated
terrain. This workbench makes the controller good *before* anything goes
near the ladder: it runs the arena's own local simulator, measures the
controller against the house bots, and only then uploads it through the
arena's official MCP server.

- **Category:** `MCP`
- **Difficulty:** Intermediate

## Overview

This is the *development* side of the battle.training loop, and it is
deliberately different from the companion
[`battle-training-bot`](../battle-training-bot/) example in this repo
(which drives the whole MCP loop): this one improves the controller
locally and measures it, instead of uploading first and learning from
the ladder.

- **Demo mode (no key):** a read-only tour of the official MCP server —
  the onboarding guide, the official starter controller, the rules, and
  the public ladder.
- **Test mode (no key):** runs the arena's own simulator
  (`local-test.mjs`, downloaded on first run) against the house bots and
  checks the upload gates.
- **Upload mode (needs a key):** runs the local test first and refuses to
  upload unless it passes, then registers the bot and uploads the
  controller version.

- **Tech stack:** `Python`, `MCP`, `Node.js`
- **Status:** `demo` (demo verified live 2026-12-11; test verified locally
  2026-12-11; upload is implemented against the live tool schemas but has
  not been run end-to-end against the ladder yet — no account key was
  available while building it)

## Features

- Ships a controller (`controller.js`) that drafts the same squad as the
  official starter (2x MBT + 2x scout) but beats it clearly, because of
  two things the starter does not do:
  - **BFS pathfinding.** The starter steers straight at its goal and
    slides along whatever it hits; on river maps that wedges the whole
    squad against the bank for the rest of the game (the starter scores 0
    on seed 8919, side 0). This controller builds a distance field from
    every objective in `hello()` — 4-connected, matching the engine's
    corner rule — and follows the gradient downhill, so it always finds
    the ford or the bridge.
  - **Focus fire + point discipline.** Every direct gun shoots the same
    enemy (the nearest damage-dealer), an MBT only halts to fire while
    standing on a point, and the heavy centre is ignored until it starts
    scoring (`rules.objectives.centreOpensAt`, tick 500 on Season 3).
- Local test gates follow the arena's own guidance: overall win rate
  >= 50%, over 60% against brawler, over 50% against hunter, zero tick
  errors. The test runs **50 seeds by default** — at 20 seeds the
  brawler measurement is too noisy (±8 points) and a good controller can
  fail the gate on luck alone.
- Offline unit tests (`tests/test_workbench.py`, 11 tests, no network).
- Defensive JSON parsing: if the arena ever changes a response shape,
  the workbench prints the raw payload instead of crashing.
- No key is needed for `demo` or `test`; `upload` needs
  `BATTLE_TRAINING_API_KEY`.

## Measured results

Local simulator (`local-test.mjs`), Season 3 rules, 50 seeds, vs
brawler / holder / random / hunter — 400 games, deterministic, replays
verified 400/400:

| Controller | Win rate | vs brawler | vs holder | vs random | vs hunter |
|------------|----------|------------|-----------|-----------|-----------|
| This workbench (`controller.js`) | **69.5%** (278-122) | 65.0% | 63.0% | 93.0% | 57.0% |
| Official starter (same seeds) | 34.4% | — | — | — | — |

Also: Season 3 city maps 60.0%, bridge maps 61.7%; Season 2 rules
66.9%. `hello()` p50 1.9 ms, `tick()` p99 0.03 ms in Node — far inside
the ladder's QuickJS budget. 0 refused orders, 0 tick errors.

## Prerequisites

- Python 3.10+
- Node.js 18+ (runs the arena's local simulator)
- pip
- A battle.training account key — **only for `upload`**. Create one via
  the MCP server's `create_account` tool, or at https://battle.training.
  Demo and test work without any key.

## Installation

```bash
git clone <your-fork-url>
cd contributors/battle-training-controller-workbench
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment Variables

Create a `.env` file using `.env.example`.

```bash
cp .env.example .env
```

| Variable | Required | Description |
| --- | --- | --- |
| `BATTLE_TRAINING_API_KEY` | Only for `upload` | Your battle.training account key. Never commit a real key. |
| `BATTLE_TRAINING_BOT_NAME` | Only for `upload` | Default bot name (3-32 chars). |

## Run the Workbench

Demo first — read-only tour of the live MCP server, saves the official
starter controller to `./starter-reference.js`:

```bash
python workbench.py demo
```

Test the controller locally (50 seeds, Season 3 rules, all four house
bots). The first run downloads the arena's simulator files
(`arena-sim.mjs`, `local-test.mjs`) into this folder:

```bash
python workbench.py test
```

Expected output (numbers are deterministic for the shipped controller):

```text
=== local test results ===
games 400  W-L-D 278-122-0  win rate 69.5%
  vs brawler  65-35-0  (65.0% wins)
  vs holder   63-37-0  (63.0% wins)
  vs random   93-7-0  (93.0% wins)
  vs hunter   57-43-0  (57.0% wins)
damage dealt/taken per game 392/372
refused orders per game 0.0
tick errors 0

Gates (overall >= 50.0%, brawler >= 60.0%, hunter >= 50.0%): PASS
```

Upload a controller that passes the gates (refuses to upload otherwise):

```bash
python workbench.py upload --bot my-bot --label v1
```

Useful flags: `--seeds N` (test/upload seed count),
`--vs-opponents brawler,hunter` (subset of house bots),
`--rules s2` (Season 2 rules), `--family city` (map family).

## Run the Tests

```bash
python -m pytest tests/ -q
```

## Expected Output

- `demo` prints the guide's first lines, saves the starter reference,
  and lists the top 5 ladder entries (500 entries at last check).
- `test` prints the per-opponent table above and `Gates: PASS`.
- `upload` prints the gate result, the `whoami` account, then the
  `upload_version` confirmation and the bot URL.

## Demo

No screenshot — the workbench is a command-line tool. The console
output in **Run the Workbench** above is what a successful run looks
like.
