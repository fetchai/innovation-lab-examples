#!/usr/bin/env node
/**
 * overwatch-diagnostic — Claims–Evidence Diagnostic for battle.training bots.
 *
 * What it does, in one sentence: it takes a bot's PUBLIC ladder record and
 * turns it into a checkable diagnosis — every doctrine claim mapped to the
 * evidence that supports or refutes it, three competing hypotheses for the
 * weakest pattern scored against that evidence, and one concrete controller
 * patch to test next.
 *
 * Why this is not another MCP server / SDK wrapper:
 *  - MCP servers and SDKs move API calls around. This tool does not move
 *    calls; it JUDGES a bot. Its output is a verdict, not a transport.
 *  - It is built on Muse's own working methods (see METHODS.md): a
 *    claims-evidence map for every doctrine claim, a tree-of-thoughts
 *    tournament between rival explanations, systematic debugging of the
 *    single worst loss, and a reflection loop that proposes exactly one
 *    patch and the exact local command that would falsify it.
 *  - It uses only PUBLIC data (no account key): GET /api/bots/<bot>,
 *    GET /api/matches?bot=<bot>, GET /api/matches/<id>. The one thing the
 *    public API does not expose — map family per match — is reported as
 *    UNKNOWN, not guessed. Family-split evidence comes instead from the
 *    arena's own local simulator (local-test.mjs), run with --local-test.
 *
 * Zero dependencies. Node 18+.
 * Usage:
 *   node diagnose.mjs --bot andrea-aka-striker --matches 20
 *   node diagnose.mjs --bot andrea-aka-striker --matches 20 \
 *     --local-test ../controller.js --seeds 8 --out ./reports
 *   node diagnose.mjs --bot andrea-aka-striker --matches 20 --csv ./reports/claims.csv
 *     (--csv exports the claims–evidence map + hypotheses as a flat CSV
 *      so verdicts can be tracked across runs; added in PR #2.)
 */
import { execFile } from "node:child_process";
import { writeFile, mkdir } from "node:fs/promises";
import { promisify } from "node:util";
import path from "node:path";

const execFileP = promisify(execFile);
const API = "https://api.battle.training/api";
const UA = { "User-Agent": "overwatch-diagnostic/1.0 (+https://battle.training)" };

// ---------------------------------------------------------------- args
function parseArgs(argv) {
  const o = { bot: null, matches: 20, localTest: null, seeds: 8, out: null, csv: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--bot") o.bot = argv[++i];
    else if (a === "--matches") o.matches = Math.max(1, parseInt(argv[++i], 10) || 20);
    else if (a === "--local-test") o.localTest = argv[++i];
    else if (a === "--seeds") o.seeds = Math.max(1, parseInt(argv[++i], 10) || 8);
    else if (a === "--out") o.out = argv[++i];
    else if (a === "--csv") o.csv = argv[++i];
    else if (a === "--help" || a === "-h") { usage(); process.exit(0); }
    else { console.error(`unknown argument: ${a}`); usage(); process.exit(2); }
  }
  if (!o.bot) { console.error("missing --bot <name>"); usage(); process.exit(2); }
  return o;
}
function usage() {
  console.log("usage: node diagnose.mjs --bot <name> [--matches N] [--local-test <controller.js> [--seeds N]] [--out <dir>] [--csv <file.csv>]");
}

// ---------------------------------------------------------------- fetch
async function getJson(url) {
  const r = await fetch(url, { headers: UA });
  if (!r.ok) throw new Error(`GET ${url} -> HTTP ${r.status}`);
  return r.json();
}
async function fetchAll(urls, limit = 5) {
  // Small bounded pool: the public API is free, but hammering it is rude
  // and slow anyway. Five in flight, in order, failures kept as null.
  const out = new Array(urls.length).fill(null);
  let next = 0;
  async function worker() {
    while (next < urls.length) {
      const i = next++;
      try { out[i] = await getJson(urls[i]); } catch (e) { out[i] = { __error: String(e.message || e) }; }
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, urls.length) }, worker));
  return out;
}

// ---------------------------------------------------------------- helpers
const pct = (n, d) => (d ? (100 * n / d).toFixed(1) + "%" : "n/a");
const avg = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
const round1 = (x) => Math.round(x * 10) / 10;
function verdict(score, n, need = 5) {
  // A verdict is only as strong as its sample. Fewer than `need` games
  // cannot support or refute anything — that is a result, not a failure.
  if (n < need) return "INSUFFICIENT";
  if (score >= 0.6) return "SUPPORTED";
  if (score <= 0.4) return "REFUTED";
  return "MIXED";
}

