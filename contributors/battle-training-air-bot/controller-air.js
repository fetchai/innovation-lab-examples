// battle.training Air theater controller: a jet squad that hunts aircraft and bombs ground targets.
//
// v2 changes (from the v1 loss data, 6 seeds x 8 house squads):
//   - wingman separation 900 m -> 1400 m (collisions were the top loss cause)
//   - flares throttled to one per 60 ticks and only for a threat < 3000 m
//     (every-tick flares wasted the stock and decoyed our own heat missiles)
//   - heat locks only from behind the target (head-on locks never tone)
//   - no gun-chasing a bomber from behind (its tail gun was the top loss
//     cause vs hauler); hold a standoff and use missiles instead
//// Squad: one Anvil bomber, one Warden heavy fighter, one Kestrel dogfighter
// (draft cost 4 + 4 + 3 = 11 of a 13 budget). Roles:
//   - Anvil: climbs above the flak ceiling, predicts each bomb's impact point
//     (drag + gravity + an estimated wind) and releases over enemy ground targets.
//   - Warden / Kestrel: hunt enemy aircraft — radar missiles at range, heat
//     missiles from behind, the gun up close — and break + flare when a missile
//     comes in. Bombers are priority targets: an enemy Anvil is worth chasing
//     before it reaches your ground targets.
//
// Everything is read from h.rules at hello(): no rule number is hard-coded,
// so the controller survives the prototype rules changing. No randomness:
// the same tick always produces the same orders. Tested locally with the
// arena's own simulator: `node air-test.mjs controller-air.js`
// (see https://api.battle.training/docs/controller-api-air.md).
//
// This file is the controller shipped with the battle-training-air-bot
// example (fetchai/innovation-lab-examples, contributors/). It is a
// from-scratch controller written for this example: the flight model
// (roll + pull steering, missile lock holds, bomb ballistics, flak) is the
// arena's published physics, and the tactics below are this bot's own.

const FP = 65536, M = 10 / FP, ANG_FULL = 4096, G = 9.81;
let rules, heights, cells, cell, heightUnit, sizeM;

// ---- vector helpers (metres, plain floats) ----
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = a => Math.hypot(a[0], a[1], a[2]);
const norm = a => { const l = len(a); return l > 1e-9 ? mul(a, 1 / l) : [1, 0, 0]; };
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const pos = u => [u.x * M, u.y * M, u.alt * M];
const vel = u => [u.vel[0] / FP, u.vel[1] / FP, u.vel[2] / FP];

// terrain altitude in metres under a point given in metres (nearest lattice point)
function ground(x, y) {
  const i = clamp(Math.round(x / M / cell), 0, cells - 1), j = clamp(Math.round(y / M / cell), 0, cells - 1);
  return heights[j * cells + i] * heightUnit * M;
}

// roll and pull that turn the flight path towards `dir`, capped at maxG.
// The turn rate ramps with the angle so small corrections stay gentle and
// big turns use the wing; the pull never asks for more than the wing or the
// pilot can hold (past ~5.5 g the pilot strains and then blacks out).
function steer(u, dir, maxG) {
  const f = mul(u.fwd, 1 / FP), up = mul(u.up, 1 / FP), d = norm(dir);
  const c = clamp(dot(d, f), -1, 1), ang = Math.acos(c);
  const e = sub(d, mul(f, c));
  const level = sub([0, 0, 1], mul(f, f[2])); // the lift that carries the weight
  const turn = Math.min(maxG, ang * 14 * Math.min(1, ang / 0.06));
  const L = len(e) > 1e-6 ? add(mul(norm(e), turn), level) : level;
  const want = norm(L), right = cross(up, f);
  const phi = Math.atan2(dot(want, right), dot(want, up));
  const wing = u.gAvailable / FP * 0.96;
  const body = u.strain / FP > 0.55 ? 5 : 99; // ease off before the pilot greys out
  const pull = Math.min(Math.abs(phi) < 1.1 ? len(L) * Math.cos(phi) : 0.3, maxG, wing, body);
  return { roll: Math.round(clamp(phi * 2.5, -1, 1) * FP), pull: Math.round(pull * FP) };
}

