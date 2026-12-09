"""Send one chat message to the demo agent in the same process and print its reply."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Bureau, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from agent import agent as demo_agent

text = " ".join(sys.argv[1:]) or "check https://example.com/paid"
client = Agent(name="vet402-check-local-client")
client_proto = Protocol(spec=chat_protocol_spec)


@client.on_event("startup")
async def send_message(ctx: Context):
    await ctx.send(
        demo_agent.address,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=text)],
        ),
    )


@client_proto.on_message(ChatMessage)
async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
    print("\n".join(c.text for c in msg.content if isinstance(c, TextContent)))
    sys.stdout.flush()
    os._exit(0)


@client_proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"ACK from {sender}")


client.include(client_proto)

if __name__ == "__main__":
    bureau = Bureau([demo_agent, client])
    bureau.run()