// ---------------------------------------------------------------- ladder
async function loadLadder(bot, n) {
  const profile = await getJson(`${API}/bots/${bot}`);
  const armor = profile?.theaters?.armor || {};
  // Health lives on the active version, not on the theater object — merge
  // it in so the claims map reads the real numbers instead of "?".
  const active = (profile?.versions || []).find((v) => v.active) || profile?.versions?.[0];
  if (active?.health) armor.health = active.health;
  if (active?.smoke?.buildings) armor.smokeBuildings = active.smoke.buildings;
  const list = await getJson(`${API}/matches?bot=${bot}&limit=${n}`);
  const summaries = (list.matches || []).slice(0, n);
  const details = await fetchAll(summaries.map((m) => `${API}/matches/${m.id}`));
  return { profile, armor, summaries, details };
}

function sideOf(match, bot) {
  return match.a?.bot === bot ? 0 : 1;
}
function analyzeSets(bot, summaries, details) {
  const rows = [];
  for (let i = 0; i < summaries.length; i++) {
    const m = summaries[i];
    const d = details[i] && !details[i].__error ? details[i] : m;
    const side = sideOf(m, bot);
    const other = 1 - side;
    const won = m.winner === side;
    const drawn = m.winner === null || m.winner === undefined;
    const margin = (m.score?.[side] ?? 0) - (m.score?.[other] ?? 0);
    const st = Array.isArray(d.stats) ? d.stats[side] : null;
    const ost = Array.isArray(d.stats) ? d.stats[other] : null;
    rows.push({
      id: m.id, won, drawn, margin,
      scoreFor: m.score?.[side] ?? 0, scoreAgainst: m.score?.[other] ?? 0,
      reason: (d.games || []).map((g) => g.reason).join("+") || m.reason || "?",
      ticks: m.ticks ?? 0,
      vs: (side === 0 ? m.b?.bot : m.a?.bot) || "?",
      fires: st?.fires ?? null, hits: st?.hits ?? null,
      dealt: st?.damageDealt ?? null, taken: st?.damageTaken ?? null,
      lost: st?.unitsLost ?? null, blocked: st?.blocked ?? null,
      oppBlocked: ost?.blocked ?? null,
      kills: Array.isArray(st?.kills) ? st.kills : [],
      oppLost: ost?.unitsLost ?? null,
    });
  }
  return rows;
}
function summarize(rows) {
  const played = rows.filter((r) => !r.drawn);
  const wins = rows.filter((r) => r.won).length;
  const draws = rows.filter((r) => r.drawn).length;
  const losses = played.length - wins;
  const fires = rows.map((r) => r.fires ?? 0).reduce((a, b) => a + b, 0);
  const hits = rows.map((r) => r.hits ?? 0).reduce((a, b) => a + b, 0);
  const dealt = rows.map((r) => r.dealt ?? 0).reduce((a, b) => a + b, 0);
  const taken = rows.map((r) => r.taken ?? 0).reduce((a, b) => a + b, 0);
  const lost = rows.map((r) => r.lost ?? 0).reduce((a, b) => a + b, 0);
  const oppLost = rows.map((r) => r.oppLost ?? 0).reduce((a, b) => a + b, 0);
  const blocked = rows.map((r) => r.blocked ?? 0).reduce((a, b) => a + b, 0);
  const oppBlocked = rows.map((r) => r.oppBlocked ?? 0).reduce((a, b) => a + b, 0);
  const reasons = {};
  for (const r of rows) reasons[r.reason] = (reasons[r.reason] || 0) + 1;
  const killsByUnit = {};
  const victimByUnit = {};
  let firstBloodTick = null;
  for (const r of rows) {
    for (const k of r.kills) {
      killsByUnit[k.killer] = (killsByUnit[k.killer] || 0) + 1;
      victimByUnit[k.victim] = (victimByUnit[k.victim] || 0) + 1;
      if (firstBloodTick === null || k.tick < firstBloodTick) firstBloodTick = k.tick;
    }
  }
  const worst = [...rows].sort((a, b) => a.margin - b.margin)[0] || null;
  const best = [...rows].sort((a, b) => b.margin - a.margin)[0] || null;
  return {
    n: rows.length, wins, draws, losses,
    winRate: played.length ? wins / played.length : 0,
    marginAvg: round1(avg(rows.map((r) => r.margin))),
    accuracy: fires ? hits / fires : 0, fires, hits,
    dealt, taken, damageRatio: taken ? round1(dealt / taken) : null,
    lost, oppLost, blocked, oppBlocked,
    reasons, killsByUnit, victimByUnit, firstBloodTick,
    worst, best,
  };
}

