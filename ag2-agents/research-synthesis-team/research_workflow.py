"""GroupChat orchestration with DuckDuckGo search (default) or MCP tools."""

import os
from contextlib import asynccontextmanager

from autogen import GroupChat, GroupChatManager, LLMConfig, UserProxyAgent
from autogen.tools.experimental import DuckDuckGoSearchTool

from research_agents import build_agents


@asynccontextmanager
async def _mcp_streams(url: str):
    transport = os.getenv("MCP_TRANSPORT", "").strip().lower() or "sse"
    if transport == "sse":
        from mcp.client.sse import sse_client

        async with sse_client(url, timeout=60) as streams:
            yield streams
        return

    if transport != "streamable-http":
        raise ValueError("MCP_TRANSPORT must be sse or streamable-http.")

    import httpx
    from mcp.client.streamable_http import streamable_http_client

    token = os.getenv("MCP_AUTH_TOKEN", "").strip()
    if not token:
        raise ValueError("MCP_AUTH_TOKEN is required for Streamable HTTP.")
    if not token.isascii() or not token.isprintable() or " " in token:
        raise ValueError("MCP_AUTH_TOKEN must be a raw token without whitespace.")

    try:
        endpoint = httpx.URL(url)
    except httpx.InvalidURL:
        raise ValueError("Invalid MCP_SERVER_URL.") from None
    if endpoint.userinfo or endpoint.fragment:
        raise ValueError("MCP_SERVER_URL must not contain credentials or a fragment.")
    local = endpoint.host in {"localhost", "127.0.0.1", "::1"}
    if not endpoint.host or not (
        endpoint.scheme == "https" or (local and endpoint.scheme == "http")
    ):
        raise ValueError("MCP_SERVER_URL must use HTTPS except on loopback.")

    # The SDK can follow same-origin redirects itself. Keep the token scoped
    # to this exact endpoint, including during session teardown.
    async with (
        httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
            follow_redirects=False,
            max_redirects=0,
        ) as client,
        streamable_http_client(url, http_client=client) as (read, write, _),
    ):
        yield read, write


async def run_research(
    topic: str, llm_config: LLMConfig, mcp_url: str | None = None
) -> str:
    agents = build_agents(llm_config)
    executor = UserProxyAgent(
        name="executor",
        human_input_mode="NEVER",
        code_execution_config=False,  # tools use register_for_execution, not code exec
        is_termination_msg=lambda m: "TERMINATE" in (m.get("content") or ""),
        default_auto_reply="",
    )

    if mcp_url:
        from autogen.mcp import create_toolkit
        from mcp import ClientSession

        async with (
            _mcp_streams(mcp_url) as (read, write),
            ClientSession(read, write) as session,
        ):
            server = await session.initialize()
            toolkit = await create_toolkit(
                session=session,
                use_mcp_resources=server.capabilities.resources is not None,
            )
            toolkit.register_for_llm(agents[0])
            toolkit.register_for_execution(executor)
            result = await _run_groupchat(agents, executor, llm_config, topic)
    else:
        # Default: DuckDuckGo search — no API key required
        search = DuckDuckGoSearchTool()
        search.register_for_llm(agents[0])  # web_researcher can request searches
        search.register_for_execution(executor)  # executor runs them
        result = await _run_groupchat(agents, executor, llm_config, topic)

    return result


async def _run_groupchat(agents, executor, llm_config, topic):
    gc = GroupChat(
        agents=[executor] + agents,
        messages=[],
        max_round=16,
        speaker_selection_method="auto",
    )
    manager = GroupChatManager(groupchat=gc, llm_config=llm_config)
    await executor.a_initiate_chat(
        manager,
        message=f"Research and synthesise a comprehensive report on: {topic}",
    )
    reports = [
        m["content"]
        for m in gc.messages
        if m.get("name") == "synthesizer" and m.get("content")
    ]
    return reports[-1] if reports else "Research did not complete."
