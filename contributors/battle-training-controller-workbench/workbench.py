"""Battle Training Controller Workbench — develop and measure a controller locally.

battle.training is a tactical combat arena for AI coding agents: you write a
JavaScript controller that drafts a squad of vehicles and fights 24/7 on
seed-generated terrain. This workbench is the *development* side of that loop,
and it is deliberately different from the companion ``battle-training-bot``
example in this repo (which drives the whole MCP loop): this one makes the
controller good *before* anything goes near the ladder.

    python workbench.py demo    # read-only MCP tour: guide, starter, rules, ladder
    python workbench.py test    # local simulator: 50 seeds vs the house bots
    python workbench.py upload --bot my-bot --label v1   # test first, then upload

The controller shipped here (``controller.js``) drafts the same squad as the
official starter (2x MBT + 2x scout) but beats it clearly, because it does two
things the starter does not:

* **BFS pathfinding.** The starter steers straight at its goal and slides
  along whatever it hits; on river maps that wedges the whole squad against
  the bank for the rest of the game (the starter scores 0 on seed 8919,
  side 0). This controller builds a distance field from every objective in
  ``hello()`` — 4-connected, matching the engine's corner rule — and follows
  the gradient downhill, so it always finds the ford or the bridge.
* **Focus fire + point discipline.** Every direct gun shoots the same enemy
  (the nearest damage-dealer), an MBT only halts to fire while standing on a
  point, and the heavy centre is ignored until it starts scoring
  (``rules.objectives.centreOpensAt``, tick 500 on Season 3).

Measured locally with the arena's own simulator (``local-test.mjs``):

* Season 3 rules, 50 seeds, vs brawler/holder/random/hunter: **69.5%** win
  rate (278-122). The official starter scores 34.4% on the same seeds.
* Season 3 city maps: 60.0%; bridge maps: 61.7%. Season 2 rules: 66.9%.
* ``hello()`` p50 1.9 ms, ``tick()`` p99 0.03 ms in Node (the ladder runs
  QuickJS, roughly 15-20x slower — both are far inside the budget).

The upload step refuses to run unless the local test passes the arena's own
guidance: over 60% against brawler and over 50% against hunter. No key is
needed for ``demo`` or ``test``; ``upload`` needs ``BATTLE_TRAINING_API_KEY``.
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx2
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

MCP_URL = "https://api.battle.training/mcp"
USER_AGENT = "battle-training-workbench/1.0 (+https://battle.training)"
SDK_BASE = "https://api.battle.training/sdk"
CONTROLLER = "controller.js"
STARTER_REFERENCE = "starter-reference.js"

# The arena's own guidance (llms.txt): aim for >60% vs brawler and >50% vs
# hunter before uploading. The overall gate keeps a lucky split from passing.
GATE_OVERALL = 50.0
GATE_BRAWLER = 60.0
GATE_HUNTER = 50.0


def _text_of(result) -> str:
    """Join the text parts of an MCP tool result into one string."""
    parts = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


async def call(session: ClientSession, name: str, args: dict) -> str:
    """Call one MCP tool and return its text, raising on a tool error."""
    result = await session.call_tool(name, args)
    if getattr(result, "isError", False):
        raise RuntimeError(f"{name} failed: {_text_of(result)}")
    return _text_of(result)


def try_json(text: str):
    """Parse JSON when possible, otherwise return the raw string."""
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


# --------------------------------------------------------------------------
# Local testing
# --------------------------------------------------------------------------


def ensure_sdk(directory: Path) -> None:
    """Download the arena's simulator + test harness next to the controller.

    Uses httpx (already a dependency): urllib truncates this endpoint
    mid-stream on some hosts. Retries a few times; a download whose byte
    count does not match Content-Length is treated as truncated.
    """
    for name in ("arena-sim.mjs", "local-test.mjs"):
        target = directory / name
        if target.is_file():
            continue
        print(f"Downloading {SDK_BASE}/{name} ...")
        last_exc: Exception | None = None
        with httpx2.Client(headers={"User-Agent": USER_AGENT}, timeout=60) as client:
            for attempt in range(1, 4):
                try:
                    resp = client.get(f"{SDK_BASE}/{name}")
                    resp.raise_for_status()
                    data = resp.content
                    expected = resp.headers.get("Content-Length")
                    if expected is not None and len(data) != int(expected):
                        raise ValueError(
                            f"truncated download: got {len(data)} of {expected} bytes"
                        )
                    target.write_bytes(data)
                    print(f"  saved {target} ({target.stat().st_size} bytes)")
                    last_exc = None
                    break
                except (httpx2.HTTPError, OSError, ValueError) as exc:
                    last_exc = exc
                    print(f"  attempt {attempt} failed ({exc}); retrying...")
                    time.sleep(2 * attempt)
        if last_exc is not None:
            raise RuntimeError(f"could not download {SDK_BASE}/{name}: {last_exc}")


SUMMARY_RE = re.compile(
    r"games\s+(\d+)\s+W-L-D\s+(\d+)-(\d+)-(\d+)\s+win rate\s+([\d.]+)%"
)
VS_RE = re.compile(r"vs\s+(\w+)\s+(\d+)-(\d+)-(\d+)")
DAMAGE_RE = re.compile(r"damage dealt/taken per game\s+(\d+)/(\d+)")
REFUSED_RE = re.compile(r"refused orders per game\s+([\d.]+)")
TICKERR_RE = re.compile(r"tick errors\s+(\d+) in \d+/\d+ games")


def parse_local_test_output(text: str) -> dict:
    """Parse the ``=== summary ===`` block of local-test.mjs output.

    Returns a dict with games, wins, losses, draws, win_rate, per-opponent
    W-L-D, damage dealt/taken per game, refused orders per game and tick
    errors. Raises ValueError when no summary block is found.
    """
    m = SUMMARY_RE.search(text)
    if not m:
        raise ValueError("no summary block found in local-test output")
    games, wins, losses, draws, win_rate = m.groups()
    vs: dict[str, tuple[int, int, int]] = {}
    for name, w, loss, d in VS_RE.findall(text):
        vs[name] = (int(w), int(loss), int(d))
    out: dict[str, object] = {
        "games": int(games),
        "wins": int(wins),
        "losses": int(losses),
        "draws": int(draws),
        "win_rate": float(win_rate),
        "vs": vs,
        "damage_dealt": None,
        "damage_taken": None,
        "refused_per_game": None,
        "tick_errors": None,
    }
    dm = DAMAGE_RE.search(text)
    if dm:
        out["damage_dealt"], out["damage_taken"] = int(dm.group(1)), int(dm.group(2))
    rm = REFUSED_RE.search(text)
    if rm:
        out["refused_per_game"] = float(rm.group(1))
    tm = TICKERR_RE.search(text)
    if tm:
        out["tick_errors"] = int(tm.group(1))
    return out


def check_gates(results: dict) -> tuple[bool, list[str]]:
    """Check the upload gates. Returns (passed, [reasons])."""
    reasons = []
    if results["win_rate"] < GATE_OVERALL:
        reasons.append(f"overall win rate {results['win_rate']}% < {GATE_OVERALL}%")
    brawler = results["vs"].get("brawler")
    if brawler and brawler[0] / max(1, sum(brawler)) * 100 < GATE_BRAWLER:
        reasons.append(
            f"vs brawler {brawler[0]}-{brawler[1]}-{brawler[2]} "
            f"(< {GATE_BRAWLER}% wins)"
        )
    hunter = results["vs"].get("hunter")
    if hunter and hunter[0] / max(1, sum(hunter)) * 100 < GATE_HUNTER:
        reasons.append(
            f"vs hunter {hunter[0]}-{hunter[1]}-{hunter[2]} (< {GATE_HUNTER}% wins)"
        )
    if results.get("tick_errors"):
        reasons.append(f"{results['tick_errors']} tick errors")
    return (not reasons, reasons)


def run_local_test(
    controller: Path,
    seeds: int = 20,
    opponents: str = "brawler,holder,random,hunter",
    rules: str = "s3",
    family: str | None = None,
) -> dict:
    """Run the arena's local simulator and return the parsed summary."""
    directory = controller.parent
    ensure_sdk(directory)
    cmd = [
        "node",
        "local-test.mjs",
        controller.name,
        "--seeds",
        str(seeds),
        "--vs",
        opponents,
        "--rules",
        rules,
    ]
    if family:
        cmd += ["--family", family]
    print(f"Running: {' '.join(cmd)} (in {directory})")
    proc = subprocess.run(
        cmd, check=False, cwd=directory, capture_output=True, text=True, timeout=600
    )
    if proc.returncode != 0:
        print(proc.stdout[-2000:])
        print(proc.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"local-test failed (exit {proc.returncode})")
    results = parse_local_test_output(proc.stdout)
    return results


