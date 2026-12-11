"""Offline regression tests for the public match API's result ordering."""

import unittest

from replay_report import summarize


def public_match():
    match_id = "m_816039c62d49"
    replay_url = f"https://api.battle.training/api/replays/{match_id}.jsonl"
    return {
        "id": match_id,
        "ladder": "public",
        "status": "done",
        "seed": 117565913,
        "a": {"bot": "cedar-objective"},
        "b": {"bot": "iron-sabi"},
        "games": [
            {"g": 1, "swap": False, "winner": 1, "replay_url": f"{replay_url}?game=1"},
            {"g": 2, "swap": True, "winner": 0, "replay_url": f"{replay_url}?game=2"},
        ],
    }


class ReplayReportTests(unittest.TestCase):
    def test_public_match_keeps_winner_identity_when_seats_swap(self):
        report = summarize([public_match()])
        self.assertEqual(report["by_seat"], {"red": 2})
        self.assertEqual(
            [game["winner_bot"] for game in report["games"]],
            ["iron-sabi", "cedar-objective"],
        )
        self.assertEqual(report["by_map_seed"][0]["red"], 2)

    def test_ignores_duplicates_and_unfinished_matches(self):
        match = public_match()
        pending = dict(public_match(), id="pending", status="running")
        self.assertEqual(summarize([match, pending, match])["game_count"], 2)

    def test_counts_draws_without_a_winning_bot(self):
        match = public_match()
        match["games"][0]["winner"] = None
        report = summarize([match])
        self.assertEqual(report["by_seat"], {"draw": 1, "red": 1})
        self.assertIsNone(report["games"][0]["winner_bot"])

    def test_empty_index(self):
        self.assertEqual(summarize([])["game_count"], 0)


if __name__ == "__main__":
    unittest.main()
