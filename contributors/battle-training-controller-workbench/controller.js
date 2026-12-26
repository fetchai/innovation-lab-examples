// battle-training workbench controller — "focus fire + pathfinding" (Armor, Season 3 rules s3)
//
// A genuinely different controller from the official starter (which also drafts
// 2x MBT + 2x scout). Same squad, better decisions:
//
//   * BFS pathfinding. The starter steers straight at its goal and slides along
//     whatever it hits; on river maps that wedges the whole squad against the
//     bank for the rest of the game (the starter scores 0 on seed 8919, side 0,
//     and so did our first version). This controller builds a distance field
//     from every objective in hello() — 4-connected, matching the engine's
//     corner rule — and follows the gradient downhill, so it always finds the
//     ford or the bridge. Objective choice uses path length, not straight-line
//     distance, so a far-looking objective behind a river is not preferred
//     over a nearer one with a road to it.
//   * Focus fire: every direct gun shoots the same enemy — the nearest
//     damage-dealer — so the squad wins the local damage trade instead of
//     plinking at a distant scout while enemy MBTs close in.
//   * Halt-to-fire, but only on a point: an MBT stops (zero move dispersion)
//     when it is standing on or next to an objective, or when the target is
//     close. Otherwise it keeps advancing and shoots on the move.
//   * Incoming dodge: a unit sidesteps an artillery shell that is about to
//     land on it.
//   * Centre discipline: the heavy centre (weight 4) only scores after
//     rules.objectives.centreOpensAt (tick 500 on Season 3; absent on
//     Season 2, where it scores from the start), so nobody walks there early
//     on Season 3.
//   * The scout hunts an enemy drone only when it is close by; otherwise it
//     takes objectives like everyone else.
//
// Passability is always read from h.rules.terrainSpeed[class] > 0, so
// buildings (terrain class 8) and any future impassable class are handled.

const FP = 65536;
const FULL = 4096;

let rules, map, side, hill, centreObj, centreOpensAt = 0;
let passGrid = null; // Uint8Array, 1 = a hull can enter the tile
let distFields = []; // per objective: Int32Array of BFS distances in tiles, -1 = unreachable
let lastSayTick = -1000;
let lastFocusId = -1;

