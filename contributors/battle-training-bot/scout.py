"""After a ranked run, use python scout.py house-starter --minimum 3 [--json].

Read-only Battle.training opponent analysis. No MCP credentials required.
Run python -m unittest test_scout from this directory for offline tests.
"""

import argparse
import concurrent.futures
import json
import re
import sys
import urllib.request

API = "https://api.battle.training/api"


def slug(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", name):
        raise ValueError("Invalid bot or match identifier")
    return name


def fetch(path):
    with urllib.request.urlopen(API + path, timeout=20) as response:
        raw = response.read(4000001)
        if len(raw) > 4000000:
            raise ValueError("Response too large")
        return json.loads(raw)


def analyze(bot, records, minimum=3):
    name = slug(bot["name"])
    (active,) = [v for v in bot["versions"] if v["active"]]
    version = active["label"]
    if records["bot"] != name or records["version"] != version:
        raise ValueError(
            "Version mismatch between snapshots. Retry after the next refresh."
        )
    if minimum < 1:
        raise ValueError("Minimum sample must be positive")
    rows = []
    for item in records["opponents"]:
        w, l, d = (item[k] for k in ("wins", "losses", "draws"))
        n = w + l + d
        if min(w, l, d) < 0 or n != item["games"]:
            raise ValueError("Invalid opponent totals")
        if n < minimum:
            continue
        # Four virtual draws temper small samples without changing raw statistics.
        rows.append(
            {
                "opponent": slug(item["bot"]),
                "games": n,
                "wins": w,
                "losses": l,
                "draws": d,
                "points_pct": round(100 * (w + d / 2) / n, 2),
                "adjusted_pct": round(100 * (w + d / 2 + 2) / (n + 4), 2),
            }
        )
    rows.sort(key=lambda r: (r["adjusted_pct"], -r["games"], r["opponent"]))
    losses = {}
    for match in sorted(bot["matches"], key=lambda m: m["created_at"], reverse=True):
        if match["status"] != "done" or match["ladder"] != "public":
            continue
        for side, other, index in (("a", "b", 0), ("b", "a", 1)):
            player = match[side]
            if (
                player["bot"] == name
                and player["version"] == version
                and match["winner"] == 1 - index
            ):
                mid = slug(match["id"])
                losses.setdefault(
                    match[other]["bot"], API + "/replays/" + mid + ".jsonl"
                )
    for row in rows:
        row["recent_loss"] = losses.get(row["opponent"])
    return {
        "bot": name,
        "version": version,
        "rating": active["rating"],
        "rd": active["rd"],
        "health": active.get("health"),
        "minimum": minimum,
        "matchups": rows,
    }


def report(name, minimum):
    path = "/bots/" + slug(name)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        return analyze(*pool.map(fetch, [path, path + "/opponents"]), minimum)


def markdown(data):
    name = data["bot"]
    lines = [
        f"## [{name}](https://battle.training/bots/{name})",
        f"Rating {data['rating']} · RD {data['rd']} · Minimum sample {data['minimum']}",
        "",
        "Opponent | W-L-D | Points | Adjusted | Recent losing set",
        "---|---:|---:|---:|---",
    ]
    for r in data["matchups"][:10]:
        link = "[Replay](" + r["recent_loss"] + ")" if r["recent_loss"] else "—"
        lines.append(
            "{opponent} | {wins}-{losses}-{draws} | {points_pct}% | {adjusted_pct}% | ".format(
                **r
            )
            + link
        )
    if not data["matchups"]:
        lines.extend(["", "No opponent meets the sample threshold."])
    lines.extend(
        [
            "",
            "Draws earn half a point. Adjusted scores include four virtual draws.",
            "Lower adjusted scores indicate opponents worth practicing against.",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("bot")
    p.add_argument("--minimum", type=int, default=3)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        data = report(args.bot, args.minimum)
        print(json.dumps(data, indent=2) if args.json else markdown(data))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Scout failed: {exc}")