// A direction to fly when the ground, the arena edge or a pull-out demands it,
// or null when the aircraft is safe. Looks ten seconds ahead along the
// velocity: if the clearance drops below the pull-out margin, climb hard.
function safety(u) {
  const p = pos(u), v = vel(u), sp = u.speed / FP;
  let worst = Infinity;
  for (let t = 0; t <= 10; t++) {
    const q = add(p, mul(v, t));
    worst = Math.min(worst, p[2] + Math.min(0, v[2]) * t - ground(q[0], q[1]));
  }
  const nAvail = Math.min(u.gAvailable / FP, rules.craft[u.kind].gMax / FP);
  const pullout = v[2] < 0 ? v[2] * v[2] / (2 * G * Math.max(0.5, nAvail * 0.6 - 1)) : 0;
  if (worst < 350 + pullout + sp * 0.8)
    return norm([v[0], v[1], Math.max(sp * 0.9, 60)]);
  const edge = 2500 + sp * 6;
  const out = p[0] < edge || p[1] < edge || p[0] > sizeM - edge || p[1] > sizeM - edge;
  if (out) {
    const toC = norm([sizeM / 2 - p[0], sizeM / 2 - p[1], 0]);
    if (dot(norm([v[0], v[1], 0]), toC) < 0.5) return toC;
  }
  return null;
}

function throttleFor(u, want, allowBoost) {
  const sp = u.speed / FP;
  const reserve = u.fuel > rules.craft[u.kind].fuel * 0.2;
  if (sp < want - 25 && allowBoost && reserve) return { throttle: FP, boost: true };
  if (sp < want) return { throttle: FP, boost: false };
  return { throttle: Math.round(FP * clamp(1 - (sp - want) / 60, 0.2, 1)), boost: false };
}

// One order for a unit. Safety overrides the requested direction (and drops
// any weapon order while recovering); wingmen closer than 900 m are pushed
// apart so the squad never collides with itself.
function order(u, dir, maxG, speed, boost, extra, friends) {
  const safe = safety(u);
  if (u.kind !== undefined) {
    for (const fr of friends) {
      if (fr.id === u.id || !fr.alive) continue;
      const away = sub(pos(u), pos(fr)), d = len(away);
      // Wingmen are pushed apart below 1400 m: at 250 m/s a 900 m bubble
      // was not enough and collisions were the single biggest loss cause.
      if (d < 1400)
        dir = norm(add(norm(dir), mul(d > 1 ? norm(away) : [0, 0, u.id > fr.id ? 1 : -1], (1 - d / 1400) * 2.5)));
    }
  }
  const s = steer(u, safe ?? dir, safe ? rules.craft[u.kind].gMax / FP : maxG);
  const t = throttleFor(u, safe ? Math.max(speed, 220) : speed, boost || !!safe);
  const o = { id: u.id, roll: s.roll, pull: s.pull, throttle: t.throttle, boost: t.boost, ...(extra || {}) };
  if (safe) { delete o.fire; delete o.launch; }
  return o;
}

// Circle a point at a radius, stacked by unit id so wingmen never share a lane.
function orbit(u, c, radius, speed, friends) {
  const p = pos(u), to = sub([c[0], c[1], c[2] + (u.id % 3 - 1) * 350], p), dh = Math.hypot(to[0], to[1]);
  let dir;
  if (dh > radius) dir = norm([to[0], to[1], clamp(to[2], -dh * 0.25, dh * 0.25)]);
  else dir = norm([-to[1] / Math.max(dh, 1), to[0] / Math.max(dh, 1), clamp(to[2] / 2000, -0.2, 0.2)]);
  return order(u, dir, 4, speed, false, {}, friends);
}

function patrol(u, o, friends) {
  const own = o.targets.filter(t => t.side === o.side && t.hp > 0);
  if (!own.length) return orbit(u, [sizeM / 2, sizeM / 2, 5500], 2500, 210, friends);
  let cx = 0, cy = 0;
  for (const t of own) { cx += t.x * M; cy += t.y * M; }
  return orbit(u, [cx / own.length, cy / own.length, 5500], 3000, 210, friends);
}

