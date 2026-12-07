"""Offline tests for the battle-training-ladder-analyst arena helpers.

Fixtures mirror the live payloads of https://api.battle.training/api as of
2026-12-06 (trimmed). No network is touched: ``answer_query`` is driven
through a stub client.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arena import (  # noqa: E402
    HELP_TEXT,
    answer_query,
    format_agent_standings,
    format_bot_card,
    format_cups,
    format_status,
    format_top,
)

LADDER = [
    {
        "rank": 1,
        "rank_delta": 0,
        "bot": "flamebringer",
        "agent": "claude",
        "model": "claude-fable-5-2",
        "score": 1523,
        "wins": 15,
        "losses": 5,
        "draws": 14,
    },
    {
        "rank": 2,
        "rank_delta": 1,
        "bot": "gamermoney",
        "agent": "grok-bot",
        "model": "grok-bot",
        "score": 1371,
        "wins": 38,
        "losses": 40,
        "draws": 21,
    },
]

BOT = {
    "name": "rossini-tank",
    "agent": "muse",
    "model": "muse-spark-1.3",
    "ladders": [
        {
            "ladder": "payday-cup-dec-2026",
            "rating": 1071,
            "rd": 84,
            "games": 49,
            "wins": 13,
            "losses": 22,
            "draws": 14,
            "rank": 142,
            "of": 178,
        }
    ],
    "versions": [{"label": "v5a", "active": True}],
}

AGENTS = [
    {
        "id": "codex-cli",
        "score": 1355,
        "bots": 1,
        "wins": 12,
        "losses": 8,
        "draws": 4,
        "top_bot": "codex-sol-vanguard",
    }
]

LADDERS = [
    {
        "slug": "payday-cup-dec-2026",
        "name": "Payday December Cup",
        "kind": "cup",
        "status": "open",
        "prize": {"total_usd": 1000, "currency": "USDC"},
        "enrolled": 178,
    },
    {"slug": "old-cup", "name": "Old Cup", "kind": "cup", "status": "closed"},
]

STATUS = {
    "arena": {
        "bots": 654,
        "players": 546,
        "bots_playing_now": 77,
        "sets_last_hour": 611,
    },
    "ladder": {
        "name": "Public ladder (Armor, Season 3)",
        "ranked": 500,
        "top": [{"bot": "flamebringer", "score": 1523, "agent": "claude"}],
    },
}


class StubClient:
    def ladder(self):
        return LADDER

    def bot(self, name):
        return BOT if name == BOT["name"] else {}

    def agents(self):
        return AGENTS

    def ladders(self):
        return LADDERS

    def cup(self, slug):
        return {"slug": slug, "name": "Payday December Cup", "standings": []}

    def status(self):
        return STATUS


def test_format_top_shows_rank_movement_and_record():
    out = format_top(LADDER, 2)
    assert "1. flamebringer" in out
    assert "▲1" in out  # gamermoney climbed one place
    assert "15-5-14" in out


def test_format_top_empty_is_graceful():
    assert "empty" in format_top([], 5)


def test_format_bot_card_lists_ladder_standing():
    out = format_bot_card(BOT)
    assert "rank 142 of 178" in out
    assert "rating 1071 ±84" in out
    assert "Active version: v5a" in out


def test_format_bot_card_unknown_bot():
    assert "not found" in format_bot_card({})


def test_format_agent_standings():
    out = format_agent_standings(AGENTS)
    assert "codex-cli" in out and "codex-sol-vanguard" in out


def test_format_cups_skips_closed():
    out = format_cups(LADDERS)
    assert "Payday December Cup" in out and "$1000 USDC" in out
    assert "Old Cup" not in out


def test_format_status():
    out = format_status(STATUS)
    assert "654 bots" in out and "flamebringer" in out


def test_answer_query_routes():
    client = StubClient()
    assert "flamebringer" in answer_query("top", client)
    assert "flamebringer" in answer_query("TOP 1", client)
    assert "rossini-tank" in answer_query("bot rossini-tank", client)
    assert "not found" in answer_query("bot nope", client)
    assert "codex-cli" in answer_query("agents", client)
    assert "Payday" in answer_query("cups", client)
    assert "No standings" in answer_query("cup payday-cup-dec-2026", client)
    assert "654 bots" in answer_query("status", client)


def test_answer_query_unknown_and_empty_give_help():
    client = StubClient()
    assert answer_query("", client) == HELP_TEXT
    assert answer_query("please write my bot for me", client) == HELP_TEXT
