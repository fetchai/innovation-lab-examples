import unittest

from scout import analyze, markdown, slug


class ScoutTest(unittest.TestCase):
    def setUp(self):
        self.bot = {
            "name": "alpha",
            "versions": [{"active": True, "label": "v1", "rating": 900, "rd": 30}],
            "matches": [
                {
                    "a": {"bot": "beta"},
                    "b": {"bot": "alpha", "version": "v1"},
                    "winner": 0,
                    "status": "done",
                    "ladder": "public",
                    "created_at": 10,
                    "id": "m_1",
                }
            ],
        }
        self.stats = {
            "bot": "alpha",
            "version": "v1",
            "opponents": [
                {"bot": "beta", "wins": 0, "losses": 3, "draws": 1, "games": 4}
            ],
        }

    def run_report(self):
        return analyze(self.bot, self.stats)

    def test_scores(self):
        row = self.run_report()["matchups"][0]
        self.assertEqual((row["points_pct"], row["adjusted_pct"]), (12.5, 31.25))

    def test_replay(self):
        self.assertIn("m_1.jsonl", markdown(self.run_report()))

    def test_win(self):
        self.bot["matches"][0]["winner"] = 1
        self.assertNotIn("m_1", markdown(self.run_report()))

    def test_old_version(self):
        self.bot["matches"][0]["b"]["version"] = "old"
        self.assertNotIn("m_1", markdown(self.run_report()))

    def test_threshold(self):
        self.assertFalse(analyze(self.bot, self.stats, 5)["matchups"])

    def test_stale_snapshot(self):
        self.stats["version"] = "v2"
        self.assertRaises(ValueError, self.run_report)

    def test_invalid_count(self):
        self.stats["opponents"][0]["games"] = 7
        self.assertRaises(ValueError, self.run_report)

    def test_path(self):
        self.assertRaises(ValueError, slug, "../me")
