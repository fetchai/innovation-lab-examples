"""Offline tests for the battle-training Air controller.

Run:  python -m pytest tests/ -q

The draft checks need only Node.js. The short local match needs the arena
kit (air-sim.mjs, air-test.mjs) in the example folder; it is skipped when
the kit has not been downloaded (see run_local_test.py).
"""

import json
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
CONTROLLER = HERE / "controller-air.js"

DRAFT_JS = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
globalThis.controller = undefined;
new Function("globalThis", src)(globalThis);
const h = { draft: { budget: 13, costs: { kestrel: 3, lance: 5, warden: 4, anvil: 4 } } };
console.log(JSON.stringify(globalThis.controller.draft(h)));
"""


def test_controller_file_exists_and_sets_controller():
    assert CONTROLLER.exists()
    src = CONTROLLER.read_text()
    assert "globalThis.controller" in src
    assert "draft(h)" in src and "tick(o)" in src


def test_draft_is_legal_and_within_budget():
    proc = subprocess.run(
        ["node", "-e", DRAFT_JS, str(CONTROLLER)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    squad = json.loads(proc.stdout.strip())
    costs = {"kestrel": 3, "lance": 5, "warden": 4, "anvil": 4}
    assert 2 <= len(squad) <= 3
    assert all(kind in costs for kind in squad)
    assert sum(costs[kind] for kind in squad) <= 13


@pytest.mark.skipif(
    not (HERE / "air-sim.mjs").exists() or not (HERE / "air-test.mjs").exists(),
    reason="Air kit not downloaded; run python run_local_test.py first",
)
def test_short_local_match_beats_weakest_house_squad():
    proc = subprocess.run(
        ["node", "air-test.mjs", "controller-air.js", "--vs", "drone", "--seeds", "1"],
        cwd=HERE,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stderr
    total = [ln for ln in proc.stdout.splitlines() if ln.startswith("total:")]
    assert total, proc.stdout
    # e.g. "total: 2 won, 0 lost, 0 drawn."
    won = int(total[0].split("won,")[0].split(":")[1])
    lost = int(total[0].split("won,")[1].split("lost,")[0])
    assert won > lost
