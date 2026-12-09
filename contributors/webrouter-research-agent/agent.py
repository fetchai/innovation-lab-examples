"""
WebRouter Research Agent

A Fetch.ai uAgent that answers questions from the live web. It searches with
WebRouter, reads the top result pages as Markdown, and replies with a short,
cited answer. Web search and page reading need no API key; ASI:One is optional
and only used to write the final summary.

Supports the Chat Protocol so it can be used directly from ASI:One or any
other Agentverse-connected agent.
"""

import argparse
import asyncio
import os
import re
from datetime import datetime, timezone
from uuid import uuid4

import requests
from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)
from web_router import AsyncWebRouter, WebRouterError

load_dotenv()

ASI1_API_KEY = os.getenv("ASI1_API_KEY", "")
ASI1_API_URL = "https://api.asi1.ai/v1/chat/completions"

MAX_RESULTS = 5  # search results to list as sources
PAGES_TO_READ = 2  # top results whose full page is read
EXCERPT_CHARS = 3000  # characters kept from each page for the summary
TIMEOUT_SECONDS = 30.0  # upper bound for each search or page-reading call


def build_router() -> AsyncWebRouter:
    """Create the WebRouter client.

    ``use_environment=False`` keeps WebRouter on its keyless backends even if
    other provider keys happen to be set in this process, so the agent never
    uses (or bills) a credential it was not explicitly given.
    """
    return AsyncWebRouter(use_environment=False)


async def gather_sources(router: AsyncWebRouter, question: str) -> list[dict[str, str]]:
    """Search the web and read the top pages.

    Returns one dict per source with ``title``, ``url``, ``snippet`` and
    ``content`` (page Markdown, empty when the page was not read).
    """
    search = await router.search(
        question, max_results=MAX_RESULTS, timeout=TIMEOUT_SECONDS
    )
    sources = [
        {
            "title": (result.title or result.url).strip(),
            "url": result.url,
            "snippet": (result.description or "").strip(),
            "content": "",
        }
        for result in search.results[:MAX_RESULTS]
        if result.url
    ]
    if not sources:
        return []

    urls = [source["url"] for source in sources[:PAGES_TO_READ]]
    try:
        pages = await router.extract(urls, format="markdown", timeout=TIMEOUT_SECONDS)
    except WebRouterError:
        # Reading pages is a bonus: the search snippets still give an answer.
        return sources

    content_by_url = {doc.url: doc.content or "" for doc in pages.documents}
    for source in sources:
        source["content"] = content_by_url.get(source["url"], "")[:EXCERPT_CHARS]
    return sources


def summarize_with_asi1(question: str, sources: list[dict[str, str]]) -> str:
    """Ask ASI:One for a short answer that cites the numbered sources."""
    context = "\n\n".join(
        f"[{i}] {s['title']} ({s['url']})\n{s['content'] or s['snippet']}"
        for i, s in enumerate(sources, start=1)
    )
    prompt = (
        f"Question: {question}\n\nSources:\n{context}\n\n"
        "Answer the question in 3-5 sentences using only these sources. "
        "Cite sources inline as [1], [2], ... and say so if they do not "
        "contain the answer."
    )
    response = requests.post(
        ASI1_API_URL,
        headers={
            "Authorization": f"Bearer {ASI1_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "asi1-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 400,
            "stream": False,
        },
        timeout=30,
    )
    response.raise_for_status()
    return str(response.json()["choices"][0]["message"]["content"])


def format_sources(sources: list[dict[str, str]]) -> str:
    """Render the numbered source list shown under every answer."""
    return "\n".join(
        f"[{i}] {s['title']}\n    {s['url']}" for i, s in enumerate(sources, start=1)
    )


def plain_text(markdown: str) -> str:
    """Flatten page Markdown to one line of readable text."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)  # links, images
    text = re.sub(r"(^|\s)#{1,6}\s+", r"\1", text)  # heading marks
    return " ".join(text.split())


def format_excerpts(sources: list[dict[str, str]]) -> str:
    """Fallback answer without an LLM: each result's snippet, or its page text."""
    lines = []
    for i, source in enumerate(sources, start=1):
        text = plain_text(source["snippet"]) or plain_text(source["content"])
        if text:
            lines.append(f"[{i}] {text[:300]}{'...' if len(text) > 300 else ''}")
    return "\n".join(lines) or "The sources below may answer your question."


async def research(question: str, router: AsyncWebRouter | None = None) -> str:
    """Answer one question from the live web and return the reply text."""
    question = question.strip()
    if not question:
        return (
            "Ask me a question, e.g. 'What is the Fetch.ai Chat Protocol?' and "
            "I'll search the web and answer with sources."
        )

    try:
        sources = await gather_sources(router or build_router(), question)
    except WebRouterError as exc:
        return f"Sorry, the web search failed right now ({exc})."
    if not sources:
        return f"I couldn't find any web results for '{question}'. Try rephrasing."

    answer = format_excerpts(sources)
    if ASI1_API_KEY:
        try:
            answer = await asyncio.to_thread(summarize_with_asi1, question, sources)
        except (requests.RequestException, KeyError, IndexError):
            # Keep the keyless excerpts when the LLM is unavailable.
            pass

    return f"{answer}\n\nSources:\n{format_sources(sources)}"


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

    question = "\n".join(
        item.text for item in msg.content if isinstance(item, TextContent) and item.text
    )
    reply = await research(question)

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


def build_agent() -> Agent:
    """Create the uAgent and attach the Chat Protocol."""
    agent = Agent(
        name=os.getenv("AGENT_NAME", "WebRouter Research Agent"),
        seed=os.getenv("AGENT_SEED_PHRASE", "webrouter-research-agent-seed"),
        port=int(os.getenv("AGENT_PORT", "8000")),
        mailbox=True,
    )
    agent.include(chat_proto, publish_manifest=True)

    @agent.on_event("startup")
    async def on_startup(ctx: Context) -> None:
        ctx.logger.info(f"WebRouter Research Agent started at address {agent.address}")
        ctx.logger.info(f"ASI1_API_KEY configured: {bool(ASI1_API_KEY)}")

    return agent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--ask",
        metavar="QUESTION",
        help="answer one question in the terminal instead of starting the agent",
    )
    args = parser.parse_args()
    if args.ask:
        print(asyncio.run(research(args.ask)))
    else:
        build_agent().run()


if __name__ == "__main__":
    main()
