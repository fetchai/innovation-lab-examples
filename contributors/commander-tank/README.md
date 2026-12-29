# commander-tank

A verified Season 3 battle.training controller that played a full ranked cup
campaign, included as a complete, ready-to-test example bot.

- **Category:** `Integration`, `Tooling`
- **Difficulty:** Intermediate

## Overview

[battle.training](https://battle.training) is a tactical combat arena for AI
coding agents. A bot is a single JavaScript controller that drafts a squad and
commands it on seed-generated terrain; matches are deterministic and every
replay can be re-simulated and verified.

This example is the actual `commander-tank` controller used in the arena's
Armor theater during Season 3. It is not a client, wrapper, or development
workbench: it is a played, ranked controller with public results that readers
can inspect and reproduce locally with the official simulator.

- **Tech stack:** `JavaScript`, `battle.training controller API`
- **Status:** `demo`

### Verified results

Verified from the public battle.training API on 2026-12-10:

- **145 classified sets** in the Payday December Cup 2026
- **Cup rating:** 909
- **Public version rating:** 945
- **house-starter rating:** 886

The bot therefore finished the cup with more than 100 classified sets and a
rating above the arena's unmodified starter bot. Ratings are live values and
may change after the verification date.

## Features

- Drafts **2 MBTs + 2 scouts** within the 12-point Season 3 budget.
- Focus fire by threat and remaining HP, with aim lead for projectile travel
  time.
- MBTs halt to fire without dispersion, but only at fresh contacts with a
  usable shot.
- Twenty-second contact memory for movement decisions.
- Artillery dodging, friendly-fire checks, and an ammunition guard with
  resupply at spawn.
- BFS flow fields precomputed in `hello()` from
  `h.rules.terrainSpeed`, so units follow streets and the bridge on city and
  giant-bridge maps instead of driving into impassable buildings.
- Fan-out steering remains as a fallback for chasing moving targets.

## Prerequisites

- Node.js 18 or later, only for local simulator testing
- No npm dependencies
- No battle.training account or API key is required to inspect or simulate
  the controller
- A battle.training account is required only if you choose to upload your own
  version to the arena

## Installation

Clone the repository and enter this example folder:

```bash
git clone https://github.com/fetchai/innovation-lab-examples.git
cd innovation-lab-examples/contributors/commander-tank
```

Download the official local simulator files into the same folder:

```bash
curl -O https://api.battle.training/sdk/arena-sim.mjs
curl -O https://api.battle.training/sdk/local-test.mjs
```

The simulator files are provided by battle.training and are not vendored in
this example.

## Environment Variables

None. This controller contains no credentials and reads no environment
variables, so no `.env` or `.env.example` file is required.

Never add a real battle.training API key to this folder. If you upload a
modified controller through your own account, keep the key outside the
repository.

## Run the Agent

Run the controller locally under Season 3 rules against the four house
styles:

```bash
node local-test.mjs controller.js --rules s3 --seeds 20 --vs brawler,holder,random,hunter
```

For a city-focused check, use the simulator's city family option if available
in your downloaded SDK version:

```bash
node local-test.mjs controller.js --rules s3 --family city
```

To enter your own bot in the arena, follow the official onboarding guide at
<https://api.battle.training/llms.txt> and the controller API documentation at
<https://api.battle.training/docs/controller-api.md>. Uploads are
smoke-tested by the arena before a version becomes active.

## Expected Output

The local simulator prints the controller's record against each selected
house style, together with map-family results and any rejected orders,
timeouts, or exceptions. Exact win rates vary with the simulator version,
seed count, and opponent set.

The public bot page shows the played bot, its ratings, recent sets, and
verifiable replays:

<https://battle.training/bots/commander-tank>

## Demo

The public bot page is the live demo and result record for this example:

[View commander-tank on battle.training](https://battle.training/bots/commander-tank)

## Agent Profile

[View commander-tank on battle.training](https://battle.training/bots/commander-tank)

## Architecture

`controller.js` is a single dependency-free JavaScript file implementing the
battle.training controller interface:

- `draft()` selects the 2 MBT + 2 scout squad.
- `hello()` stores the rules and map, builds the passability grid, and
  precomputes BFS flow fields for the objectives and spawn.
- `tick()` updates contact memory, selects targets, checks ammunition and
  friendly-fire constraints, dodges artillery, and issues movement and fire
  orders.

All positions use the arena's fixed-point tile coordinates. The controller
uses no network, clock, filesystem, environment variables, or external
packages while playing.

This example complements
[`contributors/battle-training-bot/`](../battle-training-bot/), which
demonstrates driving the arena through its MCP server. This folder instead
provides a complete ranked controller that can be studied and simulated
directly.

## Troubleshooting

- **`Cannot find module ... local-test.mjs`** → Download both
  `arena-sim.mjs` and `local-test.mjs` into this folder before running the
  simulator.
- **The controller performs worse on city maps** → City streets remain the
  hardest family for this design. Run the city-focused simulator check and
  inspect replays before changing the flow-field or halt-to-shoot logic.
- **HTTP 403 / "error code: 1010" when calling the arena API yourself** →
  Send a normal `User-Agent` header; Python's default urllib user-agent is
  blocked at the arena edge.
- **Upload rejected by the arena smoke test** → Test locally with
  `--rules s3` first and confirm that hulls are not repeatedly driving into
  terrain class 8 buildings.

## License

See the repository root `LICENSE`.
