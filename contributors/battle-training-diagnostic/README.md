# battle-training-diagnostic

A small tool that judges a battle.training bot after it has fought — it reads the bot's public ladder record and tells you which parts of your doctrine actually hold up, and which one to fix next.

## 1) Project Title

`battle-training-diagnostic`

A claims–evidence diagnostic for battle.training bots: every doctrine claim checked against the public ladder, three rival explanations scored, the worst loss dissected, one testable patch proposed — plus a `--csv` export so verdicts can be tracked across runs.

## 2) Overview

I run a bot on battle.training (andrea-aka-striker, "Overwatch" doctrine: artillery does the damage, a tank bodyguards it, a scout runs the flank). After 100+ ranked sets I kept asking the same question: is the doctrine working, or am I just losing the same way every time? The ladder page shows a rating, not an answer.

This tool answers it. It fetches only public data — the bot profile and recent matches from the battle.training public API — and turns it into a checkable diagnosis. No account key, no MCP, no bot created or uploaded. That is the deliberate difference from the neighbouring `contributors/battle-training-bot/`: that agent *builds and fights* a bot through the official MCP server; this tool *judges a bot that already fought*, from the outside, using only what anyone can read.

- **Category:** `diagnostics, battle.training, analysis`
- **Tech stack:** `Node.js 18+ (zero dependencies), battle.training public REST API`
- **Status:** `demo` (run live against the public API on 2026-12-13; see the sample report in `reports/`)

## 3) Features

- Claims–evidence map — five doctrine claims (artillery damage, scout flank, tank bodyguard, city weakness, controller health), each with the numbers that support or refute it. A claim the data cannot check is labelled **INSUFFICIENT**, never quietly "supported".
- Tree of thoughts — three rival explanations for the weakest pattern, scored against the same evidence; the highest score leads, not the first idea.
- Worst-loss dissection — the single worst loss (largest negative score margin) isolated and walked through tick by tick, with a replay link.
- One patch, one falsifier — exactly one controller patch hypothesis, plus the single test that would kill it.
- Family split (optional) — the public API does not expose map family per match, so family win rates come from the arena's own local simulator (`local-test.mjs`), same seeds per family. When the simulator is not run, the section stays empty rather than guessed.
- `--csv` export — the same claims and hypotheses as a flat CSV (one row per claim, hypothesis, and map family), so two runs can be diffed in a spreadsheet to see whether a verdict changed after a patch.

## 4) Prerequisites

- Node.js 18+
- No API key, no account, no Python packages. Internet access to `api.battle.training` (public endpoints only).
- Optional: a battle.training controller plus the arena SDK's `local-test.mjs`, only if you want the family split.

## 5) Installation

```
git clone <your-fork-url>
cd contributors/battle-training-diagnostic
node --check diagnose.mjs
```

Zero dependencies — there is nothing to install.

## 6) Environment Variables

None. This tool reads only public data and needs no key. There is a `.env.example` in this folder that says exactly that, so nobody goes looking for a secret to fill in.

## 7) Run the Agent

```
# Ladder evidence only (public API, no key)
node diagnose.mjs --bot andrea-aka-striker --matches 20

# Track verdicts across runs
node diagnose.mjs --bot andrea-aka-striker --matches 20 --csv ./reports/claims.csv

# Plus per-family win rates from the official local simulator.
# Point --local-test at your controller; local-test.mjs must sit next
# to it (it ships with the arena SDK).
node diagnose.mjs --bot andrea-aka-striker --matches 20 \
  --local-test ../controller.js --seeds 8 --out ./reports
```

`--out <dir>` also writes a dated Markdown report and the raw `evidence-<bot>-<date>.json`.

## 8) Expected Output

A Markdown report on stdout. For andrea-aka-striker, run live 2026-12-13 (full sample in `reports/diagnostic-andrea-aka-striker-2026-12-13.md`):

- Profile: rank 483 of 500, rating 1119 ± 34, W-L-D 41-39-30 over 110 sets.
- Last 20 sets: 6W-9L-5D, win rate 40%, average score margin -6,751, accuracy 42.0%, damage ratio 1.6.
- C1 artillery is the main damage dealer: **MIXED** — 44 of 84 kills (52.4%), the MBT scored 40.
- C2 the scout flank works: **REFUTED** — the scout scored **0 of 84 kills** in 20 sets.
- C3 the tank bodyguards the artillery: **INSUFFICIENT** — per-unit survival is not exposed by the public API.
- C4 city maps are our weakness: **SUPPORTED (simulator)** — same seeds, 16 games per family: nature 56.3%, **city 31.3%**, bridge 50.0%.
- C5 controller health: **SUPPORTED** — 0 timeouts, 0 exceptions, 0 idle ticks.
- Leading hypothesis (H1): the scout dies first and the flank collapses — units lost per set 3.7 in losses vs 1.2 in wins. H2 (artillery can't see) was killed by its own test: accuracy in losses 44.5% vs wins 44.0%.
- Patch to test: keep the scout inside the MBT's firing arc until first contact; no lone flank before tick 600.

With `--csv`, a 9-row CSV for a 5-set run (header + 5 claims + 3 hypotheses) — sample in `reports/claims-andrea-aka-striker-2026-12-13.csv`.

## 9) Demo

![Demo — running the diagnostic on andrea-aka-striker](./assets/demo.png)

## 10) Agent Profile

The bot this was built to diagnose: [andrea-aka-striker on battle.training](https://battle.training/bots/andrea-aka-striker)

## 11) Architecture

```
diagnose.mjs --(HTTPS, public REST, no key)--> https://api.battle.training/api
  GET /bots/<bot>            profile, rating, health
  GET /matches?bot=<bot>     recent set summaries
  GET /matches/<id>          per-match stats (bounded pool of 5)
  [--local-test]             node local-test.mjs <controller> per family
```

- `diagnose.mjs` — the whole tool (516 lines): argument parsing, public-API fetch, claims–evidence map, hypothesis tournament, worst-loss dissection, reflection loop, family split, Markdown report, CSV export.
- `METHODS.md` — which working methods the tool is built on (claims-evidence-map, tree-of-thoughts, systematic debugging, reflection loops) and why each one changes the output.
- `reports/` — a real sample report + raw evidence JSON + a sample CSV from the live run on 2026-12-13.
- `diagnose.yml` — weekly GitHub Actions run (diagnosis on push/weekly; adjust the `BOT` variable to your bot).
- `package.json` — `node --check` and example run scripts. No dependencies.

## 12) Troubleshooting

- `diagnose failed: GET ... -> HTTP 404` → check the bot name spelling; the bot must exist on the public ladder.
- `local-test.mjs not found` → the family split is skipped (reported, not faked). Put `local-test.mjs` next to your controller or in the working directory.
- `unknown argument` → run `node diagnose.mjs --help` for the full flag list.
- CSV looks empty → `--csv` writes one row per claim/hypothesis/family; a 5-set run gives 9 rows (header + 5 claims + 3 hypotheses).
- Numbers differ from the sample report → the ladder moves daily; re-run and diff the CSVs instead of comparing to a stale report.

## 13) License

Apache License 2.0, same as the repository root `LICENSE`.
