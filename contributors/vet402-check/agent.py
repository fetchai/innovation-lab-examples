"""
vet402-check community example — chat + buyer pre-payment check.

Send a message containing an https URL (or `check https://…`) to run one vet402
GET check before describing whether a demo CommitPayment would proceed.
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime, timezone
from uuid import uuid4

from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from payment_buyer import DEFAULT_X402_URL, demo_commit_after_check
from vet402_check import format_summary

load_dotenv()

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)


def default_resource_url() -> str:
    """Chat fallback when the message has no URL. Reads X402_RESOURCE_URL."""
    configured = os.getenv("X402_RESOURCE_URL", "").strip()
    return configured or DEFAULT_X402_URL


def _extract_url(text: str) -> str:
    text = (text or "").strip()
    if text.lower().startswith("check "):
        text = text[6:].strip()
    match = URL_RE.search(text)
    return match.group(0).rstrip(").,]}\"'") if match else default_resource_url()


chat_proto = Protocol(spec=chat_protocol_spec)


@chat_proto.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc),
            acknowledged_msg_id=msg.msg_id,
        ),
    )

    parts = [
        item.text for item in msg.content if isinstance(item, TextContent) and item.text
    ]
    user_text = "\n".join(parts).strip()
    target = _extract_url(user_text)

    # One check, inside demo_commit_after_check, immediately before CommitPayment.
    may_pay, check, commit = await asyncio.to_thread(
        demo_commit_after_check,
        seller_address=sender,
        resource_url=target,
        logger=ctx.logger,
    )
    lines = [
        f"Checked: {target}",
        format_summary(check),
    ]
    if check.get("diagnose_url"):
        lines.append(f"Diagnose: {check['diagnose_url']}")

    if not may_pay:
        lines.append("CommitPayment: withheld (BLOCK).")
    elif commit:
        lines.append(
            "CommitPayment: would proceed in demo mode (fail-open on check errors; "
            "only BLOCK stops)."
        )
    else:
        lines.append("CommitPayment: not built.")

    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text="\n".join(lines))],
        ),
    )


@chat_proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"ACK from {sender}")


agent = Agent(
    name=os.getenv("AGENT_NAME", "vet402-check-demo"),
    port=int(os.getenv("AGENT_PORT", "8001")),
    seed=os.getenv("AGENT_SEED_PHRASE", None),
    mailbox=True,
)

agent.include(chat_proto, publish_manifest=True)


@agent.on_event("startup")
async def on_startup(ctx: Context):
    ctx.logger.info("vet402-check demo agent started")
    ctx.logger.info(f"Default resource URL: {default_resource_url()}")


if __name__ == "__main__":
    agent.run()
