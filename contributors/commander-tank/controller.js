// commander-tank v2 — battle.training Armor controller (Season 3, rules s3)
// Draft: 2 MBT + 2 scouts (12 pts).
// v1 (starter + focus fire, leading, halt-to-shoot, memory, dodge, ammo guard) went
// 60.6% overall locally but collapsed on city maps (27.5%, brawler 1-19): the naive
// fan-out steering walks into buildings, and MBTs halted to shoot without line of sight.
// v2 adds:
//  - BFS flow fields (4-connected, passability from h.rules.terrainSpeed) precomputed in
//    hello() for every objective + spawn: units follow streets and the bridge, not walls
//  - fire only at FRESH contacts (seen this tick); stale memory is for movement only
//  - fan-out steering kept as fallback for chasing moving targets
// All positions are fixed-point tiles x 65536. Angles 0..4096, 0 = east, clockwise.

const FP = 65536;
const FULL = 4096;
const MW = 128, MH = 128;

let rules, map, side, spawn, hill;
let passGrid = null;      // Uint8Array MW*MH, 1 = hull can enter
let fields = [];          // per objective: Int8Array dir to step toward it (0=E,1=S,2=W,3=N,-1=there/unreached)
let spawnField = null;
const memory = new Map(); // contact id -> {x,y,heading,speed,kind,hp,tick}

