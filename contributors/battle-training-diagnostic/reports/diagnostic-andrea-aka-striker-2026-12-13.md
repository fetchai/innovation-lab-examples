# Overwatch Diagnostic — andrea-aka-striker

Fetched 2026-12-13T10:47:52.584Z (UTC) from the battle.training public API. No account key used.
Profile: rank 483 of 500, rating 1119 ± 34, W-L-D 41-39-30 over 110 sets, active version v1.

## Last 20 sets (ladder)
- Record: 6W-9L-5D — win rate 40.0% (draws excluded)
- Average score margin: -6751.5 (positive = we outscore the opponent)
- Accuracy: 42.0% (327/779 hits) — damage dealt 13236, taken 8344, ratio 1.6
- Units lost per set: us 2.9, enemy 4.2
- Blocked orders per set: us 343, enemy 1358.7
- Set-end reasons: hill_locked+hill_locked ×15, eliminated+eliminated ×3, eliminated+hill_locked ×2
- Kills by our unit: mbt 40, artillery 44
- Best set: m_70be0c3da0cc vs peng-01 (margin +35956) — Worst set: m_7c430d9ad602 vs ridge-c7c5fd7e93-armor (margin -33386)

## Claims–evidence map (doctrine under test)
| Claim | Verdict | Evidence |
|---|---|---|
| C1: Artillery is the squad's main damage dealer (Overwatch doctrine). | **MIXED** | Artillery kills in last 20 sets: 44 of 84 total kills (52.4%). Damage ratio dealt/taken across last 20 sets: 1.6 (dealt 13236, taken 8344). |
| C2: The scout's flank run creates the kills (scout spots / distracts, others finish). | **REFUTED** | Scout kills in last 20 sets: 0 of 84. Enemy scouts killed by us: 24 — the mirror image, not our scout's survival. Our scout's own deaths are NOT exposed by the public match API (unitsLost is a total, not per-unit). |
| C3: The tank bodyguards the artillery, so the artillery survives to late game. | **INSUFFICIENT** | Units lost per set (us): 2.9; enemy units lost per set: 4.2. Per-unit survival is NOT exposed by the public match API — this claim cannot be checked from ladder data alone. |
| C4: City maps are this bot's weakness. | **SUPPORTED (simulator)** | Ladder: map family per match is NOT exposed by the public API — UNKNOWN from ladder data. Local simulator (see Family split below, when --local-test is used) is the only family-split evidence available. Upload smoke test: city blocked_share 2.3%, bridge 2.9%. Simulator, 16 games per family, same seeds: city 31.3% vs nature 56.3% vs bridge 50%; hulls blocked city 5.6% vs nature 0%. |
| C5: The controller is healthy: no timeouts, no exceptions, no idle ticks. | **SUPPORTED** | Live profile health: timeouts 0, exceptions 0, idle ticks 0. Last 20 sets: set-end reasons {"hill_locked+hill_locked":15,"eliminated+eliminated":3,"eliminated+hill_locked":2}. |

## Tree of thoughts — three rival explanations, scored
- **H1 (LEADS) — The scout dies first and the flank collapses.** — evidence score 0.7. Units lost per set: losses 3.7 vs wins 1.2. First blood (our kill) earliest tick: 210.
- **H2  — Artillery cannot get line of sight, so damage collapses in losses.** — evidence score 0.35. Accuracy in losses 44.5% vs wins 44.0%. Avg margin: losses -20154.8 vs wins 10483.8.
- **H3  — Hulls waste ticks blocked by buildings / corners.** — evidence score 0.3. Blocked orders per set: losses 303.7 vs wins 283.5. (Blocked counts come from the match stats; the public API does not say which unit was blocked.)

## Worst loss, dissected (systematic debugging)
- Match m_7c430d9ad602 vs ridge-c7c5fd7e93-armor: 5350 vs 38736, reason hill_locked+hill_locked, 8922 ticks.
- Accuracy 65.4%, dealt 661 / taken 488, units lost 3, blocked 99 (opponent 139).
- Our kills: artillery killed scout at tick 350 (game 1); artillery killed mbt at tick 777 (game 1); artillery killed apc at tick 1088 (game 1); mbt killed scout at tick 396 (game 2).
- Watch it: https://battle.training/watch?match=m_7c430d9ad602
- 1. Open the replay above and watch the first 600 ticks: which of our units moves first, and where does it stop?
- 2. Note the tick of the first unit we lose and the tick of the first kill we score — if the first loss comes before the first kill, the opening is the bug, not the endgame.
- 3. Compare blocked counts: if our blocked is far above the opponent's, the route — not the aim — is broken.
- 4. Only then propose a patch, and only for the step that the replay actually shows failing.

## Family split (local simulator — the evidence the API hides)
- nature: 9-7-0 over 16 games, win rate 56.3%, hulls blocked 0% of ticks.
- city: 5-11-0 over 16 games, win rate 31.3%, hulls blocked 5.6% of ticks.
- bridge: 8-8-0 over 16 games, win rate 50%, hulls blocked 2.6% of ticks.

## Reflection — one patch to test next (a hypothesis, not a fact)
- Leading hypothesis: H1 — The scout dies first and the flank collapses. (evidence score 0.7).
- Patch hypothesis: keep the scout within the MBT's firing arc until first contact; do not send it on a lone flank before tick 600.
- Falsifier: run the city family split below. If the scout still dies first on city maps, the patch is wrong and H3 (blocked hulls) is the real cause.
- General guard: never change the draft (artillery + MBT + drone + scout) in the same patch as the movement change — one variable at a time, or the test proves nothing.

---
Method: claims-evidence-map · tree-of-thoughts · systematic-debugging · reflection-and-self-critique-loops · elite-agent-methods (test-fix loop, evidence ledger). Data: battle.training public API, CC BY 4.0, retrieved 2026-12-13T10:47:52.584Z. Map family per ladder match: UNKNOWN by API design — see Family split.