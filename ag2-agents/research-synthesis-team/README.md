# AG2 Research Synthesis Team

![ag2](https://img.shields.io/badge/ag2-00ADD8) ![uagents](https://img.shields.io/badge/uagents-4A90E2) ![a2a](https://img.shields.io/badge/a2a-000000) ![innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)

A multi-agent research pipeline using [AG2](https://github.com/ag2ai/ag2) (formerly AutoGen)
integrated with the Fetch.ai uAgents ecosystem via the A2A protocol.

## Architecture

Four specialists collaborate under GroupChat with LLM-driven speaker selection, wrapped as
an A2A executor and exposed as a discoverable agent on Agentverse.

```
User / ASI:One / other uAgent
         ↓
SingleA2AAdapter (port 8008) → Agentverse
         ↓
AG2ResearchExecutor (A2A AgentExecutor)
         ↓
GroupChat (AG2)
├── web_researcher   — DuckDuckGo or MCP tools, gathers sources
├── financial_analyst — market data, metrics, trends
├── tech_analyst     — technical feasibility, risks
└── synthesizer      — final structured report
```

## Prerequisites

- **Python 3.10–3.13** (uagents depends on Pydantic v1, which is incompatible with Python 3.14+)
- Use a separate virtual environment for this example. Its GroupChat workflow
  uses the `autogen` module from AG2 0.x, A2A 0.3.x and the MCP 1.x client.

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env  # add OPENAI_API_KEY
python research_main.py
```

## Search configuration

Choose one search source in `.env` and restart the example. The LLM still
uses `OPENAI_API_KEY` in all three modes.

| Search source | Configuration |
| --- | --- |
| DuckDuckGo (default) | Leave `MCP_SERVER_URL` empty. No search account or token is needed. |
| Public SSE | Set `MCP_SERVER_URL` to the SSE endpoint. Omit `MCP_TRANSPORT` or set it to `sse`. |
| Authenticated Streamable HTTP | Set all three variables below. |

```dotenv
MCP_SERVER_URL=https://mcp.example.org/mcp
MCP_TRANSPORT=streamable-http
MCP_AUTH_TOKEN=your-provider-token
```

Use the final HTTPS endpoint of a trusted server that offers search tools.
Keep credentials and URL fragments out of `MCP_SERVER_URL`.
Plain HTTP is allowed only for local tests on `localhost`, `127.0.0.1` or `::1`.
Replace the placeholder with the raw token, without the `Bearer` prefix.
Keep it in your local environment or untracked `.env` file. Hosted providers
may require an account and charge for tool calls.

Only Streamable HTTP sends the token, as an `Authorization: Bearer` header.
An empty or missing token in this mode stops the request before tool discovery.
If the server redirects, configure its final URL directly.

To run the example's tests locally, install `pytest` and `pytest-asyncio`
alongside the requirements and run `python -m pytest -q` in this directory.
The transport tests use synthetic credentials and require no hosted account.

## AG2 Features Demonstrated

- **`GroupChat` with `speaker_selection_method="auto"`** — LLM-driven dynamic speaker selection
- **`DuckDuckGoSearchTool`** — built-in web search, no API key required
- **Native MCP client** — optional override via `MCP_SERVER_URL` for richer tool access
- **`A2A AgentExecutor`** — same integration pattern used by other examples in this repo
