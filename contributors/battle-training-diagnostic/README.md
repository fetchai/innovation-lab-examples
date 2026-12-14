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

## 2b) How this differs from the neighbouring battle.training PRs

Several open PRs in this repo work on battle.training, and this one is deliberately not another copy of them. Each of them analyses (or builds) a **bot**; this tool also analyses the **arena itself** (see "Arena weaknesses" below), and it judges instead of building.

- **#882 — replay report.** A report of what happened in replays. This tool does not narrate replays: it maps five doctrine claims to numbers and gives each a verdict (SUPPORTED / REFUTED / INSUFFICIENT), scores three rival explanations against the same evidence, and ends with exactly one patch plus the test that would kill it. A replay report tells you what happened; this tells you whether your doctrine survived it.
- **#884 — export bot-version metrics as CSV.** A metrics export. This tool also exports CSV, but the CSV is the *verdicts* (claims, hypotheses, arena weaknesses), not raw metrics — it exists so two runs can be diffed to answer "did C2 stay REFUTED after my patch?", and the export is verified against the live report in the same run.
- **#885 — battle-coach-agent: read a bot's public record and write a tuned controller.** A coach that *writes a new controller*. This tool never writes a controller: it only judges the one that fought, and its single patch is labelled a hypothesis with a falsifier, not a finished controller. Judging and coaching are opposite jobs — one ends in a verdict, the other in code.
- **#814 — battle-training-ladder-analyst (read-only uAgent).** A uAgent that reads the open data API. This tool is not an agent and not a transport: zero dependencies, one Node file, no uAgent framework, no MCP. Its product is the diagnosis document, not an API reader you can query.
- **#880 — battle-training-controller-workbench.** A workbench for building/tuning controllers. Again a builder's tool. This one is for *after* the fight: it takes the public ladder record as given and asks which doctrine claims the numbers actually support — including the claims the data cannot check, which it labels INSUFFICIENT instead of guessing.
- **#886 (this PR) — the extra step none of the above takes:** an "Arena weaknesses" section that turns the same evidence discipline on the game itself — map-family imbalance measured in the simulator, hull blocking measured in the smoke test, and the public API's own observability gaps — plus `--compare`, which puts two bots side by side on the same evidence (rating, last-N record, kills by unit, C1–C5 verdicts). The others analyse bots; this one also analyses the arena the bots fight in.

## 3) Features

- Claims–evidence map — five doctrine claims (artillery damage, scout flank, tank bodyguard, city weakness, controller health), each with the numbers that support or refute it. A claim the data cannot check is labelled **INSUFFICIENT**, never quietly "supported".
- Tree of thoughts — three rival explanations for the weakest pattern, scored against the same evidence; the highest score leads, not the first idea.
- Worst-loss dissection — the single worst loss (largest negative score margin) isolated and walked through tick by tick, with a replay link.
- One patch, one falsifier — exactly one controller patch hypothesis, plus the single test that would kill it.
- Family split (optional) — the public API does not expose map family per match, so family win rates come from the arena's own local simulator (`local-test.mjs`), same seeds per family. When the simulator is not run, the section stays empty rather than guessed.
- `--csv` export — the same claims and hypotheses as a flat CSV (one row per claim, hypothesis, and map family), so two runs can be diffed in a spreadsheet to see whether a verdict changed after a patch.
- `--compare <botA> <botB>` — both bots diagnosed with the same pipeline, then tabulated side by side: ladder rating, last-N record, accuracy, damage ratio, kills by unit, and the C1–C5 verdicts of each bot. The report states plainly that this is not a head-to-head result — the two samples are different opponents on different days. Sample: `reports/compare-andrea-aka-striker-vs-reaper-oracle-2026-12-14.md` (andrea-aka-striker 54.5% vs reaper-oracle 53.8% over the last 20 sets each, while reaper-oracle leads on career rating 1254 vs 1133).
- Arena weaknesses — the same claims–evidence discipline turned on the game itself, not just the bot. Four weaknesses, each with a verdict and numbered evidence (see §8 for the live numbers): AW1 map-family imbalance from the simulator, AW2 hull blocking from the smoke test, AW3 the public API's observability gaps, AW4 hill dominance in recent set-end reasons. Anything unmeasurable is INSUFFICIENT, never asserted.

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

# Compare two bots side by side on the same evidence (ladder only)
node diagnose.mjs --compare andrea-aka-striker reaper-oracle --matches 20 --out ./reports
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

### Arena weaknesses (live run, 2026-12-14, `--matches 20` + `--local-test`, 32 games per family, same seeds)

- AW1 family imbalance: **SUPPORTED** — simulator: nature 62.5%, **city 34.4%**, bridge 50.0%. Spread 28.1 points for the same controller on the same seeds. (The 2026-12-13 run showed the same pattern at 16 games per family: nature 56.3%, city 31.3%.)
- AW2 hull blocking: **SUPPORTED** — upload smoke test `blocked_share`: nature 0%, city 2.3%, bridge 2.9% for andrea-aka-striker. (Note: higher blocked_share figures quoted for other bots do not apply here — these are this bot's own live profile numbers. In the compare run, reaper-oracle's smoke test showed city 5.7%, bridge 5.1%, nature 0%.)
- AW3 API gaps: **SUPPORTED** — the public API exposes no map family per match and no per-unit survival, so per-map and bodyguard analysis cannot be done from ladder data at all.
- AW4 hill dominance: **SUPPORTED** — 17 of the last 20 sets (85.0%) end with `hill_locked` on at least one side. In the compare run, reaper-oracle's last 20 sets showed the same pattern at 11 of 20 (55.0%).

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

- `diagnose.mjs` — the whole tool (778 lines): argument parsing, public-API fetch, claims–evidence map, hypothesis tournament, worst-loss dissection, reflection loop, family split, arena weaknesses, `--compare` tabulation, Markdown report, CSV export.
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
- `--compare` shows "?" for a bot's rank/rating → that bot's profile exposes no public ladder theater (its `theaters.armor` is empty). The last-N sets from the matches endpoint are still comparable; the "?" is honest, not a bug.

## 13) License

Apache License 2.0, same as the repository root `LICENSE`.