// ---- contact tracking: every enemy seen, with an estimated velocity ----
// Radar contacts carry velocity; eye-only contacts get it from position
// deltas, smoothed. Entries older than 10 s are dropped: a stale track is
// worse than no track when aiming a missile.
const tracks = new Map();
function updateTracks(o) {
  for (const c of o.contacts) {
    const p = [c.x * M, c.y * M, c.alt * M], prev = tracks.get(c.id);
    let v = prev ? prev.v : [0, 0, 0];
    if (c.vel) v = [c.vel[0] / FP, c.vel[1] / FP, c.vel[2] / FP];
    else if (prev && o.tick > prev.tick && o.tick - prev.tick < 10) {
      const raw = mul(sub(p, prev.p), 20 / (o.tick - prev.tick));
      v = add(mul(prev.v, 0.6), mul(raw, 0.4));
    }
    tracks.set(c.id, { p, v, tick: o.tick, kind: c.kind, radar: c.radar });
  }
  for (const [id, t] of tracks) if (o.tick - t.tick >= 200) tracks.delete(id);
}

// ---- wind: never reported, but measurable ----
// The difference between how far an aircraft actually moved and how far its
// air velocity says it should have moved is the wind where it is. Smoothed,
// per unit, it is what makes the bomb fall where the bomber expects.
const lastPos = new Map(), windEst = new Map();
function updateWind(u) {
  const p = pos(u), before = lastPos.get(u.id);
  if (before) {
    const w = [(p[0] - before[0]) * 20 - u.vel[0] / FP, (p[1] - before[1]) * 20 - u.vel[1] / FP];
    const old = windEst.get(u.id);
    windEst.set(u.id, old ? [old[0] * 0.9 + w[0] * 0.1, old[1] * 0.9 + w[1] * 0.1] : w);
  }
  lastPos.set(u.id, p);
}

// Simulate a bomb released now: gravity, drag along its path, and the wind
// of every layer it falls through. Returns where it would hit the ground.
function bombFall(u, wind, floor) {
  let p = pos(u), v = vel(u);
  const cd = rules.bomb.cd / FP;
  for (let i = 0; i < 1600 && p[2] > floor; i++) {
    const sp = len(v), q = Math.exp(-p[2] / 8500) * Math.pow(sp / 100, 2), dec = G / 20 * cd * q;
    if (sp > 1e-6) v = sub(v, mul(v, dec / sp));
    v[2] -= G / 20;
    p = [p[0] + (v[0] + wind[0]) / 20, p[1] + (v[1] + wind[1]) / 20, p[2] + v[2] / 20];
  }
  return p;
}

// ---- the bomber: one pass per target, from above the flak ----
function bomber(u, o, nth, friends) {
  const foes = o.targets.filter(t => t.side !== o.side && t.hp > 0);
  if (!foes.length || u.bombs <= 0) return null;
  const p = pos(u);
  foes.sort((a, b) => Math.hypot(a.x * M - p[0], a.y * M - p[1]) - Math.hypot(b.x * M - p[0], b.y * M - p[1]));
  const t = foes[Math.min(nth, foes.length - 1)];
  const T = [t.x * M, t.y * M, t.alt * M];
  const wind = windEst.get(u.id) ?? [0, 0];
  const I = bombFall(u, wind, T[2]);
  const vh = norm([u.vel[0], u.vel[1], 0]);
  const thrown = sub(I, p), along = dot(thrown, vh);
  const lateral = [thrown[0] - vh[0] * along, thrown[1] - vh[1] * along, 0];
  const aim = [T[0] - lateral[0], T[1] - lateral[1], 0]; // steer so the fall lands on the target
  const e = [T[0] - I[0], T[1] - I[1], 0];
  const eAlong = dot(e, vh), eLat = Math.hypot(e[0] - vh[0] * eAlong, e[1] - vh[1] * eAlong);
  const want = T[2] + rules.flak.ceiling * M + 500; // above the flak, below the clouds of trouble
  const to = [aim[0] - p[0], aim[1] - p[1], 0], dh = Math.hypot(to[0], to[1]);
  const dir = norm([to[0] / Math.max(dh, 1), to[1] / Math.max(dh, 1), clamp((want - p[2]) / 1500, -0.3, 0.3)]);
  const extra = {};
  // Release the moment the predicted impact crosses the target: the blast
  // (60 m) then covers it. One bomb (120 damage) destroys one target (100 hp).
  if (eAlong <= 0 && eAlong > -120 && eLat < 70) extra.drop = true;
  return order(u, dir, 3.5, 215, false, extra, friends);
}

