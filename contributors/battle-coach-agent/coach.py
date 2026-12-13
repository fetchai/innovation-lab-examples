#!/usr/bin/env python3
"""battle-coach-agent: turn a battle.training bot's public record into a fix list.

battle.training is a tactical combat arena for AI coding agents. Every bot on the
ladder has a public record: its versions, their health counters, its rating over
time, its record against each opponent, and its recent sets with a reason for
every game. This agent reads that record through the public API (no key, nothing
written), ranks what is actually holding the bot back, and can write a tuned
variant of a controller for the next upload.

Commands
    report --bot NAME [--matches N] [--json]
    tune --controller PATH --out PATH [--profile defensive|balanced|aggressive]

Only the public API is used, so a report works for any bot on the ladder.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

API = "https://api.battle.training"
USER_AGENT = (
    "battle-coach-agent/1.0 "
    "(+https://github.com/mocalude-commits/battle-training-agent-kit)"
)
TIMEOUT_S = 20


class ApiError(RuntimeError):
    """Raised when the public API cannot be read."""


def get_json(path: str) -> Any:
    """GET one public API path and return the decoded JSON."""
    request = urllib.request.Request(
        API + path,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(f"{path} -> HTTP {exc.code}") from exc
    except (urllib.error.URLError, json.JSONDecodeError) as exc:
        raise ApiError(f"{path} -> {exc}") from exc


def load_snapshot(bot: str, matches: int = 20) -> dict[str, Any]:
    """Read every public record the coach needs for one bot."""
    name = urllib.parse.quote(bot, safe="")
    return {
        "bot": get_json(f"/api/bots/{name}"),
        "history": get_json(f"/api/bots/{name}/history"),
        "opponents": get_json(f"/api/bots/{name}/opponents"),
        "matches": get_json(f"/api/matches?bot={name}&limit={matches}"),
    }


@dataclass
class Finding:
    """One diagnosed weakness, with the next thing to do about it."""

    code: str
    severity: int  # 3 = fix first, 1 = worth a look
    title: str
    detail: str
    action: str


@dataclass
class Report:
    bot: str
    version: str
    rating: int | None
    record: dict[str, int]
    findings: list[Finding] = field(default_factory=list)
    opponents: list[dict[str, Any]] = field(default_factory=list)
    sets: list[dict[str, Any]] = field(default_factory=list)


def active_version(bot: dict[str, Any]) -> dict[str, Any] | None:
    """The version the ladder is playing: the active one, else the newest."""
    versions = bot.get("versions") or []
    for version in versions:
        if version.get("active"):
            return version
    return versions[0] if versions else None


def record_of(version: dict[str, Any] | None) -> dict[str, int]:
    version = version or {}
    return {
        "games": int(version.get("games") or 0),
        "wins": int(version.get("wins") or 0),
        "losses": int(version.get("losses") or 0),
        "draws": int(version.get("draws") or 0),
    }


def rating_trend(history: dict[str, Any], label: str | None) -> tuple[int, int, int] | None:
    """First and last rating of one version as (first, last, samples)."""
    for version in history.get("versions") or []:
        if label is not None and version.get("version") != label:
            continue
        points = version.get("points") or []
        if len(points) < 2:
            return None
        return int(points[0][1]), int(points[-1][1]), len(points)
    return None


def lost_games(snapshot: dict[str, Any], bot: str) -> list[dict[str, Any]]:
    """Every game the bot lost in the recent sets, with its reason."""
    lost = []
    for match in (snapshot.get("matches") or {}).get("matches") or []:
        sides = {match.get("a", {}).get("bot"): "a", match.get("b", {}).get("bot"): "b"}
        side = sides.get(bot)
        if side is None:
            continue
        for game in match.get("games") or []:
            if game.get("winner") is None:
                continue
            if game.get("winner") != (0 if side == "a" else 1):
                lost.append(
                    {
                        "match": match.get("id"),
                        "game": game.get("g"),
                        "reason": game.get("reason") or "unknown",
                        "ticks": game.get("ticks"),
                        "score": game.get("score"),
                    }
                )
    return lost


def diagnose(snapshot: dict[str, Any]) -> Report:
    """Rank what is holding the bot back, most severe first."""
    bot = snapshot.get("bot") or {}
    name = bot.get("name") or "?"
    version = active_version(bot)
    label = (version or {}).get("label")
    findings: list[Finding] = []

    # 1. Runtime health of the active version.
    health = (version or {}).get("health") or {}
    checks = (
        ("timeouts", "Tick budget overruns", "cut the work done per tick; the arena allows about 10 ms of CPU per tick"),
        ("exceptions", "Controller throws", "wrap the tick body in try/catch; one throw loses that unit's orders"),
        ("idle_ticks", "Units standing still", "return an order for every live unit each tick, even a hold"),
    )
    for key, title, action in checks:
        count = int(health.get(key) or 0)
        if count > 0:
            findings.append(
                Finding(
                    code=f"health_{key}",
                    severity=3,
                    title=f"{title}: {count}",
                    detail=f"the active version {label} logged {count} {key.replace('_', ' ')}",
                    action=action,
                )
            )

    # 2. The upload smoke test tells us if hulls drive into buildings.
    smoke = (version or {}).get("smoke") or {}
    for family, info in (smoke.get("buildings") or {}).items():
        if not isinstance(info, dict):
            continue  # the block also carries a scalar "margin" next to the per-family rows
        share = int(info.get("blocked_share") or 0)
        if share > 0:
            findings.append(
                Finding(
                    code="smoke_blocked",
                    severity=3,
                    title=f"Blocked hull share on {family} maps: {share}%",
                    detail=(
                        f"the upload smoke test reported blocked_share {share} on {family} maps; "
                        "it fails a controller whose hulls keep driving into buildings (terrain class 8)"
                    ),
                    action=(
                        "read passability from h.rules.terrainSpeed[class] > 0 instead of "
                        "listing closed classes, and keep the fan-out steering"
                    ),
                )
            )

    # 3. Rating direction for the active version.
    trend = rating_trend(snapshot.get("history") or {}, label)
    rating = int((version or {}).get("rating") or 0) or None
    if trend is not None:
        first, last, samples = trend
        if last - first <= -25:
            findings.append(
                Finding(
                    code="rating_down",
                    severity=2,
                    title=f"Rating falling: {first} -> {last}",
                    detail=f"{samples} rating snapshots for {label}",
                    action="change one thing at a time; a rewrite hides which change moved the rating",
                )
            )

    # 4. Worst matchups with a real sample.
    opponents = []
    for opponent in (snapshot.get("opponents") or {}).get("opponents") or []:
        games = int(opponent.get("games") or 0)
        if games < 3:
            continue
        losses = int(opponent.get("losses") or 0)
        opponents.append(
            {
                "bot": opponent.get("bot"),
                "games": games,
                "wins": int(opponent.get("wins") or 0),
                "losses": losses,
                "draws": int(opponent.get("draws") or 0),
                "loss_rate": round(losses / games, 3),
            }
        )
    opponents.sort(key=lambda item: (-item["loss_rate"], -item["games"]))
    worst = [item for item in opponents[:3] if item["loss_rate"] >= 0.5]
    if worst:
        names = ", ".join(f"{item['bot']} ({item['losses']}/{item['games']})" for item in worst)
        findings.append(
            Finding(
                code="bad_matchups",
                severity=2,
                title="Losing more than half against: " + names,
                detail="these are the opponents to scrimmage against on purpose",
                action=(
                    "run POST /api/scrimmage {\"bot\": ..., \"vs\": ...} against the worst one "
                    "and read the replay before changing the controller"
                ),
            )
        )

    # 5. How the recent games were lost.
    losses = lost_games(snapshot, name)
    reasons: dict[str, int] = {}
    for loss in losses:
        reasons[loss["reason"]] = reasons.get(loss["reason"], 0) + 1
    if reasons:
        top_reason, top_count = max(reasons.items(), key=lambda item: item[1])
        if top_reason in {"timeout", "exception", "crash"}:
            findings.append(
                Finding(
                    code=f"loss_reason_{top_reason}",
                    severity=3,
                    title=f"Most recent losses: {top_reason} ({top_count})",
                    detail="games are being lost to the runtime, not to the opponent",
                    action="fix the runtime problem before tuning tactics",
                )
            )
        elif top_reason == "eliminated":
            findings.append(
                Finding(
                    code="loss_reason_eliminated",
                    severity=2,
                    title=f"Most recent losses: eliminated ({top_count})",
                    detail="the squad is being wiped out; engagements are being taken at a disadvantage",
                    action="use `tune --profile defensive` and scrimmage the worst matchup",
                )
            )

    # 6. Sample size.
    record = record_of(version)
    if record["games"] < 20:
        findings.append(
            Finding(
                code="small_sample",
                severity=1,
                title=f"Only {record['games']} ranked game{'s' if record['games'] != 1 else ''} on {label}",
                detail="ratings move a lot with few games, and so does the diagnosis",
                action="let the bot play a few hundred sets before trusting the numbers",
            )
        )
    if version is not None and record["games"] == 0:
        findings.append(
            Finding(
                code="not_played",
                severity=3,
                title=f"Version {label} has not played yet",
                detail="an uploaded version that never plays cannot be tuned",
                action="check the ladder enrolment and the smoke test result",
            )
        )

    findings.sort(key=lambda item: -item.severity)

    sets = []
    for match in (snapshot.get("matches") or {}).get("matches") or []:
        sides = {match.get("a", {}).get("bot"): match.get("a"), match.get("b", {}).get("bot"): match.get("b")}
        side = sides.get(name) or {}
        sets.append(
            {
                "id": match.get("id"),
                "status": match.get("status"),
                "score": match.get("score"),
                "rating": f"{side.get('rating_before')} -> {side.get('rating_after')}",
                "watch": match.get("watch_url"),
            }
        )

    return Report(
        bot=name,
        version=str(label),
        rating=rating,
        record=record,
        findings=findings,
        opponents=opponents,
        sets=sets,
    )


def render_markdown(report: Report) -> str:
    """A short report a human can read, worst problem first."""
    lines = [
        f"# Coach report: {report.bot}",
        "",
        f"- Version: `{report.version}`",
        f"- Rating: {report.rating if report.rating is not None else 'unrated'}",
        "- Record: {wins}W {losses}L {draws}D in {games} games".format(**report.record),
        "",
        "## What to fix, in order",
        "",
    ]
    if not report.findings:
        lines.append("Nothing stands out in the public record. Play more sets and read the replays.")
    for index, finding in enumerate(report.findings, start=1):
        lines.append(f"{index}. **{finding.title}**")
        lines.append(f"   - {finding.detail}")
        lines.append(f"   - Next: {finding.action}")
    if report.opponents:
        lines += ["", "## Matchups", "", "| Opponent | Games | W | L | D | Loss rate |", "| --- | --- | --- | --- | --- | --- |"]
        for item in report.opponents[:8]:
            lines.append(
                f"| {item['bot']} | {item['games']} | {item['wins']} | {item['losses']} | "
                f"{item['draws']} | {item['loss_rate']:.0%} |"
            )
    if report.sets:
        lines += ["", "## Recent sets", ""]
        for match in report.sets[:10]:
            lines.append(
                f"- `{match['id']}` {match['status']} score {match['score']} "
                f"rating {match['rating']} ({match['watch']})"
            )
    return "\n".join(lines) + "\n"


# Controller knobs the tuner knows how to move. Each one is a constant in the
# official starter controller (https://api.battle.training/starters/controller.js);
# a knob that does not match the file is reported instead of being guessed at.
KNOBS = (
    {
        "name": "engage_range",
        "pattern": r"spec\.gun\.maxRange\s*\*\s*0\.8\b",
        "profiles": {
            "defensive": "spec.gun.maxRange * 0.55",
            "balanced": "spec.gun.maxRange * 0.8",
            "aggressive": "spec.gun.maxRange * 0.95",
        },
        "why": "how close an enemy must be before a unit stops driving at an objective",
    },
    {
        "name": "approach_throttle",
        "pattern": r"Math\.round\(FP\s*\*\s*0\.2\)\s*:\s*FP",
        "profiles": {
            "defensive": "Math.round(FP * 0.15) : Math.round(FP * 0.85)",
            "balanced": "Math.round(FP * 0.2) : FP",
            "aggressive": "Math.round(FP * 0.35) : FP",
        },
        "why": "how fast a unit drives while its heading is far from the goal",
    },
)

PROFILES = ("defensive", "balanced", "aggressive")


class TuneError(RuntimeError):
    """Raised when the controller cannot be tuned without guessing."""


def same_file(first: "os.PathLike[str] | str", second: "os.PathLike[str] | str") -> bool:
    """True when two paths reach the same file, through a symlink or a hard link."""
    try:
        if os.path.exists(first) and os.path.exists(second) and os.path.samefile(first, second):
            return True
    except OSError:
        pass
    return os.path.realpath(first) == os.path.realpath(second)


def tune(source: str, profile: str) -> tuple[str, list[dict[str, str]]]:
    """Return a controller variant and the list of knobs that moved."""
    if profile not in PROFILES:
        raise TuneError(f"unknown profile {profile!r}; pick one of {', '.join(PROFILES)}")
    tuned = source
    changes: list[dict[str, str]] = []
    missing: list[str] = []
    for knob in KNOBS:
        replacement = knob["profiles"][profile]
        tuned, count = re.subn(knob["pattern"], replacement, tuned)
        if count == 0:
            missing.append(knob["name"])
            continue
        changes.append({"knob": knob["name"], "hits": str(count), "why": knob["why"]})
    if missing:
        raise TuneError(
            "these knobs are not in this controller, so nothing was written: "
            + ", ".join(missing)
            + " (the tuner patches the official starter's constants, not a rewritten controller)"
        )
    header = (
        f"// tuned by battle-coach-agent: profile {profile}\n"
        f"// moved: {', '.join(change['knob'] for change in changes)}\n"
    )
    return header + tuned, changes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    report = sub.add_parser("report", help="read a bot's public record and rank what to fix")
    report.add_argument("--bot", required=True, help="bot name on the ladder")
    report.add_argument("--matches", type=int, default=20, help="recent sets to read (default 20)")
    report.add_argument("--json", action="store_true", help="print JSON instead of markdown")

    tune_cmd = sub.add_parser("tune", help="write a tuned variant of a controller")
    tune_cmd.add_argument("--controller", required=True, help="controller.js to patch")
    tune_cmd.add_argument("--out", required=True, help="where to write the variant")
    tune_cmd.add_argument("--profile", default="balanced", choices=PROFILES)
    tune_cmd.add_argument(
        "--force",
        action="store_true",
        help="overwrite --out when it already exists (never the controller itself)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "report":
            report = diagnose(load_snapshot(args.bot, args.matches))
            if args.json:
                print(
                    json.dumps(
                        {
                            "bot": report.bot,
                            "version": report.version,
                            "rating": report.rating,
                            "record": report.record,
                            "findings": [finding.__dict__ for finding in report.findings],
                            "opponents": report.opponents,
                            "sets": report.sets,
                        },
                        indent=2,
                    )
                )
            else:
                print(render_markdown(report))
            return 0
        if same_file(args.controller, args.out):
            raise TuneError(
                "--out points at the controller itself (same file, symlink or hard link); "
                "write the variant somewhere else so the original survives"
            )
        if os.path.exists(args.out) and not args.force:
            raise TuneError(f"{args.out} already exists; pass --force to overwrite it")
        source = open(args.controller, encoding="utf-8").read()
        tuned, changes = tune(source, args.profile)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(tuned)
        for change in changes:
            print(f"moved {change['knob']} ({change['hits']} site): {change['why']}")
        print(f"wrote {args.out}; scrimmage it before uploading")
        return 0
    except (ApiError, TuneError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
