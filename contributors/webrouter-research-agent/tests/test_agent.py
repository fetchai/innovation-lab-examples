"""Offline unit tests for agent.py — no network, no API keys.

Run:  python -m pytest tests/ -q
"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
from web_router import WebRouterError


class FakeRouter:
    """Stands in for AsyncWebRouter with canned search and extract results."""

    def __init__(self, results=None, pages=None, extract_error=None):
        self.results = results if results is not None else []
        self.pages = pages or {}
        self.extract_error = extract_error
        self.extracted = None

    async def search(self, query, max_results=None, timeout=None):
        self.timeouts = [timeout]
        return SimpleNamespace(results=self.results[:max_results])

    async def extract(self, urls, format=None, timeout=None):
        self.extracted = urls
        self.timeouts.append(timeout)
        if self.extract_error:
            raise self.extract_error
        docs = [
            SimpleNamespace(url=u, content=self.pages[u])
            for u in urls
            if u in self.pages
        ]
        return SimpleNamespace(documents=docs)


def result(n):
    return SimpleNamespace(
        title=f"Result {n}", url=f"https://example.com/{n}", description=f"snippet {n}"
    )


def run(coro):
    return asyncio.run(coro)


def test_build_router_ignores_process_credentials(monkeypatch):
    captured = {}

    class Recorder:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(agent, "AsyncWebRouter", Recorder)
    agent.build_router()
    assert captured == {"use_environment": False}


def test_empty_question_returns_help():
    reply = run(agent.research("   ", router=FakeRouter()))
    assert "Ask me a question" in reply


def test_no_results():
    reply = run(agent.research("nothing here", router=FakeRouter(results=[])))
    assert "couldn't find any web results" in reply


def test_keyless_answer_reads_top_pages_and_lists_sources(monkeypatch):
    monkeypatch.setattr(agent, "ASI1_API_KEY", "")
    router = FakeRouter(
        results=[result(n) for n in range(1, 7)],
        pages={"https://example.com/1": "# Page one\n\nFull text of page one."},
    )
    reply = run(agent.research("what is it?", router=router))

    assert router.extracted == ["https://example.com/1", "https://example.com/2"]
    assert router.timeouts == [agent.TIMEOUT_SECONDS, agent.TIMEOUT_SECONDS]
    assert "[1] snippet 1" in reply
    assert "[2] snippet 2" in reply
    assert "Sources:" in reply
    assert "https://example.com/5" in reply
    assert "https://example.com/6" not in reply


def test_keyless_answer_uses_page_text_when_snippet_is_empty(monkeypatch):
    monkeypatch.setattr(agent, "ASI1_API_KEY", "")
    bare = SimpleNamespace(title="Bare", url="https://example.com/bare", description="")
    router = FakeRouter(
        results=[bare],
        pages={
            "https://example.com/bare": "# Title\n\nSee [the docs](https://d.example)."
        },
    )
    reply = run(agent.research("q", router=router))
    assert "[1] Title See the docs." in reply


def test_page_content_reaches_the_summary(monkeypatch):
    monkeypatch.setattr(agent, "ASI1_API_KEY", "test-key")
    seen = {}

    def fake_summary(question, sources):
        seen["content"] = sources[0]["content"]
        return "ok"

    monkeypatch.setattr(agent, "summarize_with_asi1", fake_summary)
    router = FakeRouter(
        results=[result(1)], pages={"https://example.com/1": "x" * 5000}
    )
    run(agent.research("q", router=router))
    assert seen["content"] == "x" * agent.EXCERPT_CHARS


def test_extract_failure_falls_back_to_snippets(monkeypatch):
    monkeypatch.setattr(agent, "ASI1_API_KEY", "")
    router = FakeRouter(results=[result(1)], extract_error=WebRouterError("boom"))
    reply = run(agent.research("q", router=router))
    assert "[1] snippet 1" in reply


def test_search_failure_is_reported():
    class Failing(FakeRouter):
        async def search(self, query, max_results=None, timeout=None):
            raise WebRouterError("all providers failed")

    reply = run(agent.research("q", router=Failing()))
    assert "web search failed" in reply


def test_asi1_summary_used_when_key_set(monkeypatch):
    monkeypatch.setattr(agent, "ASI1_API_KEY", "test-key")
    seen = {}

    def fake_summary(question, sources):
        seen["question"] = question
        seen["urls"] = [s["url"] for s in sources]
        return "It is a thing [1]."

    monkeypatch.setattr(agent, "summarize_with_asi1", fake_summary)
    reply = run(agent.research("what is it?", router=FakeRouter(results=[result(1)])))

    assert reply.startswith("It is a thing [1].")
    assert seen == {"question": "what is it?", "urls": ["https://example.com/1"]}


def test_asi1_failure_keeps_keyless_answer(monkeypatch):
    monkeypatch.setattr(agent, "ASI1_API_KEY", "test-key")

    def broken(question, sources):
        raise agent.requests.ConnectionError("down")

    monkeypatch.setattr(agent, "summarize_with_asi1", broken)
    reply = run(agent.research("q", router=FakeRouter(results=[result(1)])))
    assert "[1] snippet 1" in reply
