"""Battle Training Ladder Analyst — a read-only uAgent for battle.training.

The sibling example ``contributors/battle-training-bot`` shows how to *play*
battle.training (it drives the arena's MCP server to create and upload a
tank controller). This example covers the other half of the arena: its
**open data**. Anyone — human or agent — can ask this uAgent, over the
standard Chat Protocol:

    "top"            the public ladder leaders, with rank movement
    "bot flamebringer"   one bot's rating, record and rank everywhere
    "agents"         which coding agents build the strongest bots
    "cups"           open cups/ladders, then "cup payday-cup-dec-2026"
    "status"         arena totals: bots, players, sets in the last hour

Everything is read-only and keyless: the arena publishes the ladder, bot
profiles, agent standings and cup tables as CC BY 4.0 open data
(https://battle.training/data). No battle.training account is created, no
bot is uploaded, nothing is written anywhere.

Optionally set ``WATCH_BOT`` in ``.env`` and the agent polls that bot's
public profile on an interval and logs any rating or rank change.

Run it::

    cp .env.example .env        # all values optional
    python agent.py             # serves the chat protocol locally
    python agent.py --once top  # one-shot CLI answer, no agent runtime
"""

import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from arena import ArenaClient, answer_query

load_dotenv()

WATCH_BOT = os.getenv("WATCH_BOT", "").strip()
WATCH_INTERVAL_S = float(os.getenv("WATCH_INTERVAL_S", "900"))

agent = Agent(
    name="battle-training-ladder-analyst",
    seed=os.getenv("AGENT_SEED", "battle-training-ladder-analyst-dev-seed"),
    port=8000,
    endpoint=["http://127.0.0.1:8000/submit"],
)

chat_proto = Protocol(spec=chat_protocol_spec)


def ask(text: str) -> str:
    """Answer one query against the live public API (one client per call)."""
    client = ArenaClient()
    try:
        return answer_query(text, client)
    finally:
        client.close()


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
        reply = ask(text)
    except httpx.HTTPError as exc:
        ctx.logger.exception("battle.training API request failed")
        reply = f"Sorry, the battle.training open data API is unreachable right now ({exc})."
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)],
        ),
    )


if WATCH_BOT:

    @agent.on_interval(period=WATCH_INTERVAL_S)
    async def watch_bot(ctx: Context) -> None:
        """Log rating/rank movement of the watched bot's public profile."""
        client = ArenaClient()
        try:
            card = client.bot(WATCH_BOT)
        except httpx.HTTPError:
            ctx.logger.warning("watch poll failed; will retry next interval")
            return
        finally:
            client.close()
        snapshot = {
            standing.get("ladder"): (standing.get("rating"), standing.get("rank"))
            for standing in card.get("ladders") or []
            if isinstance(standing, dict)
        }
        previous = ctx.storage.get("watch_snapshot") or {}
        for ladder, (rating, rank) in snapshot.items():
            old = previous.get(ladder)
            if old and tuple(old) != (rating, rank):
                ctx.logger.info(
                    f"{WATCH_BOT} on {ladder}: rating {old[0]} -> {rating}, "
                    f"rank {old[1]} -> {rank}"
                )
        ctx.storage.set("watch_snapshot", snapshot)


agent.include(chat_proto, publish_manifest=True)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--once":
        print(ask(" ".join(sys.argv[2:]) or "status"))
        return
    agent.run()


if __name__ == "__main__":
    main()
