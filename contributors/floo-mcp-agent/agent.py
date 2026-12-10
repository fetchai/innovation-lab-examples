"""
Floo MCP Agent

A Fetch.ai uAgent that connects to Floo's remote MCP server so users can
build and run production web apps from chat: hosting, Postgres, auth,
scheduled jobs and storage, managed through MCP.

Floo - build and run production web apps with your agent: hosting,
Postgres, auth, scheduled jobs and storage, managed through MCP.
Docs: https://getfloo.com/docs/guides/mcp

The agent speaks the Agent Chat Protocol (so it works from ASI:One and
Agentverse) and forwards commands to Floo's MCP server
(https://api.getfloo.com/mcp, Streamable HTTP) using the standard ``mcp``
Python SDK, authenticated with a Bearer Floo API key (``FLOO_KEY``).
Tool names are discovered with ``list_tools`` at call time, so the agent
keeps working as Floo's 40 tools evolve; no tool name is hard-coded.

Chat commands:

    tools                          List the tools the Floo MCP server offers
    call <tool>                    Call a tool with no arguments
    call <tool> {"arg": "value"}   Call a tool with JSON arguments

Example session:

    tools
    call list_apps {}
"""

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

load_dotenv()

FLOO_KEY = os.getenv("FLOO_KEY", "")
FLOO_MCP_URL = os.getenv("FLOO_MCP_URL", "https://api.getfloo.com/mcp")
USER_AGENT = "floo-mcp-agent-example/1.0 (+https://getfloo.com)"

HELP_TEXT = (
    "I talk to Floo, where agents build and run production web apps "
    "(hosting, Postgres, auth, scheduled jobs and storage).\n\n"
    "Commands:\n"
    "- `tools` - list the tools the Floo MCP server offers\n"
    '- `call <tool> {"arg": "value"}` - call one tool, e.g. '
    "`call list_apps {}`\n\n"
    "Get a key at https://getfloo.com (Floo offers a 7-day free trial) "
    "and set it as FLOO_KEY for this agent's operator."
)


def _text_of(result) -> str:
    """Join the text parts of an MCP tool result into one string."""
    parts = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts) or "(empty result)"


async def _with_session(fn):
    """Run ``fn(session)`` against Floo's MCP server with the Bearer key."""
    if not FLOO_KEY:
        raise RuntimeError(
            "FLOO_KEY is not set. Ask the operator to set it in .env "
            "(see .env.example)."
        )
    headers = {"Authorization": f"Bearer {FLOO_KEY}", "User-Agent": USER_AGENT}
    async with httpx.AsyncClient(headers=headers, timeout=60) as client:
        async with streamable_http_client(FLOO_MCP_URL, http_client=client) as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await fn(session)


async def list_floo_tools() -> str:
    """List the tools exposed by the Floo MCP server."""

    async def _list(session: ClientSession) -> str:
        result = await session.list_tools()
        lines = [f"Floo MCP server offers {len(result.tools)} tools:"]
        for tool in result.tools:
            description = (tool.description or "").strip().splitlines()
            summary = description[0] if description else ""
            lines.append(f"- {tool.name}: {summary}" if summary else f"- {tool.name}")
        return "\n".join(lines)

    return await _with_session(_list)


async def call_floo_tool(name: str, args: dict) -> str:
    """Call one Floo MCP tool and return its text result."""

    async def _call(session: ClientSession) -> str:
        result = await session.call_tool(name, args)
        text = _text_of(result)
        if getattr(result, "isError", False):
            raise RuntimeError(f"{name} failed: {text}")
        return text

    return await _with_session(_call)


def parse_command(text: str) -> tuple[str, dict]:
    """Parse a chat message into (tool_name, args); ("", {}) means list/help."""
    text = text.strip()
    if not text or text.lower() in {"help", "tools", "list tools", "list_tools"}:
        return "", {}
    if text.lower().startswith("call "):
        rest = text[5:].strip()
        name, _, raw_args = rest.partition(" ")
        args = json.loads(raw_args) if raw_args.strip() else {}
        if not isinstance(args, dict):
            raise ValueError("Tool arguments must be a JSON object.")
        return name, args
    raise ValueError("Unknown command. Send `help` for the available commands.")


async def handle_text(text: str) -> str:
    """Map one chat message to a Floo MCP call and format the reply."""
    name, args = parse_command(text)
    if not name:
        if text.strip().lower() in {"tools", "list tools", "list_tools"}:
            return await list_floo_tools()
        return HELP_TEXT
    result = await call_floo_tool(name, args)
    return f"{name}:\n{result}"


# ─── Chat Protocol ──────────────────────────────────────────────

chat_proto = Protocol(spec=chat_protocol_spec)


@chat_proto.on_message(ChatMessage)
async def handle_chat_message(ctx: Context, sender: str, msg: ChatMessage) -> None:
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc),
            acknowledged_msg_id=msg.msg_id,
        ),
    )

    text = "\n".join(
        item.text for item in msg.content if isinstance(item, TextContent) and item.text
    ).strip()

    try:
        reply = await handle_text(text)
    except (RuntimeError, ValueError, json.JSONDecodeError) as exc:
        reply = f"Sorry, that did not work: {exc}"
    except Exception as exc:  # upstream MCP / network failure
        ctx.logger.exception("Floo MCP call failed")
        reply = f"Sorry, I could not reach the Floo MCP server right now ({exc})."

    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)],
        ),
    )


@chat_proto.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement) -> None:
    ctx.logger.info(
        f"Received acknowledgement from {sender} for message {msg.acknowledged_msg_id}"
    )


# ─── Agent setup ─────────────────────────────────────────────────

agent = Agent(name="floo_mcp_agent", seed=os.getenv("AGENT_SEED"), mailbox=True)

agent.include(chat_proto, publish_manifest=True)


@agent.on_event("startup")
async def on_startup(ctx: Context) -> None:
    ctx.logger.info(f"Floo MCP Agent started at address {agent.address}")
    ctx.logger.info(f"Floo MCP URL: {FLOO_MCP_URL}")
    ctx.logger.info(f"FLOO_KEY configured: {bool(FLOO_KEY)}")


if __name__ == "__main__":
    if "--list-tools" in sys.argv:
        # One-shot check for local testing, without starting the uAgent.
        print(asyncio.run(list_floo_tools()))
    else:
        agent.run()