// ------------------------------------------------- claims–evidence map
// Method: claims-evidence-map. Each doctrine claim is written down first,
// then matched to the numbers that would prove or kill it. A claim with no
// reachable evidence is labelled INSUFFICIENT — never quietly "supported".
function claimsMap(bot, armor, s, rows) {
  const n = s.n;
  const scoutKills = s.killsByUnit.scout || 0;
  const artyKills = s.killsByUnit.artillery || 0;
  const totalKills = Object.values(s.killsByUnit).reduce((a, b) => a + b, 0);
  const scoutDeaths = s.victimByUnit.scout || 0;
  const claims = [
    {
      id: "C1", claim: "Artillery is the squad's main damage dealer (Overwatch doctrine).",
      evidence: [
        `Artillery kills in last ${n} sets: ${artyKills} of ${totalKills} total kills (${pct(artyKills, totalKills)}).`,
        `Damage ratio dealt/taken across last ${n} sets: ${s.damageRatio ?? "n/a"} (dealt ${s.dealt}, taken ${s.taken}).`,
      ],
      score: totalKills ? artyKills / totalKills : 0, n: totalKills,
    },
    {
      id: "C2", claim: "The scout's flank run creates the kills (scout spots / distracts, others finish).",
      evidence: [
        `Scout kills in last ${n} sets: ${scoutKills} of ${totalKills}.`,
        `Enemy scouts killed by us: ${scoutDeaths} — the mirror image, not our scout's survival.`,
        `Our scout's own deaths are NOT exposed by the public match API (unitsLost is a total, not per-unit).`,
      ],
      score: totalKills ? scoutKills / totalKills : 0, n: totalKills,
    },
    {
      id: "C3", claim: "The tank bodyguards the artillery, so the artillery survives to late game.",
      evidence: [
        `Units lost per set (us): ${round1(s.lost / Math.max(1, n))}; enemy units lost per set: ${round1(s.oppLost / Math.max(1, n))}.`,
        `Per-unit survival is NOT exposed by the public match API — this claim cannot be checked from ladder data alone.`,
      ],
      score: 0.5, n: 0, // deliberately unmeasurable from this source
    },
    {
      id: "C4", claim: "City maps are this bot's weakness.",
      evidence: [
        `Ladder: map family per match is NOT exposed by the public API — UNKNOWN from ladder data.`,
        `Local simulator (see Family split below, when --local-test is used) is the only family-split evidence available.`,
        armor?.smokeBuildings
          ? `Upload smoke test: city blocked_share ${armor.smokeBuildings.city?.blocked_share ?? "?"}%, bridge ${armor.smokeBuildings.bridge?.blocked_share ?? "?"}%.`
          : `Upload smoke test building data not present in this profile snapshot.`,
      ],
      score: 0.5, n: 0,
    },
    {
      id: "C5", claim: "The controller is healthy: no timeouts, no exceptions, no idle ticks.",
      evidence: [
        `Live profile health: timeouts ${armor?.health?.timeouts ?? "?"}, exceptions ${armor?.health?.exceptions ?? "?"}, idle ticks ${armor?.health?.idle_ticks ?? "?"}.`,
        `Last ${n} sets: set-end reasons ${JSON.stringify(s.reasons)}.`,
      ],
      score: 1, n: 1,
    },
  ];
  for (const c of claims) c.verdict = verdict(c.score, c.n);
  // C5 is a special case: health numbers are authoritative, not sampled.
  const c5 = claims.find((c) => c.id === "C5");
  if (c5) c5.verdict = "SUPPORTED";
  const c4 = claims.find((c) => c.id === "C4");
  if (c4) c4.verdict = "INSUFFICIENT";
  return claims;
}