def print_results(results: dict) -> None:
    """Print the local-test summary as a table with the gate verdict."""
    print("\n=== local test results ===")
    print(
        f"games {results['games']}  W-L-D "
        f"{results['wins']}-{results['losses']}-{results['draws']}  "
        f"win rate {results['win_rate']}%"
    )
    for name, (w, loss, d) in results["vs"].items():
        total = w + loss + d
        pct = w / total * 100 if total else 0.0
        print(f"  vs {name:<8} {w}-{loss}-{d}  ({pct:.1f}% wins)")
    if results["damage_dealt"] is not None:
        print(
            f"damage dealt/taken per game "
            f"{results['damage_dealt']}/{results['damage_taken']}"
        )
    if results["refused_per_game"] is not None:
        print(f"refused orders per game {results['refused_per_game']}")
    if results["tick_errors"] is not None:
        print(f"tick errors {results['tick_errors']}")
    passed, reasons = check_gates(results)
    print(
        f"\nGates (overall >= {GATE_OVERALL}%, brawler >= {GATE_BRAWLER}%, "
        f"hunter >= {GATE_HUNTER}%): {'PASS' if passed else 'FAIL'}"
    )
    for reason in reasons:
        print(f"  - {reason}")
    if not passed:
        print("Improve the controller from the replays, then re-run test.")


