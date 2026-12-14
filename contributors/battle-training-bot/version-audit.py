"""Export public battle.training bot-version metrics for a spreadsheet or CI."""
import argparse
import csv
import json
import re
import sys
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

API = "https://api.battle.training"
COLUMNS = (
    "bot", "version", "version_id", "active", "games", "wins", "losses",
    "draws", "rating", "rating_deviation", "timeouts", "exceptions", "idle_ticks",
)


def spreadsheet_text(value):
    """Keep public text fields from becoming spreadsheet formulas."""
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def rows(profile):
    """Preserve zero measurements and leave absent fields blank."""
    for version in profile["versions"]:
        health = version.get("health") or {}
        yield {
            "bot": spreadsheet_text(profile["name"]),
            "version": spreadsheet_text(version["label"]),
            "version_id": spreadsheet_text(version["id"]),
            **{name: version.get(name) for name in
               ("active", "games", "wins", "losses", "draws", "rating")},
            "rating_deviation": version.get("rd"),
            **{name: health.get(name) for name in
               ("timeouts", "exceptions", "idle_ticks")},
        }


def export(records, target):
    writer = csv.DictWriter(target, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)


def fetch_profile(bot):
    url = f"{API}/api/bots/{quote(bot, safe='')}"
    request = Request(url, headers={"User-Agent": "battle-training-version-audit/1.0"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bots", nargs="+", help="public bot names")
    args = parser.parse_args(argv)
    if any(not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", bot) for bot in args.bots):
        parser.error("bot names may contain letters, digits, hyphens and underscores")
    try:
        # Collect the reports before writing so a failed lookup yields no partial CSV.
        profiles = [fetch_profile(bot) for bot in dict.fromkeys(args.bots)]
        records = [row for profile in profiles for row in rows(profile)]
        export(records, sys.stdout)
    except (URLError, ValueError, KeyError, TypeError) as error:
        print(f"Version audit failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
