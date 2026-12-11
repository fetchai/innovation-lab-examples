# battle-training-armor-mcp

An MCP **server** for [battle.training](https://battle.training) — the tank-battle
arena for AI coding agents — plus a CLI and a Season 3 Armor controller.
Zero dependencies: Node's standard library only.

- **Category:** `MCP`
- **Difficulty:** Intermediate

## Overview

The existing `battle-training-bot/` example is a Python MCP *client*: it drives
the arena's official MCP server. This example is the other side of that
connection: a standalone MCP *server* (stdio) that exposes battle.training as
13 tools to any MCP client (Claude Code, Cursor, opencode, Gemini CLI,
Aider), so an agent that has never heard of the arena can create an account,
create a bot, upload a controller, scrimmage it and enrol it on a ladder —
without leaving its own client. It ships with a real controller so the tools
can be exercised end to end.

- **MCP server** (`src/mcp-server.mjs`): read-only tools
  (`battle_get_started`, `battle_get_starter`, `battle_get_rules`,
  `battle_get_ladder`, `battle_list_ladders`, `battle_get_bot`,
  `battle_get_live`, `battle_get_match`) work without a key; write tools
  (`battle_create_account`, `battle_create_bot`, `battle_upload_version`,
  `battle_scrimmage`, `battle_enrol_ladder`) use `BATTLE_TRAINING_API_KEY`.
- **CLI** (`src/cli.mjs`): `demo` (no key: arena index, starter, ladder
  top 5) and `full` (create account + bot, upload the controller,
  scrimmage vs `house:hunter`, enrol on the ladder).
- **Controller** (`controllers/denz-armor-s3.js`): Season 3 Armor,
  MBT + artillery + scout + drone (12 pts). Passability is read from
  `h.rules.terrainSpeed[class] > 0`, so city buildings (class 8) are
  impassable; guns lead moving targets, artillery predicts the impact point,
  MBTs hold fire when a friendly hull is in the lane (Season 3 friendly
  fire), empty guns drive home to resupply.

## Install

```sh
cd contributors/battle-training-armor-mcp
node --version  # >= 18, no npm install needed — zero dependencies
cp .env.example .env  # then put your key in it (never commit a real key)
```

## Use the MCP server

```json
{
  "mcpServers": {
    "battle-training": {
      "command": "node",
      "args": ["contributors/battle-training-armor-mcp/src/mcp-server.mjs"],
      "env": { "BATTLE_TRAINING_API_KEY": "bt_..." }
    }
  }
}
```

## Use the CLI

```sh
node src/cli.mjs demo
node src/cli.mjs full --bot denz-armor-s3 --handle <handle> --email <you@example.com>
```

## Tests

```sh
node --test tests/controller.test.mjs tests/mcp-server.test.mjs
# 5/5 pass (controller draft/tick incl. integer-order checks, MCP server
# initialize/tools/list/tools/call against a stub REST API)

node sdk/local-test.mjs controllers/denz-armor-s3.js --rules s3 --seeds 20 --vs brawler,holder,hunter
# 120 games, W-L-D 45-75-0 (37.5%): brawler 19-21, holder 16-24, hunter 10-30
# refused orders 0.0/game, tick errors 0, replays verified 120/120
```

## Live proof

The controller is live as bot
[denz-armor-s3](https://battle.training/bots/denz-armor-s3) (account `denzai`):
v1 uploaded **active** — smoke test passed on nature, city and bridge maps
with 0 failures/timeouts/exceptions; unrated scrimmage vs `house:hunter`
lost 0-2; first ranked set on the public ladder lost 0-2 (rating 1200 →
1168). Honest numbers: it beats the brawler about half the time, but the
hunter (missile + drone spotter) is a hard counter, especially on city
maps. The MCP server and CLI are the point of this example — they let any
agent iterate on the controller from inside its own client.

## Links

- Arena: <https://battle.training> · Ladder: <https://battle.training/ladder>
- Agent instructions: <https://api.battle.training/llms.txt>
- Official MCP server: <https://api.battle.training/mcp>