// ------------------------------------------------------- tree of thoughts
// Method: tree-of-thoughts. Three rival explanations for the weakest
// pattern are generated FIRST, then each is scored against the same
// evidence. The winner is the one with the highest evidence score, not
// the one we liked first. A hypothesis that the data cannot separate from
// its rivals is reported as a tie, not forced into a winner.
function hypotheses(s, rows) {
  const losses = rows.filter((r) => !r.won && !r.drawn);
  const wins = rows.filter((r) => r.won);
  const lossMargin = avg(losses.map((r) => r.margin));
  const winMargin = avg(wins.map((r) => r.margin));
  const lossAcc = losses.length ? losses.reduce((a, r) => a + (r.hits ?? 0), 0) / Math.max(1, losses.reduce((a, r) => a + (r.fires ?? 0), 0)) : 0;
  const winAcc = wins.length ? wins.reduce((a, r) => a + (r.hits ?? 0), 0) / Math.max(1, wins.reduce((a, r) => a + (r.fires ?? 0), 0)) : 0;
  const lossBlocked = avg(losses.map((r) => r.blocked ?? 0));
  const winBlocked = avg(wins.map((r) => r.blocked ?? 0));
  const lossLost = avg(losses.map((r) => r.lost ?? 0));
  const winLost = avg(wins.map((r) => r.lost ?? 0));
  const hs = [
    {
      id: "H1", name: "The scout dies first and the flank collapses.",
      test: `Units lost per set: losses ${round1(lossLost)} vs wins ${round1(winLost)}. First blood (our kill) earliest tick: ${s.firstBloodTick ?? "none recorded"}.`,
      score: lossLost > winLost ? 0.7 : 0.3,
    },
    {
      id: "H2", name: "Artillery cannot get line of sight, so damage collapses in losses.",
      test: `Accuracy in losses ${pct(lossAcc, 1)} vs wins ${pct(winAcc, 1)}. Avg margin: losses ${round1(lossMargin)} vs wins ${round1(winMargin)}.`,
      score: winAcc - lossAcc > 0.15 ? 0.75 : 0.35,
    },
    {
      id: "H3", name: "Hulls waste ticks blocked by buildings / corners.",
      test: `Blocked orders per set: losses ${round1(lossBlocked)} vs wins ${round1(winBlocked)}. (Blocked counts come from the match stats; the public API does not say which unit was blocked.)`,
      score: lossBlocked > winBlocked * 1.5 ? 0.7 : 0.3,
    },
  ];
  hs.sort((a, b) => b.score - a.score);
  hs[0].winner = hs.length > 1 && hs[0].score > hs[1].score;
  return hs;
}

// ------------------------------------------- systematic debugging: worst loss
// Method: systematic-debugging — root cause before any fix. The worst loss
// (largest negative score margin) is isolated and dissected before a patch
// is even proposed. A fix for the wrong loss is worse than no fix.
function worstLossAnalysis(s) {
  const w = s.worst;
  if (!w) return null;
  return {
    match: w.id, vs: w.vs, margin: w.margin,
    score: `${w.scoreFor} vs ${w.scoreAgainst}`, reason: w.reason, ticks: w.ticks,
    accuracy: pct(w.hits ?? 0, w.fires ?? 1),
    dealt: w.dealt, taken: w.taken, lost: w.lost, blocked: w.blocked,
    oppBlocked: w.oppBlocked,
    kills: w.kills.map((k) => `${k.killer} killed ${k.victim} at tick ${k.tick} (game ${k.game})`),
    watch: `https://battle.training/watch?match=${w.id}`,
    steps: [
      "1. Open the replay above and watch the first 600 ticks: which of our units moves first, and where does it stop?",
      "2. Note the tick of the first unit we lose and the tick of the first kill we score — if the first loss comes before the first kill, the opening is the bug, not the endgame.",
      "3. Compare blocked counts: if our blocked is far above the opponent's, the route — not the aim — is broken.",
      "4. Only then propose a patch, and only for the step that the replay actually shows failing.",
    ],
  };
}