// ---- defence: a missile in the air, or a lock warning, comes first ----
// Flares are throttled: one per unit per 60 ticks, only for a close threat.
// Firing a flare every tick wastes the stock, and a flare in the air can
// decoy your own heat-seeking missile as easily as the enemy's.
const lastFlare = new Map();
function defend(u, o, friends) {
  const p = pos(u), f = [u.fwd[0] / FP, u.fwd[1] / FP, u.fwd[2] / FP];
  let near = null, nd = Infinity;
  for (const th of o.threats) {
    const d = len(sub([th.x * M, th.y * M, th.alt * M], p));
    if (d < nd) { nd = d; near = [th.x * M, th.y * M, th.alt * M]; }
  }
  if (near && nd < 3000) {
    // Break across the missile's path and drop a flare: a heat seeker follows
    // the brightest source in its cone, and the flare is brighter than you.
    const los = norm(sub(near, p));
    let across = norm(cross(los, [0, 0, 1]));
    if (dot(across, f) < 0) across = mul(across, -1);
    const dir = norm(add(across, [0, 0, u.alt * M - u.ground * M > 1500 ? -0.25 : 0.15]));
    const canFlare = u.flares > 0 && (o.tick - (lastFlare.get(u.id) ?? -1e9)) >= 60;
    if (canFlare) lastFlare.set(u.id, o.tick);
    const ord = order(u, dir, 9, 200, false, canFlare ? { flare: true } : {}, friends);
    ord.boost = false; ord.throttle = Math.round(FP * 0.35);
    return ord;
  }
  const w = o.warnings.filter(k => k.unit === u.id && k.level !== "search");
  if (w.length) {
    const hot = w.find(k => k.level === "missile") ?? w[0];
    const b = hot.bearing / ANG_FULL * Math.PI * 2;
    const off = hot.level === "missile" ? Math.PI / 2 : Math.PI / 3;
    const a1 = [Math.cos(b + off), Math.sin(b + off), 0], a2 = [Math.cos(b - off), Math.sin(b - off), 0];
    const pick = dot(a1, f) > dot(a2, f) ? a1 : a2;
    const agl = u.alt * M - u.ground * M;
    return order(u, norm(add(pick, [0, 0, agl > 2500 ? -0.2 : 0.05])), 7, 300, true, {}, friends);
  }
  return null;
}

// Aim the fixed gun: lead the target and drop the shells by their time of flight.
function gunAim(u, t) {
  const p = pos(u), v = vel(u);
  const rel = sub(t.p, p), rv = sub(t.v, v), muzzle = rules.gun.muzzle / FP;
  let tof = len(rel) / muzzle, aim = rel;
  for (let i = 0; i < 3; i++) {
    aim = add(add(rel, mul(rv, tof)), [0, 0, 0.5 * G * tof * tof]);
    tof = len(aim) / muzzle;
  }
  return { dir: norm(aim), tof, d: len(rel) };
}