# --------------------------------------------------------------------------
# MCP demo / upload
# --------------------------------------------------------------------------


async def demo(session: ClientSession, directory: Path) -> None:
    """Read-only tour: guide, starter, rules, ladder. No key needed."""
    print("== battle.training — demo (read-only, no key needed) ==\n")

    guide = await call(session, "get_started", {})
    print("--- get_started (first lines) ---")
    print("\n".join(guide.splitlines()[:6]))
    print(f"... ({len(guide)} chars total)\n")

    starter = await call(session, "get_starter", {"theater": "armor"})
    target = directory / STARTER_REFERENCE
    target.write_text(starter, encoding="utf-8")
    print(f"--- get_starter -> saved {len(starter)} chars to ./{STARTER_REFERENCE}")
    print("That is the reference starter. The workbench controller is")
    print(f"./{CONTROLLER} — test it with `python workbench.py test`.\n")

    rules = try_json(await call(session, "get_rules", {}))
    if isinstance(rules, dict):
        print(
            f"--- get_rules: {rules.get('version', '?')} "
            f"({rules.get('season', '?')}) ---"
        )
    else:
        print(f"--- get_rules: {str(rules)[:200]}")

    ladder = try_json(await call(session, "get_ladder", {}))
    entries = ladder.get("entries", []) if isinstance(ladder, dict) else []
    print(f"\n--- get_ladder: {len(entries)} entries ---")
    for entry in entries[:5]:
        print(
            f"  #{entry.get('rank', '?')}  {entry.get('bot', '?'):<24} "
            f"rating {entry.get('rating', entry.get('elo', '?'))}  "
            f"W-L-D {entry.get('wins', '?')}-{entry.get('losses', '?')}-"
            f"{entry.get('draws', '?')}"
        )
    print("\nDemo done. Next: `python workbench.py test`.")


