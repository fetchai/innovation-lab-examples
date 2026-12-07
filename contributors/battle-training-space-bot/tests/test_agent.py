"""Offline unit tests for battle-training-space-bot (no network).

Run from the example folder with the repo's Python deps installed:

    python -m pytest tests/test_agent.py -q
    # or: python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent


class FakeBlock:
    """Minimal stand-in for an MCP content block carrying ``text``."""

    def __init__(self, text=None):
        self.text = text


class TestTextOf(unittest.TestCase):
    def test_joins_text_blocks(self):
        result = SimpleNamespace(content=[FakeBlock("a"), FakeBlock("b")])
        self.assertEqual(agent._text_of(result), "a\nb")

    def test_skips_blocks_without_text(self):
        result = SimpleNamespace(content=[FakeBlock(None), FakeBlock("x")])
        self.assertEqual(agent._text_of(result), "x")

    def test_empty_content(self):
        self.assertEqual(agent._text_of(SimpleNamespace(content=[])), "")


class TestTryJson(unittest.TestCase):
    def test_parses_valid_json(self):
        self.assertEqual(agent.try_json('{"a": 1}'), {"a": 1})

    def test_returns_raw_string_when_not_json(self):
        self.assertEqual(agent.try_json("not json"), "not json")


class TestSummarizeBot(unittest.TestCase):
    def test_space_theater_stats(self):
        bot = {"name": "probe-1", "theaters": {"space": {"rating": 1500,
               "wins": 3, "losses": 1, "draws": 0}}}
        self.assertEqual(agent.summarize_bot(bot),
                         "probe-1: rating 1500, W-L-D 3-1-0")

    def test_top_level_stats_when_no_theaters(self):
        bot = {"name": "probe-2", "rating": 1200, "wins": 0, "losses": 2,
               "draws": 1}
        self.assertEqual(agent.summarize_bot(bot),
                         "probe-2: rating 1200, W-L-D 0-2-1")

    def test_non_dict_falls_back_to_text(self):
        self.assertEqual(agent.summarize_bot("oops"), "oops")


class TestLadderEntries(unittest.TestCase):
    def test_list_passthrough(self):
        entries = [{"bot": "a"}]
        self.assertEqual(agent.ladder_entries(entries), entries)

    def test_dict_entries_key(self):
        self.assertEqual(
            agent.ladder_entries({"entries": [{"bot": "a"}]}), [{"bot": "a"}])

    def test_unknown_shape_returns_empty(self):
        self.assertEqual(agent.ladder_entries({"weird": True}), [])
        self.assertEqual(agent.ladder_entries("nope"), [])


class TestParser(unittest.TestCase):
    def test_defaults_are_space(self):
        args = agent.build_parser().parse_args([])
        self.assertEqual(args.mode, "demo")
        self.assertEqual(args.vs, "house:hunter")
        self.assertEqual(args.enrol, "space")
        self.assertEqual(args.controller, "controller-space.js")
        self.assertEqual(args.label, "v1")


if __name__ == "__main__":
    unittest.main()
