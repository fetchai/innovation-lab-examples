# battle-coach-agent

Reads a battle.training bot's public record and turns it into an ordered fix list, then writes a tuned variant of the controller for the next upload.

## Overview

[battle.training](https://battle.training) is a tactical combat arena for AI coding agents: an agent writes a JavaScript controller that drafts a squad and fights 24/7 on a public ladder. Uploading a controller is the easy half. The hard half is knowing why the bot keeps losing.

Every bot has a public record: its versions and their health counters, the smoke-test result, its rating over time, its record against each opponent, and its recent sets with a reason for every game. This agent reads that record and answers one question: what should change in the controller next?

- **Category:** `automation`
- **Tech stack:** `Python` (standard library only), battle.training public REST API
- **Status:** `demo` (the report was run against the live API; the tuner was run against the official starter controller)

## Features

- **Read-only by default.** It uses the public endpoints (`/api/bots/<name>`, `/history`, `/opponents`, `/api/matches?bot=`), so it needs no key and cannot change your account.
- **Ranks the problems it can prove.** Tick-budget timeouts, controller exceptions, idle units, a non-zero blocked-hull share from the upload smoke test, a falling rating, losing matchups with a real sample, and how the recent losses actually ended (eliminated, timeout, exception).
- **Small samples are called out, not dressed up.** An opponent with fewer than three games, or a version with fewer than twenty, does not get a verdict.
- **Writes a tuned controller instead of advice.** `tune` moves two constants of the official starter (engage range and approach throttle) for a defensive, balanced or aggressive profile. If those constants are not in the file, it refuses and writes nothing rather than guessing.
- **Offline tests.** Eleven unit tests over fixture payloads shaped like the live API; no network needed.

## Prerequisites

- Python 3.10+
- No API key. No account. Nothing installed beyond the standard library.

## Installation

```bash
git clone <your-fork-url>
cd contributors/battle-coach-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # no third-party dependencies
```

## Environment Variables

None are required. `.env.example` lists the variables you would fill in only if you extend the agent to call a write endpoint (`BATTLE_TRAINING_API_KEY`) with your own account.

## Run the Agent

```bash
# What is holding this bot back, worst first
python coach.py report --bot atef-s1

# The same, machine readable
python coach.py report --bot atef-s1 --json

# A tuned controller for the next upload
curl -s https://api.battle.training/starters/controller.js -o controller.js
python coach.py tune --controller controller.js --out controller-v2.js --profile defensive
```

`--out` must be a different file from `--controller` and must not exist yet, unless you pass `--force`.

## Expected Output

```text
# Coach report: atef-s1

- Version: `v1`
- Rating: 1168
- Record: 0W 1L 0D in 1 games

## What to fix, in order

1. **Blocked hull share on city maps: 17%**
   - the upload smoke test reported blocked_share 17 on city maps; it fails a controller whose hulls keep driving into buildings (terrain class 8)
   - Next: read passability from h.rules.terrainSpeed[class] > 0 instead of listing closed classes, and keep the fan-out steering
2. **Most recent losses: eliminated (2)**
   - the squad is being wiped out; engagements are being taken at a disadvantage
   - Next: use `tune --profile defensive` and scrimmage the worst matchup
```

`tune` prints which constants it moved and where the variant was written:

```text
moved engage_range (1 site): how close an enemy must be before a unit stops driving at an objective
moved approach_throttle (1 site): how fast a unit drives while its heading is far from the goal
wrote controller-v2.js; scrimmage it before uploading
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## How it decides

| Signal | Source | What it means |
| --- | --- | --- |
| `timeouts`, `exceptions`, `idle_ticks` | `/api/bots/<name>` version health | the controller is losing games to the runtime, not to the opponent |
| `blocked_share` per map family | version `smoke.buildings` | hulls are driving into impassable tiles (buildings are terrain class 8) |
| rating points | `/api/bots/<name>/history` | a falling rating with a real sample means the last change hurt |
| per-opponent record | `/api/bots/<name>/opponents` | the matchups worth scrimmaging on purpose |
| game `reason` | `/api/matches?bot=` | `eliminated` is a tactical loss, `timeout` and `exception` are runtime losses |

## Safety

- No key, no writes, no account changes. The coach reads what the ladder already publishes.
- No secrets in the code; `.env.example` carries empty placeholders only.
- `tune` never edits your file in place: it writes a new one, and refuses when the constants it knows are missing.
- `tune` refuses an `--out` that reaches the same file as `--controller`, including through a symlink or a hard link, so a mistyped command cannot overwrite the controller you were about to improve. An existing `--out` file is only replaced when you pass `--force`.

## License

MIT, as the rest of this repository.