// ---- the fight: missiles at range, the gun up close ----
function fight(u, o, t, id, opts, friends) {
  const p = pos(u), f = [u.fwd[0] / FP, u.fwd[1] / FP, u.fwd[2] / FP], spec = rules.craft[u.kind];
  const rel = sub(t.p, p), d = len(rel), los = norm(rel), off = Math.acos(clamp(dot(los, f), -1, 1));
  const extra = {};
  const inFlight = o.missiles.filter(m => m.target === id);
  const fresh = o.tick - t.tick < 3;
  // Heat tone is strongest from behind: a head-on lock attempt never tones
  // and only wastes positioning. `behind` is true when the target is flying
  // away from us (its velocity points along our line of sight to it).
  const tv = len(t.v), behind = tv > 10 && dot(mul(t.v, 1 / tv), los) > 0.2;
  // A lock in progress is held every tick: a single missed tick restarts it.
  // The engine refuses a launch whose conditions fail, so re-issuing is safe.
  if (u.lock && u.lock.target === id) {
    extra.launch = { weapon: u.lock.weapon, target: id };
  } else if (opts.radar && u.radar > 0 && fresh && t.radar && u.launchReady
    && inFlight.filter(m => m.weapon === "radar").length === 0
    && d < spec.radarRange * M * 0.7 && d > 3500 && off < 0.9) {
    extra.launch = { weapon: "radar", target: id };
  } else if (u.heat > 0 && fresh && behind && u.launchReady && inFlight.length === 0
    && d < 5500 && d > 600 && off < 0.45) {
    extra.launch = { weapon: "heat", target: id };
  }
  // A radar missile that has not gone active yet still needs our radar on
  // its target: stay offset to the side, nose on, until its own seeker takes over.
  const supporting = o.missiles.some(m => m.weapon === "radar" && m.target === id && !m.active);
  if (supporting && d > 5000) {
    const side = cross(los, [0, 0, 1]);
    const pick = u.id % 2 === 0 ? side : mul(side, -1);
    return order(u, norm(add(mul(los, 0.72), mul(norm(pick), 0.7))), 5, 280, false, extra, friends);
  }
  if (d < 1500) {
    // Never gun-chase a bomber from behind: its tail gun fires on its own
    // at an enemy close behind, and that was the top loss cause vs hauler.
    // Hold a 1800 m standoff and let the missiles do the work instead.
    if (t.kind === "anvil") {
      const away = norm(sub(p, t.p));
      return order(u, norm(add(away, [0, 0, 0.1])), 5, 250, false, extra, friends);
    }
    const g = gunAim(u, t);
    const offAim = Math.acos(clamp(dot(g.dir, f), -1, 1));
    if (u.ammo > 0 && fresh && offAim < Math.max(0.012, 14 / Math.max(d, 50))) extra.fire = true;
    const slow = u.speed / FP < 150;
    return order(u, g.dir, slow ? 3.5 : 9, 230, true, extra, friends);
  }
  const tgo = clamp(d / Math.max(u.speed / FP, 100), 0, 6);
  const lead = norm(add(rel, mul(t.v, tgo * 0.5)));
  const slow = u.speed / FP < 160;
  return order(u, lead, slow ? 3.5 : 8, d > 6000 ? 300 : 250, d > 2500, extra, friends);
}

globalThis.controller = {
  // One bomber, one heavy fighter, one dogfighter: 4 + 4 + 3 = 11 of 13.
  draft(h) { return ["anvil", "warden", "kestrel"]; },
  hello(h) {
    rules = h.rules; heights = h.map.heights; cells = h.map.cells;
    cell = rules.cell; heightUnit = rules.heightUnit; sizeM = rules.size * M;
    tracks.clear(); lastPos.clear(); windEst.clear(); lastFlare.clear();
  },
  tick(o) {
    updateTracks(o);
    const units = [], friends = o.units;
    let bombers = 0;
    for (const u of o.units) {
      if (!u.alive) continue;
      updateWind(u);
      if (u.kind === "anvil") {
        const d2 = defend(u, o, friends) ?? bomber(u, o, bombers++, friends) ?? patrol(u, o, friends);
        units.push(d2);
        continue;
      }
      const d = defend(u, o, friends);
      if (d) { units.push(d); continue; }
      // Nearest live contact, bombers first: kill their Anvil before it
      // reaches your ground targets. Positions are aged to the current tick.
      let best = null, bd = Infinity;
      for (const [id2, t2] of tracks) {
        const age = (o.tick - t2.tick) / 20;
        const d2 = len(sub(add(t2.p, mul(t2.v, age)), pos(u))) * (t2.kind === "anvil" ? 0.6 : 1);
        if (d2 < bd) { bd = d2; best = [id2, t2]; }
      }
      if (!best) { units.push(patrol(u, o, friends)); continue; }
      const [id, t] = best;
      const age = (o.tick - t.tick) / 20;
      const now = { ...t, p: add(t.p, mul(t.v, age)) };
      units.push(fight(u, o, now, id, { radar: u.kind === "warden" || u.kind === "lance" }, friends));
    }
    return { tick: o.tick, units };
  },
};