function dist(ax, ay, bx, by) { return Math.hypot(bx - ax, by - ay); }
function angleTo(ax, ay, bx, by) { return Math.round((Math.atan2(by - ay, bx - ax) / (2 * Math.PI)) * FULL) & (FULL - 1); }
function angDiff(a, b) { let d = (b - a) & (FULL - 1); return d > FULL / 2 ? d - FULL : d; }
function tileAt(x, y) {
  const tx = Math.floor(x / FP), ty = Math.floor(y / FP);
  if (tx < 0 || ty < 0 || tx >= MW || ty >= MH) return -1;
  return map.terrain[ty * MW + tx];
}
function passable(x, y) {
  const t = tileAt(x, y);
  return t >= 0 && (rules.terrainSpeed[t] ?? 0) > 0;
}
// BFS flow field from (tx,ty) over passable tiles, 4-connected. dir[i] = step to take.
function buildField(tx, ty) {
  const dir = new Int8Array(MW * MH).fill(-1);
  const seen = new Uint8Array(MW * MH);
  const q = new Int32Array(MW * MH);
  let qh = 0, qt = 0;
  const start = ty * MW + tx;
  if (!passGrid[start]) return dir;
  seen[start] = 1; q[qt++] = start;
  const DX = [1, 0, -1, 0], DY = [0, 1, 0, -1];
  while (qh < qt) {
    const cur = q[qh++];
    const cx = cur % MW, cy = (cur / MW) | 0;
    for (let d = 0; d < 4; d++) {
      const nx = cx + DX[d], ny = cy + DY[d];
      if (nx < 0 || ny < 0 || nx >= MW || ny >= MH) continue;
      const ni = ny * MW + nx;
      if (seen[ni] || !passGrid[ni]) continue;
      seen[ni] = 1;
      dir[ni] = (d + 2) & 3; // from the neighbour, step back toward cur
      q[qt++] = ni;
    }
  }
  return dir;
}
// waypoint (tile centre) one step along a flow field from the unit's tile; null if none
function fieldStep(u, field) {
  if (!field) return null;
  const tx = Math.floor(u.x / FP), ty = Math.floor(u.y / FP);
  if (tx < 0 || ty < 0 || tx >= MW || ty >= MH) return null;
  const d = field[ty * MW + tx];
  if (d < 0) return null;
  const DX = [1, 0, -1, 0], DY = [0, 1, 0, -1];
  return [(tx + DX[d]) * FP + FP / 2, (ty + DY[d]) * FP + FP / 2];
}
// predicted position of a moving contact after dt ticks (integers only in orders)
function leadPos(c, dtTicks) {
  const rad = (c.heading / FULL) * 2 * Math.PI;
  return [Math.round(c.x + Math.cos(rad) * c.speed * dtTicks), Math.round(c.y + Math.sin(rad) * c.speed * dtTicks)];
}
// is a friendly ground unit inside the firing lane shooter -> point? (friendly fire is on)
function laneBlocked(u, px, py, friendlies) {
  const dx = px - u.x, dy = py - u.y;
  const len2 = dx * dx + dy * dy;
  if (len2 === 0) return false;
  for (const f of friendlies) {
    if (f.id === u.id || !f.alive || f.kind === "drone") continue;
    const fx = f.x - u.x, fy = f.y - u.y;
    const t = (fx * dx + fy * dy) / len2;
    if (t < 0.05 || t > 0.95) continue;
    const cx = u.x + dx * t, cy = u.y + dy * t;
    if (dist(f.x, f.y, cx, cy) < FP * 1.3) return true;
  }
  return false;
}
// steer toward a point, fanning out around obstacles (fallback when no flow field applies)
function steerDirect(u, spec, gx, gy, order) {
  let want = angleTo(u.x, u.y, gx, gy);
  const offsets = [0, 341, -341, 683, -683, 1024, -1024];
  for (const off of offsets) {
    const a = (want + off) & (FULL - 1);
    const rad = (a / FULL) * 2 * Math.PI;
    if (passable(u.x + Math.cos(rad) * FP * 3, u.y + Math.sin(rad) * FP * 3)) { want = a; break; }
  }
  const d = angDiff(u.heading, want);
  order.steer = Math.max(-FP, Math.min(FP, Math.round((d / (spec.turnRate || 1)) * FP)));
  order.throttle = Math.abs(d) > 512 ? Math.round(FP * 0.2) : FP;
  if (u.blocked) { order.throttle = -FP; order.steer = FP; }
}
// steer one step along a flow field; falls back to direct steering if the field has no step
function steerField(u, spec, field, gx, gy, order) {
  const step = fieldStep(u, field);
  if (step) {
    let want = angleTo(u.x, u.y, step[0], step[1]);
    const d = angDiff(u.heading, want);
    order.steer = Math.max(-FP, Math.min(FP, Math.round((d / (spec.turnRate || 1)) * FP)));
    order.throttle = Math.abs(d) > 512 ? Math.round(FP * 0.2) : FP;
    if (u.blocked) { order.throttle = -FP; order.steer = FP; }
    return true;
  }
  steerDirect(u, spec, gx, gy, order);
  return false;
}
function pickObjective(objectives, x, y) {
  let best = null, bestI = -1, score = -1;
  for (let i = 0; i < (objectives || []).length; i++) {
    const o = objectives[i];
    if (o.owner === side && o.state === "held") continue;
    const s = o.weight / (1 + dist(x, y, o.x, o.y) / FP);
    if (s > score) { score = s; best = o; bestI = i; }
  }
  return best ? { x: best.x, y: best.y, field: fields[bestI] } : null;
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
    const s = h.map.spawns[side];
    spawn = [s[0] * FP + FP / 2, s[1] * FP + FP / 2];
    hill = [Math.floor(map.width / 2) * FP + FP / 2, Math.floor(map.height / 2) * FP + FP / 2];
    memory.clear();
    // passability grid + one BFS flow field per objective and one for spawn
    passGrid = new Uint8Array(MW * MH);
    for (let i = 0; i < MW * MH; i++) passGrid[i] = (rules.terrainSpeed[map.terrain[i]] ?? 0) > 0 ? 1 : 0;
    fields = (h.objectives || []).map(o => buildField(Math.floor(o.x / FP), Math.floor(o.y / FP)));
    spawnField = buildField(s[0], s[1]);
  },

  tick(o) {
    const now = o.tick;
    for (const c of o.contacts) {
      memory.set(c.id, { x: c.x, y: c.y, heading: c.heading, speed: c.speed, kind: c.kind, hp: c.hpFrac, tick: now });
    }
    for (const [id, m] of memory) if (now - m.tick > 400) memory.delete(id);
    if (!o.canMove) return { units: [] }; // startup: orders are refused anyway

    const seenIds = new Set(o.contacts.map(c => c.id));
    const all = o.contacts.map(c => ({ ...c, fresh: true }));
    for (const [id, m] of memory) {
      if (!seenIds.has(id)) all.push({ id, x: m.x, y: m.y, heading: m.heading, speed: m.speed, kind: m.kind, hpFrac: m.hp, fresh: false });
    }
    const ground = all.filter(c => c.kind !== "drone");
    const drones = all.filter(c => c.kind === "drone");
    // primary ground target: most dangerous per remaining hp (gun damage / hp left)
    let primary = null;
    if (ground.length) {
      let bestScore = -1;
      for (const c of ground) {
        const spec = rules.units[c.kind];
        const dmg = (spec && spec.gun && spec.gun.damage) || 1;
        const hpLeft = Math.max(1, (c.hpFrac / FP) * (spec ? spec.hp : 60));
        const score = dmg / hpLeft;
        if (score > bestScore) { bestScore = score; primary = c; }
      }
    }
    const alive = o.units.filter(u => u.alive);
    const orders = [];

    for (const u of alive) {
      const spec = rules.units[u.kind];
      const order = { id: u.id };

      // 1) dodge incoming artillery
      let dodge = null;
      for (const inc of o.incoming || []) {
        if (inc.ticks <= 25 && dist(u.x, u.y, inc.x, inc.y) < FP * 4) { dodge = inc; break; }
      }
      if (dodge) {
        steerDirect(u, spec, u.x * 2 - dodge.x, u.y * 2 - dodge.y, order);
        orders.push(order);
        continue;
      }

      // 2) MBT ammo guard: 0 rounds = useless in a fight, always resupply; 1-3 rounds
      //    resupply unless the enemy is right on top of us
      if (u.kind === "mbt" && typeof u.ammo === "number" && u.ammo >= 0 && u.ammo <= 3) {
        const near = primary && dist(u.x, u.y, primary.x, primary.y) < FP * 12;
        if (u.ammo === 0 || !near) {
          if (dist(u.x, u.y, spawn[0], spawn[1]) > FP * 3) steerField(u, spec, spawnField, spawn[0], spawn[1], order);
          else order.throttle = 0; // park: resupply 1 round / 2 s with a cold gun
          orders.push(order);
          continue;
        }
      }

      // 3) this unit's target: scouts take drones (MBTs cannot hit them), else the primary
      let target = null;
      if (u.kind === "scout" && drones.length) {
        target = drones[0];
        for (const c of drones) if (dist(u.x, u.y, c.x, c.y) < dist(u.x, u.y, target.x, target.y)) target = c;
      } else {
        target = primary;
      }

      // 4) fight or move. Fire ONLY at fresh contacts (seen this tick): a stale target is
      //    usually behind a building by now, and a halted MBT shooting at it is a dead MBT.
      if (target && spec.gun.mode === "direct") {
        const range = spec.gun.maxRange;
        const dNow = dist(u.x, u.y, target.x, target.y);
        const flight = Math.max(1, Math.round(dNow / Math.max(1, spec.gun.shellSpeed)));
        const aim = target.fresh ? leadPos(target, flight) : [target.x, target.y];
        const dAim = dist(u.x, u.y, aim[0], aim[1]);
        const inRange = dAim <= range;
        const wantAngle = angleTo(u.x, u.y, aim[0], aim[1]);
        const aimed = Math.abs(angDiff(u.turret, wantAngle)) <= spec.gun.aimTolerance;

        if (target.fresh && inRange) {
          if (u.kind === "mbt") {
            order.throttle = 0; // halt to shoot: 0 dispersion when halted and steady
            order.aimAt = aim;
            if (u.reload === 0 && u.ammo !== 0 && aimed && !laneBlocked(u, aim[0], aim[1], alive)) order.fire = true;
          } else {
            if (dAim > FP * 12) steerDirect(u, spec, aim[0], aim[1], order);
            else order.throttle = 0;
            order.aimAt = aim;
            if (u.reload === 0 && u.ammo !== 0 && aimed && !laneBlocked(u, aim[0], aim[1], alive)) order.fire = true;
          }
        } else {
          // close the distance (fresh target out of range, or stale last-seen position);
          // MBTs stop at ~70% of max range and shoot from there
          const stopAt = u.kind === "mbt" ? range * 0.7 : FP * 12;
          if (dAim > stopAt) steerDirect(u, spec, aim[0], aim[1], order);
          else if (target.fresh) { order.throttle = 0; order.aimAt = aim; }
          else steerDirect(u, spec, aim[0], aim[1], order);
        }
      } else {
        // no target: move to the best objective along its flow field (streets, bridge)
        const goal = pickObjective(o.objectives, u.x, u.y);
        if (goal) steerField(u, spec, goal.field, goal.x, goal.y, order);
      }
      orders.push(order);
    }
    return { units: orders };
  },
};
