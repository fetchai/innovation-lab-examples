# Bot vs Bot — andrea-aka-striker vs reaper-oracle

Fetched 2026-12-14T16:53:31.279Z (UTC) from the battle.training public API. No account key used. Both bots diagnosed with the same pipeline as `--bot`; this report only tabulates the two results side by side.

## Profile (public ladder)
| Metric | andrea-aka-striker | reaper-oracle |
|---|---|---|
| Rank | 456 of 500 | 243 of 500 |
| Rating | 1133 ± 29 | 1254 ± 25 |
| Career W-L-D | 58-47-46 over 151 sets | 111-122-106 over 339 sets |
| Active version | v1 | v3-s3 |

## Last 20 sets each (ladder)
| Metric | andrea-aka-striker | reaper-oracle |
|---|---|---|
| Record | 6W-5L-9D | 7W-6L-7D |
| Win rate (draws excluded) | 54.5% | 53.8% |
| Avg score margin | -7889.8 | 3536.5 |
| Accuracy | 49.8% (321/644) | 60.2% (716/1189) |
| Damage dealt / taken | 13662 / 8130 (ratio 1.7) | 13142 / 14845 (ratio 0.9) |
| Units lost per set (us / enemy) | 2.8 / 3.9 | 5.3 / 3.9 |
| Kills by unit | artillery 50, mbt 28, scout 0 | artillery 0, mbt 69, scout 8 |

## Claims–evidence verdicts, side by side
| Claim | andrea-aka-striker | reaper-oracle |
|---|---|---|
| C1: Artillery is the squad's main damage dealer (Overwatch doctrine). | **SUPPORTED** | **REFUTED** |
| C2: The scout's flank run creates the kills (scout spots / distracts, others finish). | **REFUTED** | **REFUTED** |
| C3: The tank bodyguards the artillery, so the artillery survives to late game. | **INSUFFICIENT** | **INSUFFICIENT** |
| C4: City maps are this bot's weakness. | **INSUFFICIENT** | **INSUFFICIENT** |
| C5: The controller is healthy: no timeouts, no exceptions, no idle ticks. | **SUPPORTED** | **SUPPORTED** |

## Arena weaknesses, side by side
| Weakness | andrea-aka-striker | reaper-oracle |
|---|---|---|
| AW1: Map families are not balanced: the same controller wins far more on some maps than others. | **INSUFFICIENT** — No family split run — pass --local-test <controller.js> to measure per-family win rates from the official simulator. | **INSUFFICIENT** — No family split run — pass --local-test <controller.js> to measure per-family win rates from the official simulator. |
| AW2: Hulls get blocked by buildings on city and bridge maps, almost never on nature. | **SUPPORTED** — Upload smoke test blocked_share: nature 0%, city 2.3%, bridge 2.9%. Worst family 2.9% vs nature 0%. | **SUPPORTED** — Upload smoke test blocked_share: nature 0%, city 5.7%, bridge 5.1%. Worst family 5.7% vs nature 0%. |
| AW3: The public API does not expose map family per match, so per-map analysis is impossible from ladder data alone. | **SUPPORTED** — GET /api/matches?bot=<bot> returns no map family field; GET /api/matches/<id> likewise. Family evidence must come from the local simulator instead. Per-unit survival is likewise not exposed (unitsLost is a total), so bodyguard claims cannot be checked from ladder data either. | **SUPPORTED** — GET /api/matches?bot=<bot> returns no map family field; GET /api/matches/<id> likewise. Family evidence must come from the local simulator instead. Per-unit survival is likewise not exposed (unitsLost is a total), so bodyguard claims cannot be checked from ladder data either. |
| AW4: Most recent sets are decided by hill control, not by eliminating the enemy. | **SUPPORTED** — Set-end reasons in the last 20 sets: 17 of 20 (85.0%) end with hill_locked on at least one side. | **SUPPORTED** — Set-end reasons in the last 20 sets: 11 of 20 (55.0%) end with hill_locked on at least one side. |

## Who leads, and on what
- reaper-oracle leads on ladder rating (1254 vs 1133).
- andrea-aka-striker leads on last-20-sets win rate (54.5% vs 53.8%).
- Note: the two samples are the last N sets of DIFFERENT opponents on DIFFERENT days. A lead here is a description of the two records, not a head-to-head result — the bots may never have fought each other.

---
Method: claims-evidence-map · tree-of-thoughts · systematic-debugging · reflection-and-self-critique-loops · elite-agent-methods. Data: battle.training public API, CC BY 4.0, retrieved 2026-12-14T16:53:31.279Z. Map family per ladder match: UNKNOWN by API design.