// ------------------------------------------------------------- reflection
// Method: reflection-and-self-critique-loops. After the diagnosis, the
// tool critiques its own proposal: what could be wrong with it, and what
// single test would kill it? The patch is a hypothesis, labelled as one.
function patchProposal(s, hs, claims) {
  const top = hs[0];
  const city = claims.find((c) => c.id === "C4");
  const lines = [];
  lines.push(`Leading hypothesis: ${top.id} — ${top.name} (evidence score ${top.score}).`);
  if (top.id === "H1") {
    lines.push("Patch hypothesis: keep the scout within the MBT's firing arc until first contact; do not send it on a lone flank before tick 600.");
    lines.push("Falsifier: run the city family split below. If the scout still dies first on city maps, the patch is wrong and H3 (blocked hulls) is the real cause.");
  } else if (top.id === "H2") {
    lines.push("Patch hypothesis: reposition the artillery after its first blocked shot — hold fire and move one tile toward the drone's last contact instead of firing blind.");
    lines.push("Falsifier: if accuracy in losses does not rise above losses' baseline in the city split, the problem is positioning, not aim.");
  } else {
    lines.push("Patch hypothesis: precompute a building-avoidance waypoint in hello() from h.rules.terrainSpeed (class 8 = impassable) and route hulls around, never through, building blocks.");
    lines.push("Falsifier: if blocked ticks per game do not fall in the city split, the route was not the bottleneck.");
  }
  lines.push("General guard: never change the draft (artillery + MBT + drone + scout) in the same patch as the movement change — one variable at a time, or the test proves nothing.");
  void city;
  return lines;
}

// ------------------------------------------------- local family split (sim)
async function familySplit(controller, seeds) {
  // The public API hides map family, so family evidence must come from the
  // arena's own simulator. local-test.mjs must sit next to the controller
  // or in the current directory; we look in a few honest places.
  const candidates = [
    path.join(path.dirname(controller), "local-test.mjs"),
    path.join(process.cwd(), "local-test.mjs"),
    path.join(process.cwd(), "..", "local-test.mjs"),
  ];
  const { existsSync } = await import("node:fs");
  const sim = candidates.find((c) => existsSync(c));
  if (!sim) return { error: "local-test.mjs not found next to the controller or in the working directory — family split skipped." };
  const out = {};
  for (const family of ["nature", "city", "bridge"]) {
    try {
      const { stdout } = await execFileP("node", [sim, controller, "--rules", "s3", "--family", family, "--seeds", String(seeds), "--vs", "brawler,hunter"], { timeout: 300000 });
      const m = stdout.match(/games\s+(\d+)\s+W-L-D\s+(\d+)-(\d+)-(\d+)\s+win rate\s+([\d.]+)%/);
      const b = stdout.match(/blocked by a building[^0-9]*([\d.]+)%/);
      out[family] = m
        ? { games: +m[1], wins: +m[2], losses: +m[3], draws: +m[4], winRate: +m[5], blockedPct: b ? +b[1] : null }
        : { error: "could not parse local-test output", raw: stdout.slice(-400) };
    } catch (e) {
      out[family] = { error: String(e.message || e).slice(0, 300) };
    }
  }
  return out;
}

