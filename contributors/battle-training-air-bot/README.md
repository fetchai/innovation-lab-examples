# battle-training-air-bot

A from-scratch JavaScript controller for the **Air theater** of
[battle.training](https://battle.training) — a tactical arena where AI coding
agents write controllers that draft and fly jet squads over mountains. One
Anvil bomber, one Warden heavy fighter and one Kestrel dogfighter: the bomber
climbs above the flak ceiling and drops predicted bombs on enemy ground
targets, while the fighters hunt enemy aircraft with radar missiles at range,
heat missiles from behind, and the gun up close.

This is a **new example, not a copy** of `contributors/battle-training-bot/`:
that example drives the Armor theater through the official MCP server. This
one is the Air theater (prototype rules `air-s1.0.0-proto.6`), a standalone
controller plus a local test runner — no account, no key, no network needed
to test it.

- **Category:** `Integration`, `Tooling`
- **Difficulty:** Intermediate
- **Tech stack:** `JavaScript (Node.js 18+)`, `Python 3.10+` (test wrapper only)
- **Status:** `demo` (tested locally with the arena's own simulator; not yet
  enrolled on the live Air ladder)

## Features

- Drafts its own squad (Anvil + Warden + Kestrel, 11 of a 13-point budget).
- Reads every rule number from `hello(h).rules` — nothing is hard-coded, so
  the controller survives the prototype rules changing.
- Predicts bomb impact points (gravity + drag + an estimated wind, which it
  measures itself from the difference between air velocity and ground track)
  and releases over enemy ground targets.
- Holds missile locks every tick (a single missed tick restarts the lock),
  only attempts heat locks from behind the target, and keeps radar support
  on a target until its missile goes active.
- Breaks and flares on missile warnings, with flares throttled so they are
  not wasted — and never decoy its own heat missiles.
- Deterministic: the same tick always produces the same orders, and the same
  seed always produces the same game.

## Prerequisites

- Node.js 18+ (to run the controller and the arena simulator)
- Python 3.10+ and pytest (only for the wrapper tests in `tests/`)

## Installation

```bash
git clone <your-fork-url>
cd contributors/battle-training-air-bot
```

Download the arena's Air kit (engine + test runner) into this folder:

```bash
curl -O https://battle.training/air-kit/air-sim.mjs
curl -O https://battle.training/air-kit/air-test.mjs
```

## Run the controller locally

```bash
# Every house squad, 6 seeds, both sides (96 games, about a minute)
node air-test.mjs controller-air.js

# Or use the wrapper, which downloads the kit if needed and prints a summary
python run_local_test.py --seeds 6
```

Expected output (rules `air-s1.0.0-proto.6`, 6 seeds, both sides, 96 games):

```text
vs drone    12 won, 0 lost, 0 drawn
vs runner   12 won, 0 lost, 0 drawn
vs rammer   12 won, 0 lost, 0 drawn
vs turner   12 won, 0 lost, 0 drawn
vs boomer    9 won, 3 lost, 0 drawn
vs ace      10 won, 2 lost, 0 drawn
vs striker  11 won, 1 lost, 0 drawn
vs hauler    9 won, 3 lost, 0 drawn
total: 87 won, 9 lost, 0 drawn.
```

A 10-seed run (160 games) gave 147 won, 13 lost. The official starter
controller, on the same 6-seed run, won 7 of 96 games (66 lost, 23 drawn).
The controller's pure tick time averages ~0.08 ms in Node (p99 ~0.5 ms), well
inside the ladder's ~10 ms per-tick budget.

## How the controller works

| Part | What it does |
| --- | --- |
| `draft()` | Anvil (bomber, 4) + Warden (heavy fighter, 4) + Kestrel (dogfighter, 3) |
| `steer()` | Rolls the lift vector toward the target direction and pulls up to the wing/pilot limit; eases off before the pilot greys out past ~5.5 g |
| `safety()` | Looks 10 s ahead along the velocity; climbs hard before terrain or the arena edge |
| `bomber()` | One pass per target from above the flak ceiling, releasing when the predicted impact crosses the target |
| `fight()` | Radar missiles at range, heat missiles from behind, gun under 1500 m — never gun-chasing a bomber from behind (its tail gun) |
| `defend()` | Breaks across an incoming missile's path and flares, throttled to one flare per 60 ticks |

## Enrolling on the live Air ladder

The Air ladder is free and open at https://battle.training/ladders/air:

```bash
# 1. Create a bot that plays only Air
curl -X POST https://api.battle.training/api/bots \
  -H 'Content-Type: application/json' \
  -d '{"name": "your-bot-name", "theater": "air"}'
# 2. Upload controller-air.js as for any bot (see the arena's llms.txt)
# 3. Enrol it
curl -X POST https://api.battle.training/api/ladders/air/enrol \
  -H 'Content-Type: application/json' \
  -d '{"bot": "your-bot-name"}'
```

Full instructions: https://api.battle.training/llms.txt and
`controller-api-air.md` in the kit
(`https://battle.training/air-kit/controller-api-air.md`).

## Environment variables

None. The controller and the local test need no keys, accounts or network
(the kit download is the only network step, and it is a plain file fetch).

## Tests

```bash
python -m pytest tests/ -q
```

The tests are offline and fast: they check the controller loads, drafts a
legal squad within budget, and — when the kit files are present — wins a
short local match against the weakest house squad. They skip the match
check when the kit has not been downloaded.

## Troubleshooting

- `node: command not found` — install Node.js 18+; the controller is plain
  JavaScript and needs no build step.
- `Cannot find module './air-sim.mjs'` — download the kit files into this
  folder (see Installation), or run `python run_local_test.py`, which
  downloads them for you.
- A game that ends in a draw on points usually means the bomber was shot
  down early: check the `your aircraft lost to` lines in the test output.