function dist(ax, ay, bx, by) { return Math.hypot(bx - ax, by - ay); }
function angleTo(ax, ay, bx, by) { return Math.round((Math.atan2(by - ay, bx - ax) / (2 * Math.PI)) * FULL) & (FULL - 1); }
function angDiff(a, b) { let d = (b - a) & (FULL - 1); return d > FULL / 2 ? d - FULL : d; }
function tilePassable(tx, ty) {
  if (tx < 0 || ty < 0 || tx >= map.width || ty >= map.height) return false;
  return passGrid[ty * map.width + tx] === 1;
}
function passable(x, y) {
  return tilePassable(Math.floor(x / FP), Math.floor(y / FP));
}
// BFS distance field from one tile (4-connected, so corners are respected).
function bfsFrom(tx, ty) {
  const w = map.width, h = map.height, n = w * h;
  const distF = new Int32Array(n).fill(-1);
  const queue = new Int32Array(n);
  let head = 0, tail = 0;
  // the objective tile itself may be impassable ground; seed from its passable neighbours
  const seeds = [[tx, ty], [tx + 1, ty], [tx - 1, ty], [tx, ty + 1], [tx, ty - 1]];
  for (const [sx, sy] of seeds) {
    if (tilePassable(sx, sy) && distF[sy * w + sx] === -1) {
      distF[sy * w + sx] = 0;
      queue[tail++] = sy * w + sx;
    }
  }
  while (head < tail) {
    const cur = queue[head++];
    const cx = cur % w, cy = (cur / w) | 0, cd = distF[cur];
    const nb = [cur - 1, cur + 1, cur - w, cur + w];
    for (let i = 0; i < 4; i++) {
      const nx = i === 0 ? cx - 1 : i === 1 ? cx + 1 : cx;
      const ny = i === 2 ? cy - 1 : i === 3 ? cy + 1 : cy;
      if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue;
      const ni = nb[i];
      if (distF[ni] !== -1 || passGrid[ni] !== 1) continue;
      distF[ni] = cd + 1;
      queue[tail++] = ni;
    }
  }
  return distF;
}
// path length in tiles from a unit to an objective, or Infinity when unreachable
function pathDist(u, oi) {
  const f = distFields[oi];
  if (!f) return Infinity;
  const tx = Math.floor(u.x / FP), ty = Math.floor(u.y / FP);
  if (tx < 0 || ty < 0 || tx >= map.width || ty >= map.height) return Infinity;
  const d = f[ty * map.width + tx];
  return d < 0 ? Infinity : d;
}
// the objective worth driving to: highest weight per tile of PATH, skipping
// ones we already hold; the centre counts for nothing before it opens (tick 500)
function pickObjectiveIdx(objectives, u, tick) {
  let best = -1, score = -1;
  for (let i = 0; i < (objectives || []).length; i++) {
    const o = objectives[i];
    if (o.owner === side && o.state === "held") continue;
    let w = o.weight;
    if (o === centreObj && tick < centreOpensAt - 10) w = 0;
    if (w <= 0) continue;
    const pd = pathDist(u, i);
    if (pd === Infinity) continue;
    const s = w / (1 + pd);
    if (s > score) { score = s; best = i; }
  }
  return best;
}
// the next step towards an objective: the neighbouring tile with the lowest
// BFS distance (strictly downhill). Returns a point in Q16.16, or null.
function nextStep(u, oi) {
  const f = distFields[oi];
  if (!f) return null;
  const tx = Math.floor(u.x / FP), ty = Math.floor(u.y / FP);
  if (tx < 0 || ty < 0 || tx >= map.width || ty >= map.height) return null;
  const cur = f[ty * map.width + tx];
  if (cur <= 0) return null; // already there (or unreachable)
  let best = null, bestD = cur;
  const dirs = [[1, 0], [-1, 0], [0, 1], [0, -1]];
  for (const [dx, dy] of dirs) {
    const nx = tx + dx, ny = ty + dy;
    if (nx < 0 || ny < 0 || nx >= map.width || ny >= map.height) continue;
    const d = f[ny * map.width + nx];
    if (d >= 0 && d < bestD) { bestD = d; best = [nx, ny]; }
  }
  if (!best) return null;
  return [(best[0] + 0.5) * FP, (best[1] + 0.5) * FP];
}
// steer towards a goal with simple obstacle avoidance; returns {steer, throttle}.
// A hull that is wedged against a building or a corner MUST get a reverse order:
// returning no order at all brakes it to a stop and it sits there for the rest
// of the match.
function moveOrder(u, spec, goal, speedFrac) {
  const order = {};
  if (!goal) return order;
  if (u.blocked) { order.throttle = -FP; order.steer = FP; return order; }
  let want = angleTo(u.x, u.y, goal[0], goal[1]);
  const offsets = [0, 341, -341, 683, -683, 1024, -1024, 2048];
  let ok = false;
  for (const off of offsets) {
    const a = (want + off) & (FULL - 1);
    const rad = (a / FULL) * 2 * Math.PI;
    if (passable(u.x + Math.cos(rad) * FP * 1.5, u.y + Math.sin(rad) * FP * 1.5)) { want = a; ok = true; break; }
  }
  if (!ok) { order.throttle = -FP; order.steer = FP; return order; }
  const d = angDiff(u.heading, want);
  order.steer = Math.max(-FP, Math.min(FP, Math.round((d / spec.turnRate) * FP)));
  order.throttle = Math.abs(d) > 512 ? Math.round(FP * 0.2) : Math.round(FP * (speedFrac || 1));
  return order;
}