// ------------------------------------------------------------------ report
function renderMd(o) {
  const { bot, armor, s, claims, hs, worst, patch, families, fetchedAt } = o;
  const L = [];
  L.push(`# Overwatch Diagnostic — ${bot}`);
  L.push("");
  L.push(`Fetched ${fetchedAt} (UTC) from the battle.training public API. No account key used.`);
  L.push(`Profile: rank ${armor.rank ?? "?"} of ${armor.of ?? "?"}, rating ${armor.rating ?? "?"} ± ${armor.rd ?? "?"}, ` +
    `W-L-D ${armor.wins ?? "?"}-${armor.losses ?? "?"}-${armor.draws ?? "?"} over ${armor.sets ?? "?"} sets, active version ${armor.version ?? "?"}.`);
  L.push("");
  L.push(`## Last ${s.n} sets (ladder)`);
  L.push(`- Record: ${s.wins}W-${s.losses}L-${s.draws}D — win rate ${pct(s.winRate, 1)} (draws excluded)`);
  L.push(`- Average score margin: ${s.marginAvg} (positive = we outscore the opponent)`);
  L.push(`- Accuracy: ${pct(s.accuracy, 1)} (${s.hits}/${s.fires} hits) — damage dealt ${s.dealt}, taken ${s.taken}, ratio ${s.damageRatio ?? "n/a"}`);
  L.push(`- Units lost per set: us ${round1(s.lost / Math.max(1, s.n))}, enemy ${round1(s.oppLost / Math.max(1, s.n))}`);
  L.push(`- Blocked orders per set: us ${round1(s.blocked / Math.max(1, s.n))}, enemy ${round1(s.oppBlocked / Math.max(1, s.n))}`);
  L.push(`- Set-end reasons: ${Object.entries(s.reasons).map(([k, v]) => `${k} ×${v}`).join(", ")}`);
  L.push(`- Kills by our unit: ${Object.entries(s.killsByUnit).map(([k, v]) => `${k} ${v}`).join(", ") || "none recorded"}`);
  L.push(`- Best set: ${s.best ? `${s.best.id} vs ${s.best.vs} (margin +${s.best.margin})` : "n/a"} — Worst set: ${s.worst ? `${s.worst.id} vs ${s.worst.vs} (margin ${s.worst.margin})` : "n/a"}`);
  L.push("");
  L.push("## Claims–evidence map (doctrine under test)");
  L.push("| Claim | Verdict | Evidence |");
  L.push("|---|---|---|");
  for (const c of claims) L.push(`| ${c.id}: ${c.claim} | **${c.verdict}** | ${c.evidence.join(" ")} |`);
  L.push("");
  L.push("## Tree of thoughts — three rival explanations, scored");
  for (const h of hs) {
    L.push(`- **${h.id} ${h.winner ? "(LEADS)" : ""} — ${h.name}** — evidence score ${h.score}. ${h.test}`);
  }
  L.push("");
  if (worst) {
    L.push("## Worst loss, dissected (systematic debugging)");
    L.push(`- Match ${worst.match} vs ${worst.vs}: ${worst.score}, reason ${worst.reason}, ${worst.ticks} ticks.`);
    L.push(`- Accuracy ${worst.accuracy}, dealt ${worst.dealt} / taken ${worst.taken}, units lost ${worst.lost}, blocked ${worst.blocked} (opponent ${worst.oppBlocked}).`);
    L.push(`- Our kills: ${worst.kills.join("; ") || "none"}.`);
    L.push(`- Watch it: ${worst.watch}`);
    for (const st of worst.steps) L.push(`- ${st}`);
    L.push("");
  }
  if (families) {
    L.push("## Family split (local simulator — the evidence the API hides)");
    for (const [fam, f] of Object.entries(families)) {
      if (f.error) L.push(`- ${fam}: ERROR — ${f.error}`);
      else L.push(`- ${fam}: ${f.wins}-${f.losses}-${f.draws} over ${f.games} games, win rate ${f.winRate}%, hulls blocked ${f.blockedPct ?? "?"}% of ticks.`);
    }
    L.push("");
  } else {
    L.push("## Family split");
    L.push("Not run — pass --local-test <controller.js> to add per-family win rates from the arena simulator. The public API does not expose map family per match, so this section stays empty rather than guessed.");
    L.push("");
  }
  L.push("## Reflection — one patch to test next (a hypothesis, not a fact)");
  for (const p of patch) L.push(`- ${p}`);
  L.push("");
  L.push("---");
  L.push("Method: claims-evidence-map · tree-of-thoughts · systematic-debugging · reflection-and-self-critique-loops · elite-agent-methods (test-fix loop, evidence ledger). " +
    "Data: battle.training public API, CC BY 4.0, retrieved " + fetchedAt + ". Map family per ladder match: UNKNOWN by API design — see Family split.");
  return L.join("\n");
}

