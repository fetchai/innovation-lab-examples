"""Exercise AG2 tool registration and MCP over loopback without calling an LLM."""

import asyncio
import socket
import traceback
from contextlib import asynccontextmanager

import anyio
import pytest
import uvicorn
from autogen import LLMConfig
from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route

import research_workflow as workflow

pytestmark = pytest.mark.asyncio
TOKEN = "synthetic-mcp-token"


def model_config(base_url="https://model.invalid/v1"):
    return LLMConfig(
        {"model": "gpt-4o-mini", "api_key": "synthetic-llm-key", "base_url": base_url},
        cache_seed=None,
    )


@asynccontextmanager
async def local_mcp(transport, requests, status=200, model=None):
    mcp = FastMCP("search-test")

    @mcp.tool()
    async def search(query: str) -> str:
        """Search the test index."""
        return f"Found {query}"

    app = mcp.sse_app() if transport == "sse" else mcp.streamable_http_app()
    if model:
        app.routes.append(Route("/v1/chat/completions", model, methods=["POST"]))

    async def record(scope, receive, send):
        if scope["type"] == "http" and scope["path"] != "/v1/chat/completions":
            auth = dict(scope["headers"]).get(b"authorization")
            requests.append((scope["method"], scope["path"], auth))
            if status in (307, 308):
                return await RedirectResponse("/other", status)(scope, receive, send)
            if status != 200:
                return await Response(TOKEN, status)(scope, receive, send)
        await app(scope, receive, send)

    server = uvicorn.Server(uvicorn.Config(record, log_config=None, ws="none"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            with anyio.fail_after(30):
                while not server.started:
                    if task.done():
                        await task
                        pytest.fail("MCP server stopped during startup")
                    await asyncio.sleep(0.01)
                path = "sse" if transport == "sse" else "mcp"
                yield f"http://127.0.0.1:{port}/{path}"
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=10)


def scripted_model(calls):
    """Script only the model API so GroupChat selects speakers and runs the tool."""
    search = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "search", "arguments": '{"query":"stars"}'},
    }
    replies = iter(
        [
            {"content": "web_researcher"},
            {"content": None, "tool_calls": [search]},
            {"content": "synthesizer"},
            {"content": "Report"},
            {"content": "web_researcher"},
            {"content": "TERMINATE"},
        ]
    )

    async def reply(request):
        assert TOKEN.encode() not in await request.body()
        assert request.headers["authorization"] == "Bearer synthetic-llm-key"
        calls.append(await request.json())
        message = next(replies)
        return JSONResponse(
            {
                "id": "test",
                "model": "gpt-4o-mini",
                "created": 1,
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", **message},
                        "finish_reason": "tool_calls"
                        if "tool_calls" in message
                        else "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 1,
                    "completion_tokens": 1,
                    "total_tokens": 2,
                },
            },
        )

    return reply


@pytest.mark.parametrize("transport", [None, "sse", "streamable-http"])
async def test_mcp_search(monkeypatch, capsys, caplog, transport):
    if transport is None:
        monkeypatch.delenv("MCP_TRANSPORT", raising=False)
        monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    else:
        monkeypatch.setenv("MCP_TRANSPORT", transport)
        monkeypatch.setenv("MCP_AUTH_TOKEN", f"  {TOKEN}  ")

    requests = []
    model_requests = []
    async with local_mcp(
        transport or "sse", requests, model=scripted_model(model_requests)
    ) as url:
        config = model_config(url.rsplit("/", 1)[0] + "/v1")
        assert await workflow.run_research("stars", config, url) == "Report"

    assert any(
        tool["function"]["name"] == "search"
        for call in model_requests
        for tool in call.get("tools", [])
    )
    assert any(
        m["role"] == "tool" and "Found stars" in m["content"]
        for call in model_requests
        for m in call["messages"]
    )
    assert requests
    if transport != "streamable-http":
        assert all(auth is None for _, _, auth in requests)
    else:
        assert all(
            path == "/mcp" and auth == f"Bearer {TOKEN}".encode()
            for _, path, auth in requests
        )
        assert any(method == "DELETE" for method, _, _ in requests)
    assert TOKEN not in str(capsys.readouterr()) + caplog.text


@pytest.mark.parametrize("status", [307, 308, 401, 403])
async def test_http_failure_does_not_forward_or_print_token(
    monkeypatch, capsys, caplog, status
):
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("MCP_AUTH_TOKEN", TOKEN)
    requests = []
    async with local_mcp("streamable-http", requests, status) as url:
        with pytest.raises(Exception) as error:
            await workflow.run_research("stars", model_config(), url)

    assert [path for _, path, _ in requests] == ["/mcp"]
    # Include the nested SDK exceptions, not just the task group's summary.
    details = "".join(traceback.format_exception(error.value))
    assert "HTTPStatusError" in details
    assert TOKEN not in details + str(capsys.readouterr()) + caplog.text


async def test_cleanup_after_failed_chat(monkeypatch):
    async def fail(*args):
        raise RuntimeError("Simulated model failure")

    monkeypatch.setattr(workflow, "_run_groupchat", fail)
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("MCP_AUTH_TOKEN", TOKEN)
    requests = []
    async with local_mcp("streamable-http", requests) as url:
        with pytest.raises(Exception) as error:
            await workflow.run_research("stars", model_config(), url)
    assert "Simulated model failure" in "".join(traceback.format_exception(error.value))
    assert [method for method, _, _ in requests].count("DELETE") == 1


@pytest.mark.parametrize(
    "token", [None, "", "   ", "bad\nheader", "Bearer token", "non-ascii-ü"]
)
async def test_http_requires_valid_token(monkeypatch, token):
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    if token is None:
        monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    else:
        monkeypatch.setenv("MCP_AUTH_TOKEN", token)

    with pytest.raises(ValueError, match="MCP_AUTH_TOKEN"):
        await workflow.run_research(
            "stars", model_config(), "https://example.invalid/mcp"
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid/mcp",
        "http://localhost.example.invalid/mcp",
        "https://user:password@example.invalid/mcp",
        "https://example.invalid/mcp#fragment",
        "https://example.invalid:bad-port/mcp",
        "/relative",
    ],
)
async def test_invalid_http_endpoint(monkeypatch, url):
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("MCP_AUTH_TOKEN", TOKEN)
    with pytest.raises(ValueError, match="MCP_SERVER_URL") as error:
        async with workflow._mcp_streams(url):
            pytest.fail("Expected endpoint rejection")
    assert url not in str(error.value)


async def test_unknown_transport(monkeypatch):
    monkeypatch.setenv("MCP_TRANSPORT", "unknown")
    with pytest.raises(ValueError, match="MCP_TRANSPORT"):
        await workflow.run_research(
            "stars", model_config(), "https://example.invalid/mcp"
        )


async def test_duckduckgo_default(monkeypatch):
    async def check_search(agents, executor, llm_config, topic):
        assert "duckduckgo_search" in executor.function_map
        return "Report"

    monkeypatch.setenv("MCP_AUTH_TOKEN", TOKEN)
    monkeypatch.setattr(workflow, "_run_groupchat", check_search)
    assert await workflow.run_research("stars", model_config()) == "Report"