globalThis.controller = {
  draft(h) {
    const d = h.draft;
    if (!d) return undefined;
    const pick = ["mbt", "mbt", "scout", "scout"];
    const cost = pick.reduce((c, k) => c + (d.costs[k] ?? 99), 0);
    return cost <= d.budget && pick.every(k => d.roster.includes(k)) ? pick : undefined;
  },

  hello(h) {
    rules = h.rules; map = h.map; side = h.side;
    centreOpensAt = (rules.objectives && rules.objectives.centreOpensAt) || 0;
    hill = [Math.floor(map.width / 2) * FP + FP / 2, Math.floor(map.height / 2) * FP + FP / 2];
    centreObj = null;
    let best = Infinity;
    for (const o of h.objectives || []) {
      const d = dist(o.x, o.y, hill[0], hill[1]);
      if (d < best) { best = d; centreObj = o; }
    }
    // passability grid + one BFS distance field per objective
    const n = map.width * map.height;
    passGrid = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      passGrid[i] = (rules.terrainSpeed[map.terrain[i]] ?? 0) > 0 ? 1 : 0;
    }
    distFields = [];
    for (const o of h.objectives || []) {
      distFields.push(bfsFrom(Math.floor(o.x / FP), Math.floor(o.y / FP)));
    }
  },

  tick(o) {
    const tick = o.tick;
    const seen = o.contacts.slice();

    // --- focus target: the nearest enemy damage-dealer. Lowest-hp targeting
    // loses mirror matches: it makes the squad shoot a distant scout while
    // the enemy MBTs close in and focus our tanks. Nearest first, and prefer
    // big guns over scouts when the distance is close. ---
    let focus = null, focusScore = Infinity;
    const mbt = o.units.find(u => u.alive && u.kind === "mbt");
    const anchor = mbt || o.units.find(u => u.alive) || { x: hill[0], y: hill[1] };
    for (const c of seen) {
      if (c.kind === "drone") continue; // drones are not worth direct fire focus
      const dTiles = dist(anchor.x, anchor.y, c.x, c.y) / FP;
      const bigGun = (c.kind === "mbt" || c.kind === "artillery" || c.kind === "missile") ? 0 : 6;
      const s = dTiles + bigGun;
      if (s < focusScore) { focusScore = s; focus = c; }
    }

    // --- incoming artillery: which of my units must move? ---
    const dodge = {}; // unit id -> [x, y] flee direction point
    for (const inc of o.incoming || []) {
      for (const u of o.units) {
        if (!u.alive) continue;
        if (dist(u.x, u.y, inc.x, inc.y) < 3.5 * FP) {
          dodge[u.id] = [u.x * 2 - inc.x, u.y * 2 - inc.y];
        }
      }
    }

    const units = [];
    let say = undefined;
    if (focus && focus.id !== lastFocusId && tick - lastSayTick > 100) {
      say = "focus fire on " + focus.kind + ", holding the points";
      lastSayTick = tick;
      lastFocusId = focus.id;
    }

    for (const u of o.units) {
      if (!u.alive) continue;
      const spec = rules.units[u.kind];
      const order = { id: u.id };
      const dodging = dodge[u.id];

      // --- movement: follow the BFS gradient towards the best objective ---
      let goal = null;
      let holdStill = false;
      if (dodging) {
        goal = dodging;
      } else if (u.kind === "scout") {
        // objectives first; hunt an enemy drone only when it is close by
        let drone = null, droneD = Infinity;
        for (const c of seen) {
          if (c.kind !== "drone") continue;
          const d = dist(u.x, u.y, c.x, c.y);
          if (d < droneD) { droneD = d; drone = c; }
        }
        if (drone && droneD < 10 * FP) {
          goal = [drone.x, drone.y];
        } else {
          const oi = pickObjectiveIdx(o.objectives, u, tick);
          goal = oi >= 0 ? (nextStep(u, oi) || [o.objectives[oi].x, o.objectives[oi].y]) : hill;
        }
      } else {
        // MBT: the points are won on the objectives. Only halt to fire when
        // standing on (or next to) a point or when the target is close;
        // otherwise keep advancing and shoot on the move.
        let onPoint = false;
        for (const ob of o.objectives || []) {
          if (dist(u.x, u.y, ob.x, ob.y) <= (ob.radius || 3 * FP) + 2 * FP) { onPoint = true; break; }
        }
        if (focus) {
          const fd = dist(u.x, u.y, focus.x, focus.y);
          if (onPoint || fd < 12 * FP) holdStill = true;
        }
        if (!holdStill) {
          const oi = pickObjectiveIdx(o.objectives, u, tick);
          goal = oi >= 0 ? (nextStep(u, oi) || [o.objectives[oi].x, o.objectives[oi].y]) : hill;
        }
      }
      if (goal && o.canMove && !holdStill) {
        Object.assign(order, moveOrder(u, spec, goal, 1));
      }

      // --- weapons: focus fire on the same target ---
      if (focus && spec.gun.mode === "direct") {
        const fd = dist(u.x, u.y, focus.x, focus.y);
        order.aimAt = [focus.x, focus.y];
        const aimed = Math.abs(angDiff(u.turret, angleTo(u.x, u.y, focus.x, focus.y))) <= spec.gun.aimTolerance;
        if (u.reload === 0 && aimed && fd <= spec.gun.maxRange && u.ammo !== 0) {
          order.fire = true;
        }
      }
      units.push(order);
    }

    const out = { units };
    if (say) out.say = say;
    return out;
  },
};
