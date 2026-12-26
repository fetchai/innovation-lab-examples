# floo-mcp-agent

A uAgent that connects to Floo's remote MCP server, so you can deploy and
manage production web apps from chat on ASI:One or Agentverse.

- **Category:** `MCP`, `Integration`, `Tooling`
- **Difficulty:** Intermediate

## Overview

Floo lets you build and run production web apps with your agent: hosting,
Postgres, auth, scheduled jobs and storage, managed through MCP. Its MCP
server is hosted, so there is nothing to install locally: this agent talks
to it over Streamable HTTP with the standard `mcp` Python SDK and a Bearer
Floo API key.

- **Tech stack:** `Python`, `uAgents`, `MCP`, `httpx`
- **Status:** `demo` (the MCP connection follows the live server contract
  at https://getfloo.com/docs/guides/mcp; the tool calls need a live
  `FLOO_KEY` to verify end to end)

## Features

- Connects to the hosted Floo MCP server (`https://api.getfloo.com/mcp`,
  40 tools) with the standard `mcp` Python SDK: no hand-rolled wrapper,
  no unofficial API. OAuth sign-in is also supported by the server for
  interactive clients; this headless agent uses the Bearer key.
- Discovers tools with `list_tools` at call time instead of hard-coding
  tool names, so it keeps working as Floo's tools evolve.
- Speaks the Agent Chat Protocol, so it is discoverable and usable from
  ASI:One and Agentverse like the other MCP agents in `mcp-agents/`.
- Two chat commands cover the whole surface: `tools` lists what Floo
  offers, and `call <tool> {json}` runs any one tool, from listing apps
  to deploying one or reading its logs.

## Prerequisites

- Python 3.10+
- pip
- A Floo API key (`FLOO_KEY`). Get one at https://getfloo.com. Floo
  offers a 7-day free trial.

## Installation

```bash
git clone <your-fork-url>
cd contributors/floo-mcp-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment Variables

Create a `.env` file using `.env.example`.

```bash
cp .env.example .env
```

### Variables

- `FLOO_KEY` (required): Your Floo API key, sent as
  `Authorization: Bearer <key>` to the Floo MCP server. Never commit a
  real key.
- `FLOO_MCP_URL` (optional): Override the MCP server URL. Defaults to
  `https://api.getfloo.com/mcp`.
- `AGENT_SEED` (optional): Fixed seed phrase for a stable agent address.

## Run the Agent

Quick connectivity check first (lists Floo's tools, then exits):

```bash
python agent.py --list-tools
```

Then start the agent:

```bash
python agent.py
```

## Expected Output

- The agent starts and logs its Agentverse address.
- Send it `tools` in chat and it replies with the tools the Floo MCP
  server offers.
- Send it `call <tool> {"arg": "value"}` (for example a list-apps style
  tool with `{}`) and it replies with that tool's result.
- Send it `help` and it replies with the command list.

Example session:

```text
tools
call list_apps {}
```

The exact tool names come from the server at runtime; run `tools` first
to see the current list.

## Demo

No demo image yet: run the agent, open it from ASI:One, and send `tools`
to see the live Floo tool list.

## Agent Profile

Not published yet. After publishing on Agentverse, add the profile link
here.

## Architecture

`agent.py` is a single file with three parts:

1. A small MCP client (`_with_session`, `list_floo_tools`,
   `call_floo_tool`) that opens a Streamable HTTP session to Floo's MCP
   server with the Bearer key, initializes it, and calls one tool.
2. A deterministic command parser (`parse_command`, `handle_text`): no
   LLM is involved, so a chat message maps to exactly one MCP call.
3. The Agent Chat Protocol handlers and the uAgent setup, modeled on
   the other MCP agent examples in this repository.

## Troubleshooting

- `FLOO_KEY is not set` -> Copy `.env.example` to `.env` and fill in
  your key.
- `tools` returns an auth error -> Check the key is a current Floo API
  key; keys are managed at https://getfloo.com.
- Dependency conflict -> Recreate the virtual environment and reinstall
  `requirements.txt`.

## License

Same license as the repository default.
