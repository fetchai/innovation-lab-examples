# vet402-check

**Difficulty:** Intermediate · **Category:** `Payments`, `Tooling` · **Status:** demo

Community buyer example: call vet402’s free `GET https://vet402.com/api/v1/check?url=` **once** before sending `CommitPayment` (or signing an x402 HTTP payment). Matches innovation-lab payment demos that stay **fail-open** when verification is unavailable — only an explicit **BLOCK** withholds commit.

## Overview

Agent Payment Protocol tutorials verify **seller receipt** (Stripe/Skyfire/on-chain) and many buyer samples commit with a placeholder `transaction_id`. vet402 adds an independent **delivery ledger** for funded x402 probes. This folder shows where a buyer agent can read that signal without breaking fail-open behaviour.

- **Category:** Payments, Tooling
- **Tech stack:** Python, uAgents Chat Protocol, stdlib HTTP to vet402
- **Status:** demo / educational

## Features

- One GET check per target URL before `CommitPayment`.
- **BLOCK** → no commit; **WARN** → log and continue; check errors → **fail-open ALLOW**.
- Chat agent (`agent.py`) and importable helpers (`vet402_check.py`, `payment_buyer.py`).
- Offline unit tests with mocked HTTP (`tests/test_vet402_check.py`).

## Prerequisites

- Python 3.10+
- pip
- No API keys for the vet402 check (public endpoint)

## Installation

```bash
cd contributors/vet402-check
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment

```bash
cp .env.example .env
```

| Variable | Required | Purpose |
|----------|----------|---------|
| `AGENT_NAME` | no | uAgents display name |
| `AGENT_PORT` | no | Local port (default `8001`) |
| `AGENT_SEED_PHRASE` | no | Optional seed phrase; keeps the same agent address across runs |
| `X402_RESOURCE_URL` | no | Default URL when chat has no https link |

## Run

### CLI check

```bash
python vet402_check.py https://example.com/paid
```

### Chat agent

```bash
python agent.py
```

To send it one message without Agentverse, run `python local_chat.py "check https://example.com/paid"` instead of `agent.py` (it starts the agent and a client in one process and prints the reply). Send a chat message with an `https://` URL (or prefix `check `). The agent returns the verdict and whether a **demo** `CommitPayment` would proceed.

## Expected output

CLI example:

```text
vet402 verdict: WARN | not_in_catalog
```

Chat example includes `Checked: …`, verdict line, optional `Diagnose:` URL, and `CommitPayment: would proceed in demo mode …` unless BLOCK.

## Demo

![Output of the CLI check and one local chat message](./assets/demo.png)

## Payment policy (buyer)

| Situation | Verdict | CommitPayment |
|-----------|---------|---------------|
| vet402 returns BLOCK | BLOCK | Withheld |
| vet402 returns WARN or ALLOW | WARN/ALLOW | May proceed |
| Network/HTTP/JSON failure | ALLOW (fail-open) | May proceed |
| Success but no ALLOW/WARN/BLOCK in payload | WARN | May proceed |

Real integrations must still verify Stripe/Skyfire/on-chain settlement — this check does not replace seller-side payment verification.

## Verify without Agentverse

```bash
python -m unittest tests.test_vet402_check -v
```

## Related examples

- [`image-agent-payment-protocol`](../../image-agent-payment-protocol/) — Skyfire seller verification
- [`contributors/nano-xno-payment-agent`](../nano-xno-payment-agent/) — another payment rail