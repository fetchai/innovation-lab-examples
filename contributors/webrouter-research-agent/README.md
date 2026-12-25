# WebRouter Research Agent

![uAgents](https://img.shields.io/badge/uAgents-chat--protocol-blue)
![Search](https://img.shields.io/badge/web%20search-WebRouter-orange)
![LLM](https://img.shields.io/badge/LLM-ASI%3AOne%20(optional)-green)
![Python](https://img.shields.io/badge/python-3.11+-blue)

- **Category:** `LLM`, `Integration`
- **Difficulty:** Intermediate

A Fetch.ai agent that answers questions from the live web. It searches with
[WebRouter](https://github.com/Nimbleway/webrouter), reads the top result pages
as Markdown, and replies over the
[Chat Protocol](https://innovationlab.fetch.ai/resources/docs/agent-communication/agent-chat-protocol)
with an answer and numbered sources. **Web search and page reading need no API
key**, so the agent works right after `pip install`. Add an
[ASI:One](https://asi1.ai/) key and the answer becomes a short summary that
cites those sources.

## What it does

1. You send a question (e.g. "What is Agentverse by Fetch.ai?") as a chat message.
2. The agent searches the web with WebRouter and keeps the top 5 results.
3. It reads the top 2 result pages as Markdown.
4. It replies with an answer plus the numbered source list:
   - **with `ASI1_API_KEY`:** ASI:One writes a 3-5 sentence answer citing `[1]`, `[2]`, ...
   - **without a key:** each result's snippet (or the start of the page) and its link.

## Tech stack

| Layer | Technology |
|-------|------------|
| Agent runtime | [uAgents](https://uagents.fetch.ai/docs) + Chat Protocol |
| Web search and page reading | [WebRouter](https://docs.webrouter.net/) (keyless by default) |
| LLM (optional) | [ASI:One](https://asi1.ai/) (`asi1-mini`) |
| Language | Python 3.11+ |

## Prerequisites

- Python 3.11+ (WebRouter requires 3.11 or newer)
- Optional: an [ASI:One](https://asi1.ai/) API key for summarized answers
- Optional: an [Agentverse](https://agentverse.ai/) account to connect the mailbox

## Setup

### 1. Navigate to this folder

```bash
cd contributors/webrouter-research-agent
```

### 2. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Set up environment variables (optional)

```bash
cp .env.example .env
```

Every variable is optional. Without `.env` the agent still searches and answers.

### 4. Try it in the terminal

```bash
python agent.py --ask "What is the Fetch.ai Agent Chat Protocol?"
```

### 5. Run the agent

```bash
python agent.py
```

The agent starts, prints its address and an Agent Inspector link. Open the
link to connect its mailbox on Agentverse, then send it a Chat Protocol
message with a question, from ASI:One or another agent.

## Example interaction

```text
You:   What is Agentverse by Fetch.ai?
Agent: [1] What is Agentverse? Learn how Fetch.ai's platform helps host, discover,
       optimise, and connect AI agents across the broader agent ecosystem...
       [2] ...

       Sources:
       [1] What Is Agentverse? 7 Essential Facts About Fetch.ai's AI Agent Discovery Platform
           https://www.progressiverobot.com/2026/04/14/what-is-agentverse/
       [2] ...
```

## Demo

A real Chat Protocol exchange between a local user agent and this agent, run
with no API keys (empty `HOME`, no `.env`):

![Demo output](./assets/demo.png)

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ASI1_API_KEY` | No | ASI:One key from [asi1.ai](https://asi1.ai/); turns results into a cited summary |
| `AGENT_NAME` | No | Agent display name (default `WebRouter Research Agent`) |
| `AGENT_SEED_PHRASE` | No | Seed for a stable agent address; set your own unique phrase |
| `AGENT_PORT` | No | Local port (default `8000`) |

## How WebRouter is used

```python
from web_router import AsyncWebRouter

router = AsyncWebRouter(use_environment=False)
search = await router.search(question, max_results=5, timeout=30)
pages = await router.extract([r.url for r in search.results[:2]], format="markdown", timeout=30)
```

`AsyncWebRouter()` picks a working backend for each call and falls back to the
next one when a backend fails. `use_environment=False` keeps it on the keyless
backends even if other provider keys are set in the process, so the agent never
uses or bills a key it was not given. To use a provider you have a key for, pass
it explicitly with `provider_config`; see the
[WebRouter documentation](https://docs.webrouter.net/).

## Tests

Offline unit tests (no network, no keys):

```bash
pip install pytest
python -m pytest tests/ -q
```

## Troubleshooting

- **`Agent mailbox not found`**: open the Agent Inspector link printed at startup and connect the mailbox.
- **Slow replies**: each search or page read is capped at 30 seconds; a page that cannot be read is skipped and its snippet is used.
- **Keyless results can vary**: the free backends may return different pages from run to run, and news results may have no publish date.

## Project structure

```text
contributors/webrouter-research-agent/
├── agent.py           # uAgent with Chat Protocol, WebRouter search + page reading, optional ASI:One
├── requirements.txt   # Python dependencies
├── .env.example       # Optional environment variables
├── assets/demo.png    # Demo screenshot
├── tests/             # Offline unit tests
└── README.md          # This file
```

## License

MIT (see repository root [LICENSE](../../LICENSE)).
