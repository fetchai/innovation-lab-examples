"""Offline unit tests for agent.py — no network, no battle.training key.

Run:  python -m pytest tests/ -q
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent


def test_parser_defaults_to_demo():
    args = agent.build_parser().parse_args([])
    assert args.mode == "demo"
    assert args.controller == "controller.js"
    assert args.label == "v1"
    assert args.vs == "house:hunter"
    assert args.seed is None
    assert args.enrol is None
    assert args.theater == "armor"
    assert args.version is None


def test_parser_full_mode_flags():
    args = agent.build_parser().parse_args(
        [
            "--mode",
            "full",
            "--bot",
            "my-bot",
            "--label",
            "v2",
            "--vs",
            "house:brawler",
            "--seed",
            "12345",
            "--enrol",
            "payday-cup-dec-2026",
            "--theater",
            "sub",
            "--version",
            "v3",
        ]
    )
    assert args.mode == "full"
    assert args.bot == "my-bot"
    assert args.label == "v2"
    assert args.vs == "house:brawler"
    assert args.seed == 12345
    assert args.enrol == "payday-cup-dec-2026"
    assert args.theater == "sub"
    assert args.version == "v3"


def test_try_json_parses_and_falls_back():
    assert agent.try_json('{"a": 1}') == {"a": 1}
    assert agent.try_json("not json") == "not json"


def test_summarize_bot_with_rating():
    out = agent.summarize_bot(
        {"name": "aralie", "rating": 1161, "wins": 10, "losses": 5, "draws": 2}
    )
    assert "aralie" in out and "1161" in out and "10-5-2" in out


def test_summarize_bot_nested_theaters_shape():
    # Real get_bot shape (verified live 2026-11-19): stats live under
    # theaters.<theater>, not at the top level.
    out = agent.summarize_bot(
        {
            "name": "ephemeral-falconer",
            "theaters": {
                "armor": {
                    "rating": 2578,
                    "wins": 27,
                    "losses": 1,
                    "draws": 5,
                    "rank": 1,
                }
            },
        }
    )
    assert "ephemeral-falconer" in out and "2578" in out and "27-1-5" in out


def test_summarize_bot_unknown_shape_does_not_crash():
    out = agent.summarize_bot({"unexpected": True})
    assert "unexpected" in out


def test_full_mode_requires_key(monkeypatch):
    monkeypatch.delenv("BATTLE_TRAINING_API_KEY", raising=False)
    args = agent.build_parser().parse_args(["--mode", "full", "--bot", "x"])
    try:
        import asyncio

        asyncio.run(agent.full(session=None, args=args))
    except SystemExit as exc:
        assert "BATTLE_TRAINING_API_KEY" in str(exc)
    else:  # pragma: no cover - the guard must fire before any session use
        raise AssertionError("full() should exit without an API key")


def test_full_mode_requires_controller_file(monkeypatch, tmp_path):
    monkeypatch.setenv("BATTLE_TRAINING_API_KEY", "fake-key-for-test")
    monkeypatch.chdir(tmp_path)
    args = agent.build_parser().parse_args(
        ["--mode", "full", "--bot", "x", "--controller", "missing.js"]
    )
    try:
        import asyncio

        asyncio.run(agent.full(session=None, args=args))
    except SystemExit as exc:
        assert "Controller not found" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("full() should exit without a controller file")


def test_constants_match_live_mcp_server():
    assert agent.MCP_URL == "https://api.battle.training/mcp"
    assert agent.DEFAULT_VS == "house:hunter"
    assert agent.POLL_MAX_TRIES * agent.POLL_INTERVAL_S >= 60


class _FakeContent:
    def __init__(self, text):
        self.text = text


class _FakeResult:
    def __init__(self, text, is_error=False):
        self.content = [_FakeContent(text)]
        self.isError = is_error


class _FakeSession:
    """Minimal stand-in for ClientSession: answers each tool from a script."""

    def __init__(self, script):
        self._script = script
        self.calls = []
        self.call_args = []  # (tool name, args) in call order

    async def call_tool(self, name, args):
        self.calls.append(name)
        self.call_args.append((name, args))
        return self._script[name]


def test_full_mode_scrimmage_non_json_does_not_crash(monkeypatch, tmp_path):
    # Regression test (review 19 Nov): try_json falls back to a raw string
    # when the scrimmage tool returns non-JSON text; full() must print the
    # raw payload and skip the poll instead of raising AttributeError.
    import asyncio

    monkeypatch.setenv("BATTLE_TRAINING_API_KEY", "fake-key-for-test")
    monkeypatch.chdir(tmp_path)
    Path("controller.js").write_text("// fake controller", encoding="utf-8")
    script = {
        "whoami": _FakeResult('{"ok": true}'),
        "get_bot": _FakeResult(
            '{"name": "x", "rating": 100, "wins": 0, "losses": 0, "draws": 0}'
        ),
        "upload_version": _FakeResult("uploaded"),
        "scrimmage": _FakeResult("plain text, not json"),
    }
    session = _FakeSession(script)
    args = agent.build_parser().parse_args(["--mode", "full", "--bot", "x"])
    asyncio.run(agent.full(session=session, args=args))  # must not raise
    assert "get_match" not in session.calls


def test_demo_uses_chosen_theater():
    # demo() must forward --theater to get_starter (Season 3: the starter
    # is theater-specific; the old code hardcoded "armor").
    import asyncio

    script = {
        "get_started": _FakeResult("# guide"),
        "get_starter": _FakeResult("// starter"),
        "get_ladder": _FakeResult('{"entries": []}'),
    }
    session = _FakeSession(script)
    args = agent.build_parser().parse_args(["--theater", "sub"])
    asyncio.run(agent.demo(session, args))
    starter_calls = [a for n, a in session.call_args if n == "get_starter"]
    assert starter_calls == [{"theater": "sub"}]


def _full_script():
    # Script for a full() run where the bot already exists and the
    # scrimmage returns non-JSON text (poll skipped, like the regression
    # test above) — enough to inspect the scrimmage arguments.
    return {
        "whoami": _FakeResult('{"ok": true}'),
        "get_bot": _FakeResult(
            '{"name": "x", "rating": 100, "wins": 0, "losses": 0, "draws": 0}'
        ),
        "upload_version": _FakeResult("uploaded"),
        "scrimmage": _FakeResult("plain text, not json"),
    }


def test_full_forwards_theater_and_version_to_scrimmage(monkeypatch, tmp_path):
    import asyncio

    monkeypatch.setenv("BATTLE_TRAINING_API_KEY", "fake-key-for-test")
    monkeypatch.chdir(tmp_path)
    Path("controller.js").write_text("// fake controller", encoding="utf-8")
    session = _FakeSession(_full_script())
    args = agent.build_parser().parse_args(
        ["--mode", "full", "--bot", "x", "--theater", "sub", "--version", "v3"]
    )
    asyncio.run(agent.full(session=session, args=args))
    scrimmage = [a for n, a in session.call_args if n == "scrimmage"]
    assert len(scrimmage) == 1
    assert scrimmage[0]["theater"] == "sub"
    assert scrimmage[0]["version"] == "v3"


@pytest.mark.parametrize("theater", ["air", "space"])
def test_full_omits_theater_for_air_and_space(monkeypatch, tmp_path, theater):
    # Guard: the scrimmage tool only accepts theater armor/sub. For
    # air/space the argument must be left out entirely, not sent with an
    # invalid value. (No --version here, so it must be absent too.)
    import asyncio

    monkeypatch.setenv("BATTLE_TRAINING_API_KEY", "fake-key-for-test")
    monkeypatch.chdir(tmp_path)
    Path("controller.js").write_text("// fake controller", encoding="utf-8")
    session = _FakeSession(_full_script())
    args = agent.build_parser().parse_args(
        ["--mode", "full", "--bot", "x", "--theater", theater]
    )
    asyncio.run(agent.full(session=session, args=args))
    scrimmage = [a for n, a in session.call_args if n == "scrimmage"]
    assert len(scrimmage) == 1
    assert "theater" not in scrimmage[0]
    assert "version" not in scrimmage[0]