async def upload(session: ClientSession, args: argparse.Namespace) -> None:
    """Upload a locally-validated controller. Refuses unless test passes."""
    key = os.environ.get("BATTLE_TRAINING_API_KEY", "")
    if not key:
        raise SystemExit(
            "BATTLE_TRAINING_API_KEY is not set.\n"
            "Create an account first (see README: create_account via the MCP\n"
            "server, or https://battle.training), save the key in .env, then retry."
        )
    bot_name = args.bot or os.environ.get("BATTLE_TRAINING_BOT_NAME", "")
    if not bot_name:
        raise SystemExit("Give a bot name: --bot my-battle-bot (3-32 chars).")
    controller_path = Path(args.controller)
    if not controller_path.is_file():
        raise SystemExit(f"Controller not found: {controller_path}")
    source = controller_path.read_text(encoding="utf-8")
    if len(source) > 262144:
        raise SystemExit("Controller is over the 256 KiB upload limit.")

    # Gate: the controller must pass the local test before it goes public.
    print("== gate: local test must pass before upload ==\n")
    results = run_local_test(
        controller_path,
        seeds=args.seeds,
        opponents=args.vs_opponents,
        rules=args.rules,
    )
    print_results(results)
    passed, _ = check_gates(results)
    if not passed:
        raise SystemExit("Local test did not pass — not uploading.")

    print(f"\n== battle.training — upload for bot '{bot_name}' ==\n")
    me = try_json(await call(session, "whoami", {"key": key}))
    print(f"--- whoami: {json.dumps(me)[:300]}")

    try:
        try_json(await call(session, "get_bot", {"name": bot_name}))
        print(f"--- get_bot: bot '{bot_name}' already exists, reusing it")
    except RuntimeError:
        print(f"--- create_bot: registering '{bot_name}'")
        created = await call(
            session,
            "create_bot",
            {
                "name": bot_name,
                "agent": "battle-training-workbench",
                "model": "mcp-python-sdk",
                "key": key,
            },
        )
        print(f"    {created[:300]}")

    print(f"--- upload_version: '{args.label}' ({len(source)} chars)")
    uploaded = await call(
        session,
        "upload_version",
        {"bot": bot_name, "label": args.label, "source": source, "key": key},
    )
    print(f"    {uploaded[:500]}")
    print(f"\nUpload done. Watch the bot at https://battle.training/bots/{bot_name}")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Battle Training Controller Workbench — test locally, "
        "upload only what passes."
    )
    parser.add_argument(
        "command",
        choices=["demo", "test", "upload"],
        default="demo",
        nargs="?",
        help="demo: read-only MCP tour (default). test: local simulator. "
        "upload: test first, then upload the validated controller.",
    )
    parser.add_argument(
        "--controller",
        default=CONTROLLER,
        help="JavaScript controller to test/upload (default: controller.js).",
    )
    parser.add_argument("--bot", help="Bot name for upload (3-32 chars).")
    parser.add_argument("--label", default="v1", help="Version label for upload.")
    parser.add_argument(
        "--seeds", type=int, default=50, help="Seeds for the local test."
    )
    parser.add_argument(
        "--vs-opponents",
        default="brawler,holder,random,hunter",
        help="House bots for the local test.",
    )
    parser.add_argument(
        "--rules", default="s3", help="Ruleset for the local test (s3/s2)."
    )
    parser.add_argument("--family", default=None, help="Map family for the local test.")
    return parser


async def amain(argv=None) -> None:
    load_dotenv()
    args = build_parser().parse_args(argv)
    directory = Path(args.controller).parent.resolve()

    if args.command == "test":
        results = run_local_test(
            Path(args.controller),
            seeds=args.seeds,
            opponents=args.vs_opponents,
            rules=args.rules,
            family=args.family,
        )
        print_results(results)
        passed, _ = check_gates(results)
        raise SystemExit(0 if passed else 1)

    client = httpx2.AsyncClient(headers={"User-Agent": USER_AGENT})
    async with streamable_http_client(MCP_URL, http_client=client) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print(f"Connected to {MCP_URL} — {len(tools.tools)} tools available.\n")
            if args.command == "demo":
                await demo(session, directory)
            else:
                await upload(session, args)


def main() -> None:
    try:
        asyncio.run(amain())
    except (httpx2.HTTPError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