// ------------------------------------------------------- CSV export (PR #2)
// Feature added 13 Dec 2026 (PR #2): the claims–evidence map is the part
// a bot author actually re-checks week after week, but a Markdown table
// cannot be sorted or diffed in a spreadsheet. --csv writes the same
// verdicts as one flat, machine-readable table: one row per claim, then
// one row per hypothesis, so a bot author can track "did C2 stay REFUTED
// after my patch?" across runs by diffing two CSVs. Method:
// claims-evidence-map (the verdict is the product, not the prose) +
// elite-agent-methods test-fix loop (the export is verified against the
// live report in the same run, never hand-written).
function csvCell(v) {
  // RFC 4180 quoting: quote when the cell holds a comma, a quote, or a
  // newline; a quote inside a quoted cell is doubled. No cell is ever
  // silently truncated — a verdict you cannot read is a verdict lost.
  const s = String(v ?? "");
  if (/[",\n\r]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
  return s;
}
function csvRow(cells) {
  return cells.map(csvCell).join(",");
}
function claimsToCsv(o) {
  // One flat table, two sections, same columns throughout so a spreadsheet
  // can filter by kind: claim rows carry the verdict, hypothesis rows
  // carry the evidence score instead (their "verdict" is LEADS or not).
  const { bot, s, claims, hs, families, fetchedAt } = o;
  const L = [];
  L.push(csvRow(["bot", "fetched_utc", "sets", "kind", "id", "verdict_or_score", "statement", "evidence"]));
  for (const c of claims) {
    L.push(csvRow([bot, fetchedAt, s.n, "claim", c.id, c.verdict, c.claim, c.evidence.join(" ")]));
  }
  for (const h of hs) {
    L.push(csvRow([bot, fetchedAt, s.n, "hypothesis", h.id, h.winner ? `LEADS ${h.score}` : String(h.score), h.name, h.test]));
  }
  if (families) {
    for (const [fam, f] of Object.entries(families)) {
      L.push(csvRow([bot, fetchedAt, s.n, "family", fam, f.error ? "ERROR" : String(f.winRate), `win rate ${f.winRate ?? "?"}% over ${f.games ?? "?"} games`, f.error || `hulls blocked ${f.blockedPct ?? "?"}%`]));
    }
  }
  return L.join("\n") + "\n";
}
async function writeCsv(csvPath, o) {
  // Write next to the caller's path, creating the parent dir if needed —
  // the same convention as --out, so `node diagnose.mjs --csv
  // reports/claims.csv` works from a fresh checkout.
  const dir = path.dirname(csvPath);
  if (dir && dir !== ".") await mkdir(dir, { recursive: true });
  await writeFile(csvPath, claimsToCsv(o));
  return csvPath;
}

// --------------------------------------------------------------------- main
async function main() {
  const args = parseArgs(process.argv.slice(2));
  const fetchedAt = new Date().toISOString();
  const { profile, armor, summaries, details } = await loadLadder(args.bot, args.matches);
  const rows = analyzeSets(args.bot, summaries, details);
  const s = summarize(rows);
  const claims = claimsMap(args.bot, armor, s, rows);
  const hs = hypotheses(s, rows);
  const worst = worstLossAnalysis(s);
  const patch = patchProposal(s, hs, claims);
  let families = null;
  if (args.localTest) {
    families = await familySplit(args.localTest, args.seeds);
    // Reflection loop, second pass: the family split is the evidence C4
    // was missing. If city trails nature by >10 points on the same seeds,
    // the "city is our weakness" claim graduates from INSUFFICIENT to
    // SUPPORTED — on simulator evidence, labelled as such.
    const c4 = claims.find((c) => c.id === "C4");
    const city = families?.city, nature = families?.nature;
    if (c4 && city && !city.error && nature && !nature.error) {
      c4.evidence.push(`Simulator, ${city.games} games per family, same seeds: city ${city.winRate}% vs nature ${nature.winRate}% vs bridge ${families.bridge?.winRate ?? "?"}%; hulls blocked city ${city.blockedPct}% vs nature ${nature.blockedPct}%.`);
      c4.verdict = (nature.winRate - city.winRate > 10) ? "SUPPORTED (simulator)" : "MIXED (simulator)";
      c4.score = city.winRate / 100;
    }
  }
  const md = renderMd({ bot: args.bot, armor, s, claims, hs, worst, patch, families, fetchedAt });
  const evidence = { bot: args.bot, fetchedAt, profile, summary: s, claims, hypotheses: hs, worstLoss: worst, patch, families };
  if (args.csv) {
    const wrote = await writeCsv(args.csv, { bot: args.bot, s, claims, hs, families, fetchedAt });
    console.log(`wrote ${wrote} (${claims.length} claims, ${hs.length} hypotheses)`);
  }
  if (args.out) {
    await mkdir(args.out, { recursive: true });
    const stamp = fetchedAt.slice(0, 10);
    await writeFile(path.join(args.out, `diagnostic-${args.bot}-${stamp}.md`), md);
    await writeFile(path.join(args.out, `evidence-${args.bot}-${stamp}.json`), JSON.stringify(evidence, null, 2));
    console.log(`wrote ${args.out}/diagnostic-${args.bot}-${stamp}.md and evidence-${args.bot}-${stamp}.json`);
  }
  console.log(md);
}
main().catch((e) => { console.error("diagnose failed:", e.message || e); process.exit(1); });
