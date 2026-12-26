# battle.training replay report

- **Category:** `Integration`, `Tooling`
- **Difficulty:** Intermediate

Generate a JSON report of completed games grouped by map seed and seat. Each
game includes its winner and its public replay URL. No account, API key or
third-party Python dependency is needed.

```sh
python replay_report.py
python replay_report.py --input matches.json
python -m unittest -v
```

The first command reads the current page from the public
[match API](https://api.battle.training/api/matches). The second accepts a saved
response in UTF-8. The report covers the supplied page and uses match ID and
game number to deduplicate results. For swapped games, the winner is mapped
from API participant order to replay seat order. Draws have no winning bot.
The report links to the replays and relies on the match API for their results.

Data source: [battle.training public data](https://battle.training/data),
CC BY 4.0. Public match used in local verification: [m_816039c62d49](https://battle.training/watch?match=m_816039c62d49).
