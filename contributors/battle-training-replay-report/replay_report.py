"""Summarize completed battle.training games using their public replay index."""

import argparse
import json
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.battle.training/api/matches"


def summarize(matches):
    by_map = Counter()
    by_seat = Counter()
    seen = set()
    games = []
    for match in matches:
        if match["status"] != "done":
            continue
        for game in match["games"]:
            key = (match["id"], game["g"])
            if key in seen:
                continue
            seen.add(key)
            winner = game["winner"]
            if winner not in (None, 0, 1):
                raise ValueError(f"Unexpected winner in {key}: {winner}")
            # The API gives winner in a/b order, even when the seats flip.
            seat = None if winner is None else winner ^ int(game["swap"])
            outcome = "draw" if seat is None else ("blue", "red")[seat]
            bot = None if winner is None else match[("a", "b")[winner]]["bot"]
            map_key = (match["ladder"], match["seed"])
            by_map[(*map_key, outcome)] += 1
            by_seat[outcome] += 1
            games.append({
                "match_id": key[0], "game": key[1], "ladder": map_key[0],
                "seed": map_key[1], "winner_seat": outcome, "winner_bot": bot,
                "replay_url": game["replay_url"],
            })
    maps = [
        {"ladder": ladder, "seed": seed, **{
            outcome: by_map[ladder, seed, outcome] for outcome in ("blue", "red", "draw")
        }}
        for ladder, seed in sorted({(ladder, seed) for ladder, seed, _ in by_map})
    ]
    return {
        "game_count": len(games), "by_seat": dict(by_seat), "by_map_seed": maps,
        "games": sorted(games, key=lambda game: (game["match_id"], game["game"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Saved response from the match API")
    args = parser.parse_args()
    try:
        if args.input:
            data = json.loads(args.input.read_text(encoding="utf-8"))
        else:
            with urlopen(Request(API, headers={"User-Agent": "ReplayReport/1.0"}), timeout=20) as response:
                data = json.load(response)
        print(json.dumps(summarize(data["matches"]), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Could not generate replay report: {error}\n")


if __name__ == "__main__":
    main()
