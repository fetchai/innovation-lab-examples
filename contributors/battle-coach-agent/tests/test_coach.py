"""Offline tests for the coach: no network, fixtures shaped like the public API."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import coach  # noqa: E402

STARTER = """
  if (target && best < spec.gun.maxRange * 0.8 && u.kind !== "scout") goal = null;
  order.throttle = Math.abs(d) > 512 ? Math.round(FP * 0.2) : FP;
"""


def snapshot(**overrides):
    base = {
        "bot": {
            "name": "atef-s1",
            "versions": [
                {
                    "label": "v1",
                    "active": True,
                    "rating": 1168,
                    "games": 30,
                    "wins": 9,
                    "losses": 19,
                    "draws": 2,
                    "health": {"timeouts": 0, "exceptions": 2, "idle_ticks": 0},
                    "smoke": {"buildings": {"city": {"blocked_share": 17}, "margin": 5}},
                }
            ],
        },
        "history": {"versions": [{"version": "v1", "points": [[1, 1250, 300], [2, 1200, 290], [3, 1168, 280]]}]},
        "opponents": {
            "opponents": [
                {"bot": "ramdan-spar", "games": 6, "wins": 1, "losses": 5, "draws": 0},
                {"bot": "rare-foe", "games": 1, "wins": 1, "losses": 0, "draws": 0},
            ]
        },
        "matches": {
            "matches": [
                {
                    "id": "m_1",
                    "status": "done",
                    "score": [3600, 4800],
                    "a": {"bot": "ramdan-spar", "rating_before": 1198, "rating_after": 1230},
                    "b": {"bot": "atef-s1", "rating_before": 1200, "rating_after": 1168},
                    "watch_url": "https://battle.training/watch?match=m_1",
                    "games": [
                        {"g": 1, "winner": 0, "reason": "eliminated", "ticks": 1180, "score": [1836, 2584]},
                        {"g": 2, "winner": 0, "reason": "timeout", "ticks": 1184, "score": [1844, 2308]},
                    ],
                }
            ]
        },
    }
    base.update(overrides)
    return base


class DiagnoseTests(unittest.TestCase):
    def codes(self, snap):
        return {finding.code for finding in coach.diagnose(snap).findings}

    def test_runtime_and_smoke_problems_come_first(self):
        report = coach.diagnose(snapshot())
        self.assertEqual(report.findings[0].severity, 3)
        self.assertIn("health_exceptions", self.codes(snapshot()))
        self.assertIn("smoke_blocked", self.codes(snapshot()))

    def test_small_matchups_are_ignored(self):
        report = coach.diagnose(snapshot())
        names = [item["bot"] for item in report.opponents]
        self.assertEqual(names, ["ramdan-spar"])

    def test_loss_reason_is_read_from_the_bot_side(self):
        losses = coach.lost_games(snapshot(), "atef-s1")
        self.assertEqual(len(losses), 2)
        self.assertIn("timeout", {loss["reason"] for loss in losses})

    def test_a_winning_set_produces_no_losses(self):
        snap = snapshot()
        snap["matches"]["matches"][0]["games"] = [
            {"g": 1, "winner": 1, "reason": "eliminated", "ticks": 900, "score": [1200, 2400]}
        ]
        self.assertEqual(coach.lost_games(snap, "atef-s1"), [])

    def test_rating_drop_is_reported(self):
        self.assertIn("rating_down", self.codes(snapshot()))

    def test_markdown_names_the_bot_and_orders_findings(self):
        text = coach.render_markdown(coach.diagnose(snapshot()))
        self.assertIn("# Coach report: atef-s1", text)
        self.assertIn("## What to fix, in order", text)
        self.assertIn("## Matchups", text)

    def test_no_versions_does_not_crash(self):
        snap = snapshot(bot={"name": "empty-bot", "versions": []}, history={"versions": []}, opponents={})
        report = coach.diagnose(snap)
        self.assertEqual(report.version, "None")


class TuneTests(unittest.TestCase):
    def test_defensive_profile_moves_both_knobs(self):
        tuned, changes = coach.tune(STARTER, "defensive")
        self.assertIn("spec.gun.maxRange * 0.55", tuned)
        self.assertIn("Math.round(FP * 0.15) : Math.round(FP * 0.85)", tuned)
        self.assertIn("profile defensive", tuned)
        self.assertEqual({change["knob"] for change in changes}, {"engage_range", "approach_throttle"})

    def test_balanced_profile_keeps_the_starter_values(self):
        tuned, _ = coach.tune(STARTER, "balanced")
        self.assertIn("spec.gun.maxRange * 0.8", tuned)
        self.assertIn("Math.round(FP * 0.2) : FP", tuned)

    def test_a_rewritten_controller_is_refused_instead_of_guessed(self):
        with self.assertRaises(coach.TuneError):
            coach.tune("globalThis.controller = { tick() { return {}; } };", "defensive")

    def test_unknown_profile_is_refused(self):
        with self.assertRaises(coach.TuneError):
            coach.tune(STARTER, "reckless")


class TuneCliTests(unittest.TestCase):
    """The command line must never destroy the file it was given."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.dir = Path(holder.name)
        self.controller = self.dir / "controller.js"
        self.controller.write_text(STARTER, encoding="utf-8")

    def run_tune(self, out, *extra):
        return coach.main(
            ["tune", "--controller", str(self.controller), "--out", str(out), *extra]
        )

    def assert_untouched(self):
        self.assertEqual(self.controller.read_text(encoding="utf-8"), STARTER)

    def test_out_pointing_at_the_controller_is_refused(self):
        self.assertEqual(self.run_tune(self.controller), 1)
        self.assert_untouched()

    def test_a_symlink_to_the_controller_is_refused(self):
        link = self.dir / "link.js"
        os.symlink(self.controller, link)
        self.assertEqual(self.run_tune(link), 1)
        self.assert_untouched()

    def test_a_hard_link_to_the_controller_is_refused(self):
        link = self.dir / "hard.js"
        os.link(self.controller, link)
        self.assertEqual(self.run_tune(link), 1)
        self.assert_untouched()

    def test_an_existing_output_needs_force(self):
        out = self.dir / "v2.js"
        out.write_text("// keep me\n", encoding="utf-8")
        self.assertEqual(self.run_tune(out), 1)
        self.assertEqual(out.read_text(encoding="utf-8"), "// keep me\n")
        self.assertEqual(self.run_tune(out, "--force"), 0)
        self.assertIn("profile balanced", out.read_text(encoding="utf-8"))
        self.assert_untouched()

    def test_a_new_output_is_written(self):
        out = self.dir / "v2.js"
        self.assertEqual(self.run_tune(out, "--profile", "defensive"), 0)
        written = out.read_text(encoding="utf-8")
        self.assertIn("profile defensive", written)
        self.assertIn("spec.gun.maxRange * 0.55", written)
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main()
