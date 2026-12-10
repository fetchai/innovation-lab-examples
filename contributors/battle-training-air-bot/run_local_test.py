#!/usr/bin/env python3
"""Run the battle-training Air controller against the house squads locally.

Downloads the arena's Air kit (air-sim.mjs, air-test.mjs) into this folder
if it is missing, then runs the arena's own test runner and prints the
per-opponent summary. No account or key is needed.

Usage:
    python run_local_test.py [--seeds 6] [--vs ace,hauler]
"""

import argparse
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = {
    "air-sim.mjs": "https://battle.training/air-kit/air-sim.mjs",
    "air-test.mjs": "https://battle.training/air-kit/air-test.mjs",
}


def ensure_kit() -> None:
    for name, url in KIT.items():
        path = HERE / name
        if path.exists():
            continue
        print(f"downloading {name} ...")
        urllib.request.urlretrieve(url, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=6)
    parser.add_argument(
        "--vs", default=None, help="comma-separated house squads, e.g. ace,hauler"
    )
    args = parser.parse_args()
    ensure_kit()
    cmd = ["node", "air-test.mjs", "controller-air.js", "--seeds", str(args.seeds)]
    if args.vs:
        cmd += ["--vs", args.vs]
    proc = subprocess.run(cmd, cwd=HERE)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